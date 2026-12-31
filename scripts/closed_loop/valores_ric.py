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
    python scripts/closed_loop/valores_ric.py S6Gx06 xapps beamformer.bf_beam_margin_db=1000   # muda um parâmetro da xApp

Cenário com ``_xapps`` no próprio arquivo (S6E) tem a lista de papéis em ordem e os degraus de escala: ``S6Ex04`` é o
S6E com as 4 primeiras xApps. A rede e o tráfego são os mesmos em todos os degraus. ``variantes`` traz as xApps acima de 12:
a mesma classe do papel ``base``, em pod próprio, com outro ``xapp_id`` e outros parâmetros (docs/preregistros/31).
O degrau 00 (``S5x00``, ``S6Ex00``) troca as xApps do cenário pela de teste da margem do A3 (docs/preregistros/24).

A saída é JSON, que o Helm aceita como YAML.
"""

import importlib
import json
import re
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
# xApp de teste, sozinha no degrau 00 de qualquer cenário (pré-registro 24): S5x00, S6Ex00
A3_PROBE, A3_PROBE_POD = ("a3_probe", "src.xapps.proprias", "A3Probe"), ("a3-probe", "a3_probe", 14, [])


def _load(*parts: str) -> Dict[str, Any]:
    return json.loads(ROOT.joinpath("simulations", *parts).read_text(encoding="utf-8"))


def scale(scenario: str) -> Tuple[str, Dict[str, Any], int]:
    """``S6Ex04`` -> (``S6E``, ``_xapps`` do arquivo, 4); cenário sem escala -> (cenário, {}, 0)."""
    m = re.fullmatch(r"(\w+)x(\d\d)", scenario)
    base = m[1] if m else scenario
    if m and m[2] == "00":
        return base, {}, 0
    path = ROOT / "simulations/nori/cenarios" / f"{base}.json"
    spec = (json.loads(path.read_text(encoding="utf-8")).get("_xapps") or {}) if path.exists() else {}
    if not spec:
        if m:
            raise SystemExit(f"{base}: o cenário não tem degraus de xApps")
        return scenario, {}, 0
    if not m or int(m[2]) not in spec["degraus"]:
        raise SystemExit(f"{scenario}: indique o degrau, por exemplo {base}x{spec['degraus'][0]:02d} {spec['degraus']}")
    return base, spec, int(m[2])


def scenario_xapps(scenario: str) -> List[Tuple[str, str, str]]:
    """(papel, módulo, classe) das xApps do cenário, sem repetição."""
    if scenario.endswith("x00"):
        return [A3_PROBE]
    catalog, cfg = _load("ns3", "conflicts", "catalog.json"), _load("ns3", "conflicts", "closed_loop.json")
    _, spec, n = scale(scenario)
    if spec:
        roles = spec["ordem"][:n]
    else:
        sc = cfg["scenarios"].get(scenario) or {}
        roles = sorted({p["xapp_id"] for p in catalog["scenarios"][scenario]["proposals"]} | set(sc.get("extra_roles", [])))
    out, seen = [], set()
    variantes = spec.get("variantes", {})
    for role in roles:
        rc = cfg["roles"][variantes[role]["base"] if role in variantes else role]
        if rc.get("replay_catalog"):               # evento do cenário, não é xApp: a RDL o injeta (ric_windows.py)
            continue
        if rc.get("same_as"):
            role, rc = role if role in variantes else rc["same_as"], cfg["roles"][rc["same_as"]]
        if role in seen:
            continue
        seen.add(role)
        rc = rc.get("derivado", rc)
        if "class" not in rc or rc["class"] not in PODS:
            raise SystemExit(f"{scenario}: o papel {role} não tem pod no RIC")
        out.append((role, rc["module"], rc["class"]))
    return out


def catalog_neighbors(scenario: str) -> Dict[str, List[str]]:
    """Vizinhança do catálogo nos dois sentidos, como ``load_neighbors`` a entrega às xApps na malha nativa."""
    topology = (_load("ns3", "conflicts", "catalog.json")["scenarios"].get(scenario) or {}).get("topology") or {}
    out: Dict[str, set] = {}
    for a, bs in (topology.get("neighbors") or {}).items():
        for b in bs:
            out.setdefault(a, set()).add(b)
            out.setdefault(b, set()).add(a)
    return {k: sorted(v) for k, v in sorted(out.items())}


def set_params(vals: Dict[str, Any], scenario: str, items: List[str]) -> Dict[str, Any]:
    """``papel.parâmetro=valor`` nos valores do chart das xApps. O pod grava em cada execução os parâmetros que usou."""
    pods = {r: (p, getattr(importlib.import_module(m), c)) for (r, m, c), p in zip(scenario_xapps(scenario), vals["xapps"])}
    for item in items:
        key, _, value = item.partition("=")
        role, _, param = key.partition(".")
        if role not in pods or param not in pods[role][1].DEFAULTS:
            raise SystemExit(f"{scenario}: {key} não é parâmetro de uma xApp do cenário")
        pod, cls = pods[role]
        pod.setdefault("xappId", cls.XAPP_ID)
        pod["params"] = {**pod.get("params", {}), param: json.loads(value)}
    return vals


def values(scenario: str, chart: str) -> Any:
    cfg = _load("ns3", "conflicts", "closed_loop.json")
    base, spec, _ = scale(scenario)
    variantes = spec.get("variantes", {})
    period = int(round(1000 * _load("nori", "cenarios", f"{base}.json")["janelaDecisao"]))
    kpm = {"reportingPeriodMs": period, "granularityPeriodMs": period}
    xapps = scenario_xapps(scenario)
    if chart == "assinaturas":
        return len(xapps) + 1                  # cada xApp e a RDL (kpm-probe)
    if chart == "sonda":
        ids = [r if r in variantes else getattr(importlib.import_module(m), c).XAPP_ID for r, m, c in xapps]
        return {"kpm": kpm, "rc": {"enabled": True, "decision": "window", "scenario": base,
                                   "window": {"proposals": "xapps", "xapps": ids}}}
    if chart == "xapps":
        sc = {**cfg.get("defaults", {}), "topology": {"neighbors": catalog_neighbors(scenario)},
              **(cfg["scenarios"].get(scenario) or {}), **spec}
        pods = [{"name": n, "kind": k, "measPerm": p, "a1Types": a, "enabled": True}
                for n, k, p, a in (A3_PROBE_POD if x == A3_PROBE else PODS[x[2]] for x in xapps)]
        ordem = list(variantes)
        for (role, _, _), pod in zip(xapps, pods):
            if role in variantes:            # cada uma com a própria permutação do KPM, depois da última de PODS e da A3Probe
                pod.update(name=role.replace("_", "-"), measPerm=15 + ordem.index(role), a1Types=[],
                           xappId=role, params=variantes[role]["params"])
        return {"kpm": kpm, "windowMarks": True,
                "window": {"hour": str(sc.get("hour", 2)), "neighbors": (sc.get("topology") or {}).get("neighbors", {})},
                "xapps": pods}
    raise SystemExit(f"chart desconhecido: {chart} (xapps, sonda ou assinaturas)")


if __name__ == "__main__":
    if len(sys.argv) < 3 or (len(sys.argv) > 3 and sys.argv[2] != "xapps"):
        raise SystemExit(__doc__)
    saida = values(sys.argv[1], sys.argv[2])
    print(json.dumps(set_params(saida, sys.argv[1], sys.argv[3:]) if sys.argv[3:] else saida, ensure_ascii=False, indent=2))
