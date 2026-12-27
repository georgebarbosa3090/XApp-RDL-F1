#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Refaz, sem simular, as decisões gravadas com a RDL-N1 que consulta o grafo de estado (B3FG) (docs/02 §4.5.3).

    python scripts/closed_loop/refazer_grafo.py [--json saida.json] [--processos 2] <execução> ...

Três decisões por execução: a do braço que gravou (se não repete o registro, a execução não conta), a do B3F e a do
B3FG. A comparação é entre as duas últimas, que só diferem na consulta. Só a primeira diferença é exata: dali em diante
a rede teria sido outra. Critério, fixado antes da contagem: propor campanha se, em algum cenário, a decisão mudar em
pelo menos 4 de 5 sementes (80 %, com 5 ou mais). Precisa do DBaaS (DBAAS_SERVICE_HOST e DBAAS_SERVICE_PORT).
"""

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.closed_loop.refazer_b3l import refaz

NOME = re.compile(r"^(.+?)_(S\d+[B-E]?|G\d)(?:x\d\d)?_(B3[A-Z]*)_seed(\d+)$")
SEMENTES_MIN, PARTE = 5, 0.8


def compara(run):
    run = Path(run)
    m = NOME.search(run.name)
    janelas, gravou = refaz(run, None, m[3])
    _, sem = refaz(run, None, "B3F")
    _, com = refaz(run, None, "B3FG")
    propostas = {p["id"]: p for j in janelas for p in j["proposals"]}
    consultas = [dict(q, t_s=j["t"]) for j, w in zip(janelas, com) for q in w[2]]
    muda = [i for i, (a, b) in enumerate(zip(sem, com)) if a[0] != b[0]]

    def pedidos(ids):
        return [f"{propostas[x]['xapp_id']} {propostas[x]['node_id']} {propostas[x]['parameter']} {propostas[x]['value']:g}"
                for x in sorted(ids)]
    out = {"execucao": run.name, "campanha": m[1], "cenario": m[2], "braco": m[3], "semente": int(m[4]),
           "repete_o_gravado": [x[0] for x in gravou] == [sorted(j["decision"].get("selected") or []) for j in janelas],
           "janelas_com_proposta": sum(bool(j["proposals"]) for j in janelas), "janelas_com_outra_decisao": len(muda),
           "consultas": dict(Counter(q.get("rule") or q.get("why") or q["result"] for q in consultas)),
           "maior_carga_projetada_pct": max((q["projected_pct"] for q in consultas if "projected_pct" in q), default=None),
           "recusadas": [q for q in consultas if q["result"] == "refused"]}
    if muda:
        i = muda[0]
        out["primeira"] = {"t_s": janelas[i]["t"], "so_sem_consulta": pedidos(set(sem[i][0]) - set(com[i][0])),
                           "so_com_consulta": pedidos(set(com[i][0]) - set(sem[i][0]))}
    return out


def resume(linhas):
    """Por cenário: sementes, sementes com outra decisão e respostas do grafo. Semente repetida em campanhas distintas não
    se confunde: a chave é (campanha, semente)."""
    por, consultas = defaultdict(lambda: defaultdict(bool)), defaultdict(Counter)
    for r in linhas:
        if r["repete_o_gravado"]:
            por[r["cenario"]][(r["campanha"], r["semente"])] |= r["janelas_com_outra_decisao"] > 0
            consultas[r["cenario"]].update(r["consultas"])
    tab = {c: {"sementes": len(s), "com_outra_decisao": sum(s.values()), "consultas": dict(consultas[c])}
           for c, s in sorted(por.items())}
    return {"cenarios": tab, "nao_repetem": [r["execucao"] for r in linhas if not r["repete_o_gravado"]],
            "propor_campanha": [c for c, t in tab.items()
                                if t["sementes"] >= SEMENTES_MIN and t["com_outra_decisao"] >= PARTE * t["sementes"]]}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--json")
    ap.add_argument("--processos", type=int, default=2)
    ap.add_argument("--limite", type=float, help="carga máxima (%%) no lugar da do código; só para sensibilidade")
    a = ap.parse_args()
    if a.limite is not None:
        from src.core import state_advisor
        state_advisor.MAX_LOAD_PCT = a.limite          # herdado pelos processos (fork)
    with Pool(a.processos) as p:
        linhas = p.map(compara, sorted(set(a.execucoes)), chunksize=1)
    out = {"resumo": resume(linhas), "execucoes": linhas}
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out["resumo"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
