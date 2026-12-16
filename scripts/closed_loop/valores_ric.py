#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""
Valores do Helm para um cenário na decisão por janela com xApps reais (NORI v3.00 e Near-RT RIC).

As xApps são as da malha nativa: os papéis do catálogo mais os ``extra_roles`` do closed_loop.json. Exceção: o papel
``traffic_steering`` usa a derivada (TS-GR), porque o TS original não avisa o fim da janela.

    python scripts/closed_loop/valores_ric.py S5 xapps  > valores-xapps.yaml   # chart xapps-proponentes
    python scripts/closed_loop/valores_ric.py S5 sonda  > valores-sonda.yaml   # chart xapp-kpm-probe
    python scripts/closed_loop/valores_ric.py S5 assinaturas                   # --assinaturas do nori-nli

A saída é JSON, que o Helm aceita como YAML.
"""

import importlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

# classe -> (nome do pod, kind do xapp_pod.py, permutação das métricas do KPM, tipos A1)
PODS = {
    "RanSlicer": ("ranslicer", "ranslicer", 1, [21000]),
    "EnergySaver": ("energysaver", "energysaver", 2, [21001]),
    "EmbbThroughput": ("embb-throughput", "embb_throughput", 3, []),
    "QSlice": ("qslice", "qslice", 4, []),
    "CoverageCapacityOptimizer": ("cco", "cco", 5, []),
    "UeFairnessScheduler": ("ue-scheduler", "ue_scheduler", 6, []),
    "MobilityRobustnessOptimizer": ("mro", "mro", 7, []),
    "LoadBalancer": ("load-balancer", "load_balancer", 8, []),
    "Beamformer": ("beamformer", "beamformer", 9, []),
    "IsacRadar": ("isac-radar", "isac_radar", 10, []),
    "TrafficSteeringDerivada": ("ts-gr", "traffic_steering_derivada", 12, []),
    "RogueDerivada": ("rogue", "rogue_xapp", 13, []),
}


def _load(*parts: str) -> Dict[str, Any]:
    return json.loads(ROOT.joinpath("simulations", *parts).read_text(encoding="utf-8"))


def scenario_xapps(scenario: str) -> List[Tuple[str, str, str]]:
    """(papel, módulo, classe) das xApps do cenário, sem repetição."""
    catalog, cfg = _load("ns3", "conflicts", "catalog.json"), _load("ns3", "conflicts", "closed_loop.json")
    sc = cfg["scenarios"].get(scenario) or {}
    out, seen = [], set()
    for role in sorted({p["xapp_id"] for p in catalog["scenarios"][scenario]["proposals"]} | set(sc.get("extra_roles", []))):
        rc = cfg["roles"][role]
        if rc.get("same_as"):
            role, rc = rc["same_as"], cfg["roles"][rc["same_as"]]
        if role in seen:
            continue
        seen.add(role)
        rc = rc.get("derivado", rc)
        if "class" not in rc or rc["class"] not in PODS:
            raise SystemExit(f"{scenario}: o papel {role} não tem pod no RIC")
        out.append((role, rc["module"], rc["class"]))
    return out


def values(scenario: str, chart: str) -> Any:
    cfg = _load("ns3", "conflicts", "closed_loop.json")
    period = int(round(1000 * _load("nori", "cenarios", f"{scenario}.json")["janelaDecisao"]))
    kpm = {"reportingPeriodMs": period, "granularityPeriodMs": period}
    xapps = scenario_xapps(scenario)
    if chart == "assinaturas":
        return len(xapps) + 1                  # cada xApp e a RDL (kpm-probe)
    if chart == "sonda":
        ids = [getattr(importlib.import_module(m), c).XAPP_ID for _, m, c in xapps]
        return {"kpm": kpm, "rc": {"enabled": True, "decision": "window", "scenario": scenario,
                                   "window": {"proposals": "xapps", "xapps": ids}}}
    if chart == "xapps":
        sc = {**cfg.get("defaults", {}), **(cfg["scenarios"].get(scenario) or {})}
        pods = [PODS[c] for _, _, c in xapps]
        return {"kpm": kpm, "windowMarks": True,
                "window": {"hour": str(sc.get("hour", 2)), "neighbors": (sc.get("topology") or {}).get("neighbors", {})},
                "xapps": [{"name": n, "kind": k, "measPerm": p, "a1Types": a, "enabled": True} for n, k, p, a in pods]}
    raise SystemExit(f"chart desconhecido: {chart} (xapps, sonda ou assinaturas)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    print(json.dumps(values(sys.argv[1], sys.argv[2]), ensure_ascii=False, indent=2))
