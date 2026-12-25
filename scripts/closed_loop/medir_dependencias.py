#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Quais indicadores cada controle move, medidos por fatia e por usuário, com o sentido (docs/preregistros/21).

    python scripts/closed_loop/medir_dependencias.py --json saida.json <execução> ...
    python scripts/closed_loop/medir_dependencias.py --so-contagem <execução> ...     # não calcula nenhum efeito

Vazão e atraso vêm de ``raw/rdl_kpi_por_ue.csv`` (100 ms, por UE); SINR, PRB, fatia e controles aplicados, de
``raw/closed_loop_log.jsonl``. O efeito é o indicador em (t + 0,2 s; t + 1,0 s] menos em (t − 0,8 s; t], com o sinal do
controle (subir = +1), dividido pela variação do mesmo grupo em instantes sem controle.
"""

import argparse
import csv
import json
import random
import sys
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path
from statistics import median, pstdev

PASSO, ANTES, INI, FIM = 0.1, 8, 2, 10          # janelas em amostras de 0,1 s: 8 antes; da 3ª à 10ª depois
ISOLA_S, INICIO_S, QUIETOS_MIN = 1.0, 2.0, 10
MARGEM_DB = 6.0
PISO, PISO_SINR_DB = 0.01, 0.1
Z, MESMO_SENTIDO, SEMENTES_MIN = 1.5, 0.8, 5
SORTEIOS, FALSOS_MAX, SEMENTE_SORTEIO = 200, 0.05, 20261224
KPI = {"vazao": "DRB.UEThpDl", "atraso": "DRB.RlcSduDelayDl", "sinr": "L1M.DL-sinr", "prb": "RRU.PrbUsedDl"}
ESTADO = {"TX_POWER": "tx_power_dbm", "PRB_QUOTA": "prb_quota"}


class Execucao:
    def __init__(self, run: Path):
        self.nome = run.name
        partes = run.name.split("_")
        self.cenario, self.semente = partes[1], partes[-1].removeprefix("seed")
        self.kpm, self.controles = {}, []
        with (run / "raw/closed_loop_log.jsonl").open(encoding="utf-8") as fh:
            for w in map(json.loads, fh):
                if w["type"] == "window":
                    self.kpm[round(w["t"] / PASSO)] = w["kpm"]
                    self.controles += [(round(a["t"] / PASSO), a["gnb"], a["parameter"], float(a["value"])) for a in w["actions"]]
        self.fim = max(self.kpm)
        self.sst = {u["ue"]: u["sst"] for k in self.kpm.values() for u in k["ues"] if u.get("sst")}
        self.gnb_da_celula = {c["cell_id"]: c["gnb"] for k in self.kpm.values() for c in k["cells"]}
        self.serve = defaultdict(dict)                          # UE -> amostra -> gNB
        self.acum = defaultdict(lambda: defaultdict(tuple))     # ("ue", id) ou ("gnb", i) -> somas acumuladas por amostra
        por = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0, 0.0]))
        with (run / "raw/rdl_kpi_por_ue.csv").open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                i, ue, g = round(float(r["t_end_s"]) / PASSO), int(r["imsi"]), self.gnb_da_celula.get(int(r["cell_id"]))
                self.serve[ue][i] = g
                n = float(r["rx_packets"])
                for chave in (("ue", ue), ("gnb", g)):
                    s = por[chave][i]
                    s[0] += float(r["rx_bytes"])
                    s[1] += n
                    s[2] += n * float(r["mean_delay_ms"])
        for chave, serie in por.items():
            total, linha = (0.0, 0.0, 0.0), [(0.0, 0.0, 0.0)]
            for i in range(1, self.fim + FIM + 1):
                total = tuple(a + b for a, b in zip(total, serie.get(i, (0.0, 0.0, 0.0))))
                linha.append(total)
            self.acum[chave] = linha
        ocupados = [c[0] for c in self.controles]
        isola = round(ISOLA_S / PASSO)
        self.quietos = [i for i in range(round(INICIO_S / PASSO), self.fim - FIM + 1, 2)
                        if all(abs(i - x) > isola for x in ocupados)]

    def valor(self, grupo, kpi, a, b):
        """Indicador do grupo nas amostras (a, b]; ``grupo``: ("gnb", i) ou uma tupla de UEs."""
        celula = grupo[0] == "gnb"
        if kpi in ("vazao", "atraso"):
            chaves = [grupo] if celula else [("ue", u) for u in grupo[1]]
            somas = [0.0, 0.0, 0.0]
            for c in chaves:
                s = self.acum.get(c)
                if s:
                    somas = [x + s[b][j] - s[a][j] for j, x in enumerate(somas)]
            if kpi == "vazao":
                return somas[0] * 8 / ((b - a) * PASSO) / 1e6
            return somas[2] / somas[1] if somas[1] else None
        v = []
        for i in range(a + 1, b + 1):
            k = self.kpm.get(i)
            if not k:
                continue
            if kpi == "prb":
                v += [c["prb_util"] for c in k["cells"] if celula and c["gnb"] == grupo[1] and c["prb_util"] is not None]
            else:
                v += [u["sinr_db"] for u in k["ues"] if u["connected"] and u["sinr_db"]
                      and (u["gnb"] == grupo[1] if celula else u["ue"] in grupo[1])]
        return sum(v) / len(v) if v else None

    def delta(self, grupo, kpi, i):
        antes, depois = self.valor(grupo, kpi, i - ANTES, i), self.valor(grupo, kpi, i + INI, i + FIM)
        return None if antes is None or depois is None else depois - antes

    def eventos(self):
        """Controles que mudam o valor, sem outro controle em nenhuma célula a até 1 s: (amostra, gNB, parâmetro, sinal)."""
        ultimo, isola = {}, round(ISOLA_S / PASSO)
        inicial = {c["gnb"]: c for c in self.kpm[min(self.kpm)]["cells"]}
        for n, (i, g, p, v) in enumerate(self.controles):
            if p == "HANDOVER":
                sinal = 1
            else:
                fabrica = inicial.get(g, {}).get(ESTADO.get(p)) if p in ESTADO else (1.0 if p == "CELL_STATE" else None)
                antes = ultimo.get((g, p), fabrica)
                sinal = 0 if antes is None else (v > antes) - (v < antes)
                ultimo[g, p] = v
            so = all(abs(i - x[0]) > isola for m, x in enumerate(self.controles) if m != n)
            if sinal and so and i >= round(INICIO_S / PASSO) and i + FIM <= self.fim:
                yield i, g, p, sinal

    def grupos(self, i, g, p):
        """Quem é medido em cada controle: {nome: grupo}. ``celula`` é a medida antiga; as outras são por fatia ou por UE."""
        nela = [u for u, s in self.serve.items() if s.get(i) == g]
        out = {"celula": ("gnb", g)}
        if p == "HANDOVER":
            movidos = [u for u in nela if self.serve[u].get(i + 4) not in (g, None)]
            destinos = {self.serve[u][i + 4] for u in movidos}
            out["ue_movido"] = ("ue", movidos)
            out["ue_que_fica"] = ("ue", [u for u in nela if u not in movidos])
            out["vizinha"] = ("ue", [u for u, s in self.serve.items() if s.get(i) in destinos])
        else:
            fatias = sorted({self.sst[u] for u in nela if u in self.sst})
            for s in fatias if len(fatias) > 1 else ():
                out[f"fatia_{s}"] = ("ue", [u for u in nela if self.sst.get(u) == s])
            k = self.kpm.get(i) or self.kpm[max(t for t in self.kpm if t <= i)]
            escuta = []
            for u in k["ues"]:
                r = {self.gnb_da_celula.get(int(c)): x for c, x in (u.get("rsrp_dbm") or {}).items()}
                if u["gnb"] != g and u["gnb"] in r and g in r and r[g] >= r[u["gnb"]] - MARGEM_DB:
                    escuta.append(u["ue"])
            out["vizinha"] = ("ue", escuta)
        return {n: v for n, v in out.items() if v[0] == "gnb" or v[1]}


def mede(run, so_contagem=False):
    x = Execucao(Path(run))
    out = []
    for i, g, p, sinal in x.eventos():
        base = {"execucao": x.nome, "cenario": x.cenario, "semente": x.semente, "t_s": round(i * PASSO, 1), "gnb": g,
                "parametro": p, "sinal": sinal}
        grupos = x.grupos(i, g, p)
        if so_contagem:
            out.append({**base, "grupos": sorted(grupos), "quietos": len(x.quietos)})
            continue
        for nome, grupo in grupos.items():
            for kpi in KPI:
                d = x.delta(grupo, kpi, i)
                calmos = [v for v in (x.delta(grupo, kpi, q) for q in x.quietos) if v is not None]
                if d is None or len(calmos) < QUIETOS_MIN:
                    continue
                nivel = [v for v in (x.valor(grupo, kpi, q - ANTES, q) for q in x.quietos) if v is not None]
                piso = PISO_SINR_DB if kpi == "sinr" else PISO * abs(sum(nivel) / len(nivel))
                ruido = max(pstdev(calmos), piso)
                if ruido > 0:
                    out.append({**base, "grupo": nome, "kpi": kpi, "delta": d, "ruido": ruido, "z": sinal * d / ruido,
                                "z_calmos": [round(sinal * v / ruido, 4) for v in calmos]})
    return out


def resume(medidas, valor=lambda m: m["z"]):
    """Mediana por cenário e semente: repetições e braços da mesma semente não contam como amostras independentes."""
    por = defaultdict(list)
    for m in medidas:
        por[m["cenario"], m["semente"]].append(valor(m))
    return {k: median(v) for k, v in por.items()}


def passa(resumo, sementes_min=SEMENTES_MIN):
    if len({s for _, s in resumo}) < sementes_min:
        return None
    v = list(resumo.values())
    m = median(v)
    mesmo = sum((x > 0) == (m > 0) and x != 0 for x in v) / len(v)
    return abs(m) >= Z and mesmo >= MESMO_SENTIDO


def decide(medidas):
    """Aplica o critério a uma dependência (mesmo parâmetro, grupo e indicador)."""
    r = resume(medidas)
    sementes = sorted({s for _, s in r})
    geral = passa(r)
    saida = {"controles": len(medidas), "sementes": len(sementes), "cenarios": sorted({c for c, _ in r}),
             "mediana_z": round(median(r.values()), 3), "mesmo_sentido": round(max(sum(x > 0 for x in r.values()),
                                                                                    sum(x < 0 for x in r.values())) / len(r), 3),
             "por_cenario_e_semente": {f"{c} {s}": round(v, 3) for (c, s), v in sorted(r.items())}}
    if geral is None:
        return {**saida, "resultado": "sem resposta"}
    sem_uma = {s: passa({k: v for k, v in r.items() if k[1] != s}, SEMENTES_MIN - 1) for s in sementes}
    sorteio = random.Random(SEMENTE_SORTEIO)
    falsos = sum(bool(passa(resume(medidas, lambda m: sorteio.choice(m["z_calmos"])))) for _ in range(SORTEIOS)) / SORTEIOS
    saida.update(sem_uma_semente=sem_uma, falsos=falsos)
    if falsos > FALSOS_MAX:
        return {**saida, "resultado": "método inválido aqui"}
    return {**saida, "resultado": "passa" if geral and all(sem_uma.values()) else "não passa"}


def analisa(medidas):
    por = defaultdict(list)
    for m in medidas:
        por[m["parametro"], m["grupo"], m["kpi"]].append(m)
    return {" | ".join(k): decide(v) for k, v in sorted(por.items())}


def hipoteses(dep):
    def ok(p, g, k):
        return dep.get(f"{p} | {g} | {k}", {}).get("resultado")
    finas = {k: d for k, d in dep.items() if k.split(" | ")[1] not in ("celula", "vizinha")}
    escondidas = [k for k, d in finas.items() if d["resultado"] == "passa"
                  and ok(k.split(" | ")[0], "celula", k.split(" | ")[2]) != "passa"]
    cota = [("fatia_1", "vazao", 1), ("fatia_2", "vazao", -1)]
    r = [ok("PRB_QUOTA", g, k) for g, k, _ in cota]
    certo = all(x == "passa" and (dep[f"PRB_QUOTA | {g} | {k}"]["mediana_z"] > 0) == (s > 0) for x, (g, k, s) in zip(r, cota))
    vizinhas = [k for k, d in dep.items() if k.split(" | ")[1] == "vizinha"]
    sinal = {True: "confirmada", False: "refutada"}
    return {"H21.1": sinal[bool(escondidas)] if finas else "sem resposta", "H21.1_quais": escondidas,
            "H21.2": "sem resposta" if any(x in (None, "sem resposta", "método inválido aqui") for x in r) else sinal[certo],
            "H21.3": sinal[any(dep[k]["resultado"] == "passa" for k in vizinhas)]
            if any(dep[k]["resultado"] in ("passa", "não passa") for k in vizinhas) else "sem resposta",
            "H21.3_quais": [k for k in vizinhas if dep[k]["resultado"] == "passa"]}


def conta(runs):
    return [e for r in runs for e in mede(r, True)]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--json")
    ap.add_argument("--so-contagem", action="store_true")
    a = ap.parse_args()
    runs = sorted(set(a.execucoes), key=lambda r: Path(r).name)
    with Pool(3) as p:
        partes = p.starmap(mede, [(r, a.so_contagem) for r in runs], chunksize=4)
    medidas = [m for parte in partes for m in parte]
    if a.so_contagem:
        tab = defaultdict(lambda: [0, set(), 10 ** 6])
        for m in medidas:
            for g in m["grupos"]:
                t = tab[m["parametro"], m["cenario"], g]
                t[0] += 1
                t[1].add(m["semente"])
                t[2] = min(t[2], m["quietos"])
        for k, (n, s, q) in sorted(tab.items()):
            print(*k, "controles", n, "sementes", len(s), "menos instantes calmos", q)
        return
    dep = analisa(medidas)
    out = {"execucoes": [Path(r).name for r in runs], "hipoteses": hipoteses(dep), "dependencias": dep,
           "medidas": [{k: v for k, v in m.items() if k != "z_calmos"} for m in medidas]}
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out["hipoteses"], ensure_ascii=False, indent=1))
    for k, d in dep.items():
        print(f"{d['resultado']:22} {k:42} z={d['mediana_z']:8} sentido={d['mesmo_sentido']:5} controles={d['controles']} "
              f"sementes={d['sementes']}", file=sys.stdout)


if __name__ == "__main__":
    main()
