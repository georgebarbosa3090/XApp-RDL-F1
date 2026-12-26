#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Uma disputa de cota por carga do pré-registro 22 (B3F, semente 18501, aos 11 s) e a diferença de nota que o teto
baixo precisava ter para vencer (docs/06 §4.9).

    python scripts/closed_loop/disputas_pr22.py <pasta das execuções> <saida.json>

Notas, valores e prioridades são os gravados. A diferença mínima usa os pesos do TVS, com os que a política A1 tinha
mudado naquele instante (raw/closed_loop_log.jsonl).
"""
import gzip
import json
import sys
from pathlib import Path

PESOS = {"sla": 0.40, "vaz": 0.25, "ene": 0.15, "prio": 0.10}             # padrão do TVS
CARGAS = {"S8": "S8", "S8C": "S8Cx04", "S8E": "S8Ex04"}
T_MS = 11000


def pesos_em_vigor(run):
    p, a1 = dict(PESOS), {}
    for linha in open(run / "raw/closed_loop_log.jsonl", encoding="utf-8"):
        w = json.loads(linha)
        if w["type"] == "window" and round(w["t"] * 1000) <= T_MS:
            a1 = w.get("a1") or a1
    return {**p, "sla": a1.get("sla_weight", p["sla"]), "ene": a1.get("energy_weight", p["ene"])}


# Pesos (SLA, energia) que a rApp RO publica no tipo 20001 (rapps/ro.py); o resto fica no padrão
PERFIS = {"sem politica": (0.40, 0.15), "dia": (0.60, 0.10), "noite": (0.35, 0.45), "sla em risco": (0.75, 0.10)}


def vantagem(alto, baixo, pesos):
    """Quanto vazão, energia e prioridade somam a mais para o teto alto (TVS sem o termo de SLA)."""
    return ((pesos["vaz"] - pesos["ene"] / 1.5) * (alto["teto"] - baixo["teto"])
            + pesos["prio"] * (alto["prioridade"] - baixo["prioridade"])) / 100


def disputa(run):
    pesos = pesos_em_vigor(run)
    propostas = {}
    for linha in gzip.open(run / "ric/kpm-probe_events.jsonl.gz", "rt", encoding="utf-8"):
        e = json.loads(linha)
        if e.get("event") != "window_decision":
            continue
        propostas.update({p["id"]: p for p in e["proposals"]})
        if e["t_ms"] == T_MS:
            r = next(r for r in e["decision"]["resolutions"] if r.get("sla_term") == "measured")
            a = sorted(({"xapp": propostas[i]["xapp_id"], "teto": propostas[i]["value"], "prioridade": propostas[i]["priority"],
                         "nota": n, "vence": i in r["winners"]} for i, n in r["sla_scores"].items()), key=lambda x: -x["teto"])
            alto, baixo = a
            outros = vantagem(alto, baixo, pesos)
            return {"alto": alto, "baixo": baixo, "pesos": pesos, "vantagem_dos_outros_termos": round(outros, 4),
                    "diferenca_minima_da_nota": round(outros / pesos["sla"], 4),
                    "diferenca_minima_por_perfil": {n: round(vantagem(alto, baixo, {**PESOS, "sla": s, "ene": e}) / s, 4)
                                                    for n, (s, e) in PERFIS.items()}}


base = Path(sys.argv[1])
d = {c: disputa(base / f"pr22_{n}_B3F_seed18501") for c, n in CARGAS.items()}
Path(sys.argv[2]).write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
