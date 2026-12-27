#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Refaz, sem simular, as decisões gravadas do N12 com o encaminhamento por alcance do N12A (docs/preregistros/30).

    python scripts/closed_loop/refazer_n12a.py [--json saida.json] <execução N12> ...

Vale o que diz o ``refazer_mappo.py``: mesmas propostas, medidas e políticas A1; se o N12 refeito não repete o gravado, a
execução não conta; só a primeira diferença é exata. Precisa do DBaaS e da Fase 2 (RDL_F2_ROOT).
"""

import argparse
import json
import sys
from collections import defaultdict
from multiprocessing import get_context
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.closed_loop.refazer_mappo import NOME, refaz_com


def compara(run):
    run = Path(run)
    m = NOME.search(run.name)
    janelas, n12 = refaz_com(run, {})
    _, n12a = refaz_com(run, {}, "N12A")
    muda = [i for i, (a, b) in enumerate(zip(n12, n12a)) if a[0] != b[0]]
    return {"execucao": run.name, "cenario": m[1], "semente": int(m[2]),
            "janelas_com_proposta": sum(bool(j["proposals"]) for j in janelas),
            "repete_o_gravado": [x[0] for x in n12] == [sorted(j["decision"].get("selected") or []) for j in janelas],
            "mudam": [{"t_s": janelas[i]["t"], "n12": sorted(set(n12[i][0]) - set(n12a[i][0])),
                       "n12a": sorted(set(n12a[i][0]) - set(n12[i][0]))} for i in muda]}


def resume(linhas):
    por = defaultdict(lambda: {"execucoes": 0, "com_outra_decisao": 0, "janelas_com_proposta": 0, "janelas_que_mudam": 0})
    for r in linhas:
        if r["repete_o_gravado"]:
            p = por[r["cenario"]]
            p["execucoes"] += 1
            p["com_outra_decisao"] += bool(r["mudam"])
            p["janelas_com_proposta"] += r["janelas_com_proposta"]
            p["janelas_que_mudam"] += len(r["mudam"])
    return {"degraus": dict(sorted(por.items())), "nao_repetem": [r["execucao"] for r in linhas if not r["repete_o_gravado"]],
            "instantes_s": sorted({m["t_s"] for r in linhas for m in r["mudam"]}),
            "roda_em": sorted(c for c, p in por.items() if p["com_outra_decisao"])}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--json")
    ap.add_argument("--processos", type=int, default=3)
    a = ap.parse_args()
    with get_context("spawn").Pool(a.processos) as p:
        linhas = p.map(compara, sorted(set(a.execucoes)), chunksize=1)
    out = {"resumo": resume(linhas), "execucoes": linhas}
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out["resumo"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
