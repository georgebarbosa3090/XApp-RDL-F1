#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Disputas de teto de PRB do B3F no pré-registro 26: qual teto venceu e se a escolha seguiu a medida.

    python scripts/closed_loop/disputas_pr26.py --json saida.json <pasta de execuções> ...

A nota de cada pedido é refeita com a própria RDL. O programa para se ela não der o vencedor registrado.
"""
import argparse
import gzip
import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.conflict_types import XAppAction
from src.core.reasoning import Reasoning

CARGAS = ("S8", "S8B", "S8C", "S8D", "S8E")
SEMENTES = range(26001, 26026)
PESOS = {"throughput": 0.25, "stability": 0.10, "priority": 0.10}


def nota(pedido, sla, a1):
    partes = Reasoning(None)._calculate_action_scores(
        XAppAction(xapp_id=pedido["xapp_id"], action_id=pedido["id"], node_id=pedido["node_id"], parameter=pedido["parameter"],
                   value=pedido["value"], priority=pedido["priority"]))
    partes["sla"] = sla
    return sum(w * partes[k] for k, w in {**PESOS, "sla": a1["sla_weight"], "energy": a1["energy_weight"]}.items())


def disputas(run, carga, semente):
    pedidos, out = {}, []
    with gzip.open(run / "ric/kpm-probe_events.jsonl.gz", "rt", encoding="utf-8") as fh:
        for e in map(json.loads, fh):
            if e["event"] != "window_decision":
                continue
            pedidos.update({p["id"]: p for p in e["proposals"]})
            for r in e["decision"].get("resolutions") or []:
                if not r.get("sla_term"):
                    continue
                d = {"carga": carga, "semente": semente, "t_s": e["t_ms"] / 1000, "venceu": pedidos[r["winners"][0]]["value"],
                     "tetos": sorted(pedidos[i]["value"] for i in r["involved"]), "medida": r["sla_term"] == "measured"}
                if d["medida"]:
                    total = {i: nota(pedidos[i], r["sla_scores"][i], e["a1_policy"]) for i in r["involved"]}
                    if pedidos[max(total, key=total.get)]["value"] != d["venceu"]:
                        raise SystemExit(f"{run.name} {d['t_s']} s: a nota refeita não dá o vencedor registrado")
                    d["medida_aponta"] = pedidos[max(r["sla_scores"], key=r["sla_scores"].get)]["value"]
                out.append(d)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pastas", nargs="+")
    ap.add_argument("--json", required=True)
    a = ap.parse_args()
    logging.disable(logging.CRITICAL)
    out = []
    for c in CARGAS:
        for s in SEMENTES:
            nome = f"pr26_{c if c == 'S8' else c + 'x04'}_B3F_seed{s}"
            out += disputas(next(p for p in (Path(x) / nome for x in a.pastas) if p.is_dir()), c, s)
    Path(a.json).write_text("[\n" + ",\n".join(json.dumps(d, ensure_ascii=False) for d in out) + "\n]\n", encoding="utf-8")
    print(len(out), "disputas")


if __name__ == "__main__":
    main()
