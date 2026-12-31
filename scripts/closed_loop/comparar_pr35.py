#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""S6G com e sem a troca de feixe da Beamformer, as duas com a RDL-N1 e a RDL-N2 (docs/preregistros/35).

    python scripts/closed_loop/comparar_pr35.py --plano
    python scripts/closed_loop/comparar_pr35.py [--json saida.json] <execução> ...

``--plano``: as 10 execuções na ordem, "<prefixo> <cenário> <braço da RDL> <semente>" por linha, sem rodar nada.
Os dois braços têm as mesmas seis xApps, e o prefixo diz qual é: ``pr35t`` (troca) ou ``pr35f`` (fixo: a Beamformer lê o
KPM e nunca pede). A execução só vale se a Beamformer gravada nela tiver a margem do braço.
Satisfação e reversões são as do pré-registro 17, sem o feixe nas reversões. A diferença é sempre troca menos fixo, na mesma semente.
"""

import argparse
import csv
import gzip
import json
import math
import re
import sys
from pathlib import Path
from statistics import mean, stdev

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.closed_loop import comparar_n1_bracos as n1
from scripts.closed_loop.comparar_s8 import eventos
from src.closed_loop.window_decision import _arrival, _target
from src.core import baselines as bl

CENARIO, RDL, SEMENTES = "S6Gx06", "N12", range(35001, 35006)
MARGEM_DB = {"troca": 3.0, "fixo": 1000.0}                          # bf_beam_margin_db de cada braço
PREFIXO = {"troca": "pr35t", "fixo": "pr35f"}
MARGEM_SINR_DB, INICIO_S, EFEITO_S, DIVERGEM = 1.0, 2.0, 1.0, 3     # DIVERGEM: execuções em que a RDL e o B2 têm de diferir
NOME = re.compile(r"^pr35([tf])_(S6G)x06_N12_seed(\d+)$")


def plano():
    """Os dois braços em cada semente, alternando quem começa."""
    return [(b, s) for i, s in enumerate(SEMENTES) for b in (("troca", "fixo") if i % 2 == 0 else ("fixo", "troca"))]


def da_campanha(nome):
    m = NOME.match(nome)
    return bool(m) and int(m[3]) in SEMENTES


def moveis(cen):
    """Posições, na ordem dos IMSIs, dos UEs que andam."""
    out, k = [], 0
    for grupo in cen["ues"]:
        n = int(grupo["quantidade"])
        out += range(k, k + n) if grupo.get("mobilidade") else []
        k += n
    return out


def sinr_dos_moveis(run: Path, cen):
    """(instante em ms, IMSI) -> SINR em dB, do KPM de cada janela. Zero é falta de medida (docs/07, achado 126)."""
    with open(run / "raw/closed_loop_log.jsonl", encoding="utf-8") as fh:
        janelas = [w for w in map(json.loads, fh) if w["type"] == "window"]
    imsis = sorted({u["ue"] for w in janelas for u in w["kpm"]["ues"]})
    anda = {imsis[k] for k in moveis(cen)}
    return {(round(w["t"] * 1000), u["ue"]): u["sinr_db"] for w in janelas for u in w["kpm"]["ues"]
            if u["ue"] in anda and u.get("sinr_db") not in (None, 0.0)}


def difere_do_b2(ev):
    """Instante (ms) da primeira janela em que a prioridade estática escolheria outros pedidos; None se em nenhuma.

    Até essa janela as duas regras mandam os mesmos comandos. Sem ela, a execução com o B2 teria sido a mesma."""
    for w in (e for e in ev if e["event"] == "window_decision"):
        b2 = {p["id"] for p in bl.select(w["proposals"], "B2", _target, _arrival, lambda p: p["priority"])}
        if b2 != set(w["decision"].get("selected") or []):
            return w["t_ms"]
    return None


def voltas_de_feixe(trocas):
    """Trocas que devolvem o UE ao feixe de duas trocas atrás em até 5 s, como a reversão de handover."""
    por_ue = {}
    for t, ue, feixe in trocas:
        por_ue.setdefault(ue, []).append((t, feixe))
    return sum(x[2][1] == x[0][1] and x[2][0] - x[0][0] <= n1.REVERSAO_MS
               for v in por_ue.values() for x in zip(v, v[1:], v[2:]))


def analisa(run: Path):
    n1.NOME = re.compile(r"_(S6G)x06_(N12)_seed(\d+)$")
    braco = {"t": "troca", "f": "fixo"}[NOME.match(run.name)[1]]
    r = {**n1.analisa(run), "braco": braco}
    if not r["valida"]:
        return r
    ev = eventos(run)
    with gzip.open(run / "ric/xapp-beamformer_events.jsonl.gz", "rt", encoding="utf-8") as fh:
        margens = {e["policy"]["bf_beam_margin_db"] for e in map(json.loads, fh) if e["event"] == "xapp"}
    comandos = n1.aplicados(ev)
    trocas = [[e["t_ms"], int(e["ue_id"]), int(e["value"])] for e in comandos if e["parameter"] == "BEAM_INDEX"]
    problemas = [] if margens == {MARGEM_DB[braco]} else [f"margem da Beamformer {sorted(margens)}, e não a do braço {braco}"]
    if braco == "fixo" and any(p["parameter"] == "BEAM_INDEX" for e in ev if e["event"] == "window_decision" for p in e["proposals"]):
        problemas.append("pedido de feixe no braço fixo")
    if problemas:
        return {**r, "valida": False, "problemas": problemas}
    cen = json.loads((run / "raw/cenario_resolvido.json").read_text(encoding="utf-8"))
    with open(run / "raw/rdl_kpi_por_ue.csv", encoding="utf-8") as fh:
        linhas = list(csv.DictReader(fh))
    # n1.reversoes agrupa por célula, e feixes de UEs diferentes não são vaivém: o feixe é contado à parte, por UE
    return {**r, "reversoes": n1.reversoes([e for e in comandos if e["parameter"] != "BEAM_INDEX"]),
            "voltas_de_feixe": voltas_de_feixe(trocas), "trocas": trocas, "difere_do_b2_ms": difere_do_b2(ev), "sinr": sinr_dos_moveis(run, cen),
            "kpi": {(float(x["t_end_s"]), int(x["imsi"])): (x["cell_id"], x["rx_bytes"]) for x in linhas}}


def pareia(troca, fixo):
    """O que muda entre as duas execuções da semente, nos UEs que andam e nos instantes medidos nas duas."""
    a, b = troca["sinr"], fixo["sinr"]
    d = {k: a[k] - b[k] for k in a.keys() & b.keys()}
    dif = [v for (t, _), v in d.items() if t > INICIO_S * 1000]
    efeito = []
    for t, ue, feixe in troca["trocas"]:
        v = [d[k, ue] for k in range(t + 200, t + int(EFEITO_S * 1000) + 1, 200) if (k, ue) in d]
        efeito.append({"t_ms": t, "ue": ue, "feixe": feixe, "ganho_db": round(mean(v), 2) if v else None})
    separa = [k[0] for k in troca["kpi"].keys() & fixo["kpi"].keys() if troca["kpi"][k] != fixo["kpi"][k]]
    return {"sinr_db": round(mean(dif), 3) if dif else None, "amostras": len(dif), "efeito_das_trocas": efeito,
            "primeira_troca_ms": troca["trocas"][0][0] if troca["trocas"] else None,
            "primeira_diferenca_ms": round(min(separa) * 1000) if separa else None}


def veredito_sinr(d):
    if any(x > MARGEM_SINR_DB for x in d) and any(x < -MARGEM_SINR_DB for x in d):
        return "misto"
    return "melhor" if mean(d) > MARGEM_SINR_DB else "pior" if mean(d) < -MARGEM_SINR_DB else "igual"


def resume(d, regra):
    if len(d) < len(SEMENTES) or None in d.values():
        return {"veredito": "incompleto", "diferencas": d}
    x = list(d.values())
    meia = n1.T_95_4GL * stdev(x) / math.sqrt(len(x))
    return {"veredito": regra(x), "diferencas": d, "media": round(mean(x), 4),
            "ic95": [round(mean(x) - meia, 4), round(mean(x) + meia, 4)]}


def decide(linhas):
    v = {(r["braco"], r["semente"]): r for r in linhas if r["valida"]}
    pares = {s: pareia(v["troca", s], v["fixo", s]) for s in SEMENTES if ("troca", s) in v and ("fixo", s) in v}
    completo = len(pares) == len(SEMENTES)
    comp = {"sinr_dos_moveis_db": resume({s: p["sinr_db"] for s, p in pares.items()}, veredito_sinr),
            **{m: resume({s: round(valor(v["troca", s]) - valor(v["fixo", s]), 4) for s in pares}, regra)
               for m, (valor, regra) in n1.MEDIDAS.items()}}
    controle = completo and all(v["troca", s]["trocas"] for s in SEMENTES)
    diferem = [s for s in pares if v["troca", s]["difere_do_b2_ms"] is not None]
    sinr, sat = comp["sinr_dos_moveis_db"]["veredito"], comp["satisfacao"]["veredito"]

    def hipotese(vale):
        return "sem resposta" if not controle else "confirmada" if vale else "refutada"
    h1 = "sem resposta" if sinr == "incompleto" else hipotese(sinr == "melhor")
    h2, h3 = hipotese(sat == "melhor"), hipotese(len(diferem) >= DIVERGEM)
    if not completo or sinr == "incompleto":
        conclusao = "sem resposta: falta execução válida"
    elif not controle:
        conclusao = "sem resposta: há semente sem nenhuma troca de feixe; rever o cenário"
    elif h1 == "refutada" or sat == "pior":
        conclusao = "rever a regra da Beamformer antes de outra campanha com feixes"
    elif h3 == "confirmada":
        conclusao = "propor a campanha da RDL contra a prioridade estática no S6G"
    else:
        conclusao = "a Beamformer fica como está; o S6G não separa a RDL da prioridade estática e precisa de outro desenho"
    return {"H35.1 (os UEs que andam têm sinal melhor)": h1, "H35.2 (a rede atende melhor)": h2,
            "H35.3 (a RDL decide diferente da prioridade estática)": h3, "conclusao": conclusao,
            "sementes_em_que_a_RDL_difere_do_B2": diferem, "comparacoes": comp, "pares": pares}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="*")
    ap.add_argument("--plano", action="store_true")
    ap.add_argument("--json")
    a = ap.parse_args()
    if a.plano:
        print("\n".join(f"{PREFIXO[b]} {CENARIO} {RDL} {s}" for b, s in plano()))
        return
    linhas = sorted((analisa(Path(x)) for x in a.execucoes if da_campanha(Path(x).name)), key=lambda r: (r["semente"], r["braco"]))
    if not linhas:
        ap.error("nenhuma execução da campanha")
    out = {"commits": sorted({r["commit"] for r in linhas if r.get("commit")}), "criterio": decide(linhas),
           "execucoes": [{k: v for k, v in r.items() if k not in ("sinr", "kpi")} for r in linhas]}
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for r in linhas:
        if not r["valida"]:
            print(f"fora da comparação: {r['execucao']}: {'; '.join(r['problemas'])}")
    if len(out["commits"]) > 1:
        print(f"ATENÇÃO: execuções de commits diferentes: {', '.join(out['commits'])}")
    print(json.dumps(out["criterio"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
