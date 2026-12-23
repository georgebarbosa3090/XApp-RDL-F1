#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Regras entre células da RDL-N1 em malha fechada, no RIC real: B3 contra B3C (docs/preregistros/13, emenda 2, H14.4).

    python scripts/closed_loop/comparar_pr13b.py [--json saida.json] <execução> ...

Vazão e atraso são os da parte A (``analyze_conflict_runs.window_stats``), na janela de conflito do catálogo. A
validade é a do pré-registro 17 (``comparar_n1_bracos``). A diferença é sempre B3 menos B3C, pareada por semente.
"""

import argparse
import json
import math
import re
import sys
from pathlib import Path
from statistics import mean, stdev

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "scripts" / "certification"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import analyze_conflict_runs as malha_aberta  # noqa: E402
from scripts.closed_loop import comparar_n1_bracos as n1  # noqa: E402
from scripts.closed_loop.comparar_s8 import eventos  # noqa: E402

COM, SEM = "B3", "B3C"
CENARIOS = ("G2", "S13", "S11")
SEMENTES = (18001, 18002, 18003, 18004, 18005)
PERDA_VAZAO, AUMENTO_ATRASO = 0.05, 0.10             # H14.4 (§5 do pré-registro)
NOME = re.compile(r"_(S11|S13|G2)_(B3C|B3)_seed(\d+)$")


def na_comparacao(nome: str) -> bool:
    """Deixa de fora a semente de validação (18000) e qualquer outra que não seja do desenho."""
    m = NOME.search(nome)
    return bool(m) and int(m[3]) in SEMENTES


def decisoes_por_janela(ev):
    """Ações escolhidas em cada janela, sem os identificadores, para comparar os dois braços."""
    out = {}
    for e in ev:
        if e["event"] == "window_decision":
            escolhidas = set(e["decision"].get("selected") or [])
            out[e["t_ms"]] = sorted([p["xapp_id"], p["gnb"], p["parameter"], p["value"], p["ue"]]
                                    for p in e["proposals"] if p["id"] in escolhidas)
    return out


def regras_entre_celulas(ev):
    """Janelas com conflito entre células e ações que perderam a arbitragem nelas."""
    com = [e["decision"] for e in ev if e["event"] == "window_decision"
           and any(x["conflict_type"] == "INTER_CELL" for x in e["decision"].get("resolutions") or [])]
    return {"janelas_com_conflito": len(com),
            "acoes_recusadas_nelas": sum(x["reason"] == "LOST_ARBITRATION" for d in com for x in d["rejections"])}


def analisa(run: Path, catalogo):
    n1.NOME = NOME
    r = n1.analisa(run)
    if not r["valida"]:
        return r
    ev = eventos(run)
    c0, c1 = catalogo["scenarios"][r["cenario"]]["conflict_window_s"]
    vazao, atraso = malha_aberta.window_stats(malha_aberta.read_csv(run / "raw/rdl_kpi_timeseries.csv"), c0, c1)
    r.update(thp_conflict=vazao, delay_conflict_ms=atraso, regras=regras_entre_celulas(ev),
             decisoes=decisoes_por_janela(ev))
    if r["braco"] == SEM and r["regras"]["janelas_com_conflito"]:
        r.update(valida=False, problemas=["regra entre células ativa no braço que não a tem"])
    return r


def par(com, sem):
    """Diferença pareada (B3 menos B3C), com IC 95 %, e a média em relação à média do B3C."""
    d = [a - b for a, b in zip(com, sem)]
    meia = n1.T_95_4GL * stdev(d) / math.sqrt(len(d))
    return {"b3": round(mean(com), 4), "b3c": round(mean(sem), 4), "diferencas": [round(x, 4) for x in d],
            "media": round(mean(d), 4), "ic95": [round(mean(d) - meia, 4), round(mean(d) + meia, 4)],
            "relativa": round(mean(d) / mean(sem), 4)}


def criterio(vazao, atraso) -> bool:
    """H14.4: perda média de vazão até 5 % e aumento médio de atraso até 10 %."""
    return vazao["relativa"] >= -PERDA_VAZAO and atraso["relativa"] <= AUMENTO_ATRASO


def cenario(linhas, nome):
    v = {(r["braco"], r["semente"]): r for r in linhas if r["valida"] and r["cenario"] == nome}
    faltam = [f"{b} {s}" for s in SEMENTES for b in (COM, SEM) if (b, s) not in v]
    if faltam:
        return {"resultado": "sem resposta", "faltam": faltam}
    vazao, atraso = (par([v[COM, s][m] for s in SEMENTES], [v[SEM, s][m] for s in SEMENTES])
                     for m in ("thp_conflict", "delay_conflict_ms"))
    difere = [s for s in SEMENTES if v[COM, s]["decisoes"] != v[SEM, s]["decisoes"]]
    atende = criterio(vazao, atraso)
    return {"resultado": "não atende" if not atende else "atende" if difere else "atende, sem efeito a medir",
            "sementes_com_decisao_diferente": difere, "vazao_mbps": vazao, "atraso_ms": atraso,
            "regras_no_B3": {s: v[COM, s]["regras"] for s in SEMENTES}}


def decide(linhas):
    por = {c: cenario(linhas, c) for c in CENARIOS}
    res = [x["resultado"] for x in por.values()]
    h = "refutada" if "não atende" in res else "sem resposta" if "sem resposta" in res else \
        "confirmada" if "atende" in res else "sem efeito a medir"
    return {"H14.4 (G2, S13 e S11; S15 não avaliado)": h, "cenarios": por}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    catalogo = json.loads((ROOT / "simulations/ns3/conflicts/catalog.json").read_text(encoding="utf-8"))
    linhas = [analisa(Path(x), catalogo) for x in sorted(a.execucoes) if na_comparacao(Path(x).name)]
    commits = sorted({r["commit"] for r in linhas if r.get("commit")})
    out = {"commits": commits, "criterio": decide(linhas), "execucoes": linhas}
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for r in linhas:
        if not r["valida"]:
            print(f"fora da comparação: {r['execucao']}: {'; '.join(r['problemas'])}")
    if len(commits) > 1:
        print(f"ATENÇÃO: execuções de commits diferentes: {', '.join(commits)}")
    print(json.dumps(out["criterio"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
