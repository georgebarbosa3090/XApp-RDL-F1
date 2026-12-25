#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""O que muda em até 1 s quando a margem do A3 baixa (docs/preregistros/21), nas execuções da xApp de teste A3Probe.

    python scripts/closed_loop/analisar_a3.py --contar <execução> ...          # só quantas quedas há, sem nenhum efeito
    python scripts/closed_loop/analisar_a3.py --json saida.json <execução> ...

Cada queda da margem é comparada com instantes da mesma execução em que a margem seguiu alta. O teste, a correção de Holm
e os limiares são os de aprender_dependencias.py; os limiares não são opções do programa.
"""

import argparse
import gzip
import json
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.closed_loop import aprender_dependencias as ap
from src.closed_loop.multicell_loop import cell_of_meid

ALTA, BAIXA = 6.0, 1.0                                     # dB, os de A3Probe
PASSO, SEG = 200, 5                                        # ms por janela; janelas em 1 s
PISO_RELATIVO, PISO_SINR_DB = 0.05, 0.5                    # menor variação normal aceita
SEMENTE = 21
TABELA = ("DRB.UEThpDl", "RRU.PrbUsedDl")                  # o que a tabela fixa liga a A3_OFFSET


def ler(run: Path):
    """KPI, célula servidora e vantagem da melhor vizinha (dB) por usuário e janela, e os instantes da margem."""
    conf = json.loads((run / "ric/conferencia.json").read_text(encoding="utf-8"))
    if conf["problemas"]:
        raise SystemExit(f"{run.name}: execução inválida: {conf['problemas']}")
    cen = json.loads((run / "raw/cenario_resolvido.json").read_text(encoding="utf-8"))
    if round(cen["janelaDecisao"] * 1000) != PASSO:
        raise SystemExit(f"{run.name}: o KPM não é de {PASSO} ms")
    n, linhas, pedidos, ok = round(cen["simTime"] * 1000) // PASSO + 1, [], [], set()
    with gzip.open(run / "ric/kpm-probe_events.jsonl.gz", "rt", encoding="utf-8") as fh:
        for linha in fh:
            e = json.loads(linha)
            if e["event"] == "kpm" and e.get("ues") and e.get("t_raw") is not None:
                linhas += [(round(e["t_raw"]) // PASSO, cell_of_meid(e["meid"]), u) for u in e["ues"]]
            elif e["event"] == "control_request":
                pedidos.append(e)
            elif e["event"] == "control_outcome" and e.get("outcome") == "ACK":
                ok.add(e["control_seq"])
    ues = {u: i for i, u in enumerate(sorted({x["ue_id"] for _, _, x in linhas}))}
    kpi, cel, vant = np.full((len(ap.KPIS), len(ues), n), np.nan), np.full((len(ues), n), np.nan), np.full((len(ues), n), np.nan)
    for i, c, u in linhas:
        if not 0 <= i < n:
            continue
        j = ues[u["ue_id"]]
        cel[j, i] = c
        for k, campo in enumerate(ap.CAMPO_UE):
            if isinstance(u.get(campo), (int, float)):
                kpi[k, j, i] = u[campo]
        rsrp = {k.rsplit(".", 1)[-1]: v for k, v in u.items() if k.startswith("RF.RSRP.cell.") and isinstance(v, (int, float))}
        fora = [v for k, v in rsrp.items() if k != str(c)]
        if str(c) in rsrp and fora:
            vant[j, i] = max(fora) - rsrp[str(c)]
    return {"kpi": kpi, "cel": cel, "vant": vant, "margem": margem(run.name, pedidos, ok, len(cen["gnbs"]))}


def margem(nome, pedidos, ok, gnbs):
    """[(t em ms, dB, todas as células confirmaram)] na ordem do tempo."""
    por_t = defaultdict(list)
    for e in pedidos:
        if e["parameter"] != "A3_OFFSET" or float(e["value"]) not in (ALTA, BAIXA):
            raise SystemExit(f"{nome}: controle que não é da xApp de teste: {e['parameter']} = {e['value']}")
        por_t[int(e["t_ms"])].append(e)
    out = []
    for t, es in sorted(por_t.items()):
        if len({float(e["value"]) for e in es}) > 1:
            raise SystemExit(f"{nome}: duas margens no mesmo instante: {t} ms")
        out.append((t, float(es[0]["value"]), len({e["cell_id"] for e in es if e["control_seq"] in ok}) == gnbs))
    return out


def instantes(dados):
    """(janelas das quedas, janelas de comparação): estas com a margem alta e sem mudança a até 1 s."""
    n, m = dados["cel"].shape[1], dados["margem"]
    t = np.arange(n) * PASSO
    cabe = (t >= ap.INICIO_MS) & (t + 1000 <= (n - 1) * PASSO)
    alta = np.zeros(n, bool)
    for i in range(n):
        antes = [x for x in m if x[0] <= t[i]]
        alta[i] = bool(antes) and antes[-1][1] == ALTA and antes[-1][2]
    longe = np.all([np.abs(t - x[0]) > ap.ISOLA_MS for x in m] or [np.ones(n, bool)], axis=0)
    quedas = [x[0] // PASSO for k, x in enumerate(m) if k and x[1] == BAIXA and x[2] and m[k - 1][1:] == (ALTA, True)
              and x[0] - m[k - 1][0] >= ap.ANTES_LIVRE_MS and cabe[min(x[0] // PASSO, n - 1)]]
    return np.array(quedas, int), np.flatnonzero(cabe & alta & longe)


def medidas(dados):
    """Uma execução: {"linhas": medidas no formato de ``ap.testa``, "trocas": (nas quedas, na comparação)}."""
    kpi, cel, vant = dados["kpi"], dados["cel"], dados["vant"]
    quedas, quietos = instantes(dados)
    n = cel.shape[1]
    mudou = np.zeros(n)
    mudou[1:] = (np.isfinite(cel[:, 1:]) & np.isfinite(cel[:, :-1]) & (cel[:, 1:] != cel[:, :-1])).sum(axis=0)
    trocas = np.array([mudou[i + 1:i + 1 + SEG].sum() for i in range(n)])
    borda = (vant >= BAIXA) & (vant < ALTA)                # só estes a queda pode mandar trocar de célula
    linhas = []
    for k, kpi_nome in enumerate(ap.KPIS):
        rede = np.nansum(kpi[k], axis=0) if ap.SOMADO[k] else ap.media(kpi[k], 0)
        rede = np.where(np.isfinite(kpi[k]).any(axis=0), rede, np.nan)
        d_rede, d_ue = ap.diferenca(rede, PASSO), ap.diferenca(kpi[k], PASSO)

        def na_borda(i, atraso=0):
            x = d_ue[borda[:, i], i - atraso]
            return float(np.mean(x[np.isfinite(x)])) if np.isfinite(x).any() else np.nan

        for nivel, valor, base in (("rede", lambda i, atraso=0: d_rede[i - atraso], rede), ("borda", na_borda, kpi[k])):
            q = np.array([valor(i) for i in quietos], float)
            q = q[np.isfinite(q)]
            if len(q) < ap.MIN_QUIETOS:
                continue
            finitos = np.abs(base[np.isfinite(base)])
            piso = PISO_SINR_DB if kpi_nome == "L1M.DL-sinr" else PISO_RELATIVO * float(finitos.mean())
            s = max(float(q.std()), piso)
            if s <= 1e-9:
                continue
            for i in quedas:
                z = (valor(i) - q.mean()) / s
                if np.isfinite(z):
                    linhas.append({"chave": (nivel, kpi_nome), "controle": int(i), "sinal": 1.0, "z": float(z),
                                   "antes": float((valor(i, SEG) - q.mean()) / s), "quietos": (q - q.mean()) / s})
    return {"linhas": linhas, "trocas": (trocas[quedas], trocas[quietos])}


def analisa(run):
    return ap.grupo_de(run.name), run.name, medidas(ler(run))


def controle_do_metodo(execucoes, rng):
    """Baixar a margem tem de aumentar as trocas de célula no segundo seguinte. Um grupo por execução."""
    ds, acaso = [], []
    for _, _, m in execucoes:
        q, c = m["trocas"]
        if len(q) and len(c) >= ap.MIN_QUIETOS:
            ds.append(q.mean() - c.mean())
            acaso.append(rng.choice(c, (ap.SORTEIOS, len(q))).mean(axis=1) - c.mean())
    if len(ds) < ap.MIN_GRUPOS:
        return {"grupos": len(ds), "passa": False}
    efeito = float(np.mean(ds))
    p = (1 + int((np.mean(acaso, axis=0) >= efeito).sum())) / (ap.SORTEIOS + 1)
    sentido = float(np.mean(np.array(ds) > 0))
    return {"grupos": len(ds), "trocas_a_mais_em_1s": round(efeito, 3), "p": p, "grupos_com_aumento": round(sentido, 3),
            "passa": efeito > 0 and p <= ap.ALFA and sentido >= ap.CONCORDANCIA}


def por_medida(execucoes):
    out = {(n, k): [] for n in ("rede", "borda") for k in ap.KPIS}
    for g, nome, m in execucoes:
        for x in m["linhas"]:
            out[x["chave"]].append({**x, "grupo": g, "execucao": nome})
    return out


def contar(execucoes):
    """Quedas e grupos por medida, e se bastam. Não calcula nem mostra efeito."""
    out = {}
    for k, xs in por_medida(execucoes).items():
        c, g = len({(x["execucao"], x["controle"]) for x in xs}), {x["grupo"] for x in xs}
        cen = [s for s in {s for s, _ in g} if sum(a == s for a, _ in g) >= ap.MIN_GRUPOS_CENARIO]
        out[k] = {"quedas": c, "grupos": len(g), "basta": c >= ap.MIN_CONTROLES and len(g) >= ap.MIN_GRUPOS and len(cen) >= 2}
    return out


def compara(execucoes):
    rng = np.random.default_rng(SEMENTE)
    metodo = controle_do_metodo(execucoes, rng)
    res = {k: ap.testa(v, rng) if v else {"controles": 0, "grupos": 0, "situacao": "sem dados"}
           for k, v in por_medida(execucoes).items()}
    ap.holm(res)
    res = {k: ap.julga(r) for k, r in res.items()}
    passa = [k for k, r in res.items() if r["situacao"] == "passa"]

    def veredito(na_tabela):
        meus = [k for k in res if (k[1] in TABELA) == na_tabela]
        if not metodo["passa"]:
            return "sem resposta"
        if any(k in passa for k in meus):
            return "confirmada"
        return "sem resposta" if any(res[k]["situacao"] == "sem dados" for k in meus) else "refutada"

    return res, {"controle_do_metodo": metodo, "H21.1 (a margem move vazão ou PRB, como diz a tabela)": veredito(True),
                 "H21.2 (a margem move SINR ou atraso, que a tabela não tem)": veredito(False), "passam": passa}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("execucoes", nargs="+", type=Path)
    p.add_argument("--contar", action="store_true")
    p.add_argument("--json", type=Path)
    a = p.parse_args()
    with ProcessPoolExecutor(4) as pool:
        lidas = list(pool.map(analisa, sorted(set(a.execucoes), key=lambda r: r.name)))
    if a.contar:
        c = contar(lidas)
        for (nivel, kpi), x in c.items():
            print(f"{nivel:6} {kpi:22} {x['quedas']:3} quedas, {x['grupos']:2} grupos: {'basta' if x['basta'] else 'falta'}")
        sys.exit(not all(x["basta"] for x in c.values()))
    res, decisao = compara(lidas)
    out = {"execucoes": [n for _, n, _ in lidas], "decisao": decisao,
           "combinacoes": [{"nivel": k[0], "kpi": k[1], **r} for k, r in res.items()]}
    texto = json.dumps(out, ensure_ascii=False, indent=1)
    if a.json:
        a.json.write_text(texto + "\n", encoding="utf-8")
    print(texto)


if __name__ == "__main__":
    main()
