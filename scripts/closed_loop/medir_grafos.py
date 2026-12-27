#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""O que a decisão faz com os grafos e a ordem do fim da janela, em execuções gravadas do RIC real (docs/02 §4.5, docs/01 §8.9).

    python scripts/closed_loop/medir_grafos.py [--json saida.json] <execução> ...

Consultas e escritas no grafo de conhecimento durante a decisão; tamanho e custo do grafo de estado por janela; e se a
RDL trata o ACK de cada controle antes ou depois do fim de decisão e da gravação no SDL.
"""

import argparse
import gzip
import json
import statistics
from collections import defaultdict
from pathlib import Path

EVENTOS = ("window_decision", "state_graph", "decision_end", "control_outcome")
MEDIDAS = {"celulas": "cell_state", "fatias": "slice_state", "ues": "ue_state", "relacoes": "edges", "bytes": "bytes",
           "montar_ms": "build_ms", "gravar_ms": "save_ms"}


def eventos(run: Path):
    with gzip.open(run / "ric/kpm-probe_events.jsonl.gz", "rt", encoding="utf-8") as fh:
        for linha in fh:
            if any(e in linha[:120] for e in EVENTOS):
                yield json.loads(linha)


def soma(total, evs):
    """Acumula em ``total`` os eventos de uma execução, na ordem em que a RDL os registrou."""
    fim, gravou = set(), set()
    for e in evs:
        tipo = e["event"]
        if tipo == "window_decision" and e["proposals"]:
            total["janelas_com_proposta"] += 1
            total["consultas"] += e["decision"].get("kg_queries") or 0
            total["escritas"] += e["decision"].get("kg_writes") or 0
        elif tipo == "state_graph":
            gravou.add(e["t_ms"])
            for nome, campo in MEDIDAS.items():
                total["estado"][nome].append(e.get(campo) or 0)
        elif tipo == "decision_end":
            fim.add((e["meid"], e["t_ms"]))
        elif tipo == "control_outcome" and e.get("parameter") != "DECISION_END":
            total["ack"] += 1
            total["ack_depois_do_fim"] += (e.get("meid"), e.get("t_ms")) in fim
            total["ack_depois_do_sdl"] += e.get("t_ms") in gravou


def novo():
    return {**dict.fromkeys(("execucoes", "janelas_com_proposta", "consultas", "escritas", "ack", "ack_depois_do_fim",
                             "ack_depois_do_sdl"), 0), "estado": defaultdict(list)}


def mede(runs):
    por = defaultdict(novo)
    for run in map(Path, runs):
        if json.loads((run / "ric/conferencia.json").read_text(encoding="utf-8")).get("valida"):
            total = por[run.name.split("_")[1]]
            total["execucoes"] += 1
            soma(total, eventos(run))
    for total in por.values():
        total["estado"] = {k: round(statistics.median(v), 2) for k, v in total["estado"].items()}
    geral = {k: sum(t[k] for t in por.values()) for k in novo() if k != "estado"}
    return {"total": geral, "por_cenario": dict(sorted(por.items()))}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    out = mede(sorted(set(a.execucoes)))
    if a.json:
        out["lidas"] = sorted({Path(x).name for x in a.execucoes})
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(out["total"])
    for cen, r in out["por_cenario"].items():
        print(cen, r["execucoes"], r["estado"])


if __name__ == "__main__":
    main()
