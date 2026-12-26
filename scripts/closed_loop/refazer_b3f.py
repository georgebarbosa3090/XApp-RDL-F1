#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Refaz, sem simular, as decisões gravadas com o termo de SLA medido por fatia (B3F) (docs/preregistros/22).

    python scripts/closed_loop/refazer_b3f.py [--braco B3] [--json saida.json] <execução> ...

Primeiro refaz com o braço que gravou: se não repete o registro, a execução não conta. Depois refaz com o B3F (ou com o
braço de ``--braco``), com as mesmas propostas, medidas e políticas A1. Só a primeira diferença é exata: dali em diante a
rede teria sido outra.
Precisa do DBaaS (DBAAS_SERVICE_HOST e DBAAS_SERVICE_PORT).
"""

import argparse
import json
import re
import sys
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.closed_loop.refazer_b3l import refaz

NOVO = "B3F"
NOME = re.compile(r"_(S\d+[B-E]?|G\d)(?:x\d\d)?_(B3[A-Z]*)_seed(\d+)$")


def compara(run, novo_braco=NOVO):
    run = Path(run)
    m = NOME.search(run.name)
    janelas, antes = refaz(run, None, m[2])
    _, novo = refaz(run, None, novo_braco)
    propostas = {p["id"]: p for j in janelas for p in j["proposals"]}
    muda = [i for i, (a, b) in enumerate(zip(antes, novo)) if a[0] != b[0]]
    out = {"execucao": run.name, "cenario": m[1], "braco": m[2], "semente": int(m[3]),
           "repete_o_gravado": [x[0] for x in antes] == [sorted(j["decision"].get("selected") or []) for j in janelas],
           "janelas_com_proposta": sum(bool(j["proposals"]) for j in janelas), "janelas_com_outra_decisao": len(muda)}
    if muda:
        i = muda[0]

        def pedidos(ids):
            return [f"{propostas[x]['xapp_id']} {propostas[x]['parameter']} {propostas[x]['value']:g}" for x in ids]
        out["primeira"] = {"t_s": janelas[i]["t"], "antes": pedidos(sorted(set(antes[i][0]) - set(novo[i][0]))),
                           f"com_{novo_braco.lower()}": pedidos(sorted(set(novo[i][0]) - set(antes[i][0]))),
                           "peso_do_sla": (janelas[i].get("a1") or {}).get("sla_weight"),
                           "teto_em_vigor": [c.get("prb_quota") for c in janelas[i]["kpm"]["cells"]]}
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--json")
    ap.add_argument("--braco", default=NOVO, help="braço que refaz as decisões")
    a = ap.parse_args()
    with Pool(3) as p:
        linhas = p.starmap(compara, [(x, a.braco) for x in sorted(set(a.execucoes))], chunksize=1)
    if a.json:
        Path(a.json).write_text(json.dumps(linhas, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for r in linhas:
        p = r.get("primeira", {})
        print(f"{r['execucao']}: repete={r['repete_o_gravado']} outra decisão em {r['janelas_com_outra_decisao']} de "
              f"{r['janelas_com_proposta']} janelas; primeira: {p.get('t_s')} s {p.get('antes')} -> {p.get(f'com_{a.braco.lower()}')}")


if __name__ == "__main__":
    main()
