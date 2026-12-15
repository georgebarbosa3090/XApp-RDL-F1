#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""
Resumo de uma execução NORI com as xApps em pods (docs/01 §B.5): para cada xApp, o subid RMR das Indications que
recebeu (subscrição própria) e as propostas que enviou; para a RDL (kpm-probe), as decisões com as propostas de
cada xApp, as resoluções de conflito com o nível (RDL-N1 ou RDL-N2) e a origem, e os Controls com ACK.

Entrada: experiments/xapp_logs/<run_id>/ (recorte do scripts/collect_nori_run.sh). Todos os números saem dos
eventos registrados pelas xApps; nada é estimado.
Uso: python3 scripts/observe/resumo_xapps_pods.py <run_id> [--json]
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def load(path):
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def main(argv):
    if not argv:
        sys.exit(__doc__)
    run_id, as_json = argv[0], "--json" in argv
    xlog = REPO / "experiments" / "xapp_logs" / run_id
    pods = {}
    for f in sorted(xlog.glob("xapp-*_events.jsonl")):
        ev = load(f)
        subids = Counter(e.get("sub_id") for e in ev if e["event"] == "kpm")
        props = [e for e in ev if e["event"] == "proposal"]
        pods[f.name.replace("_events.jsonl", "")] = {
            "indications_by_sub_id": {str(k): v for k, v in subids.items()},
            "proposals": len(props),
            "proposals_rmr_ok": sum(1 for p in props if p.get("rmr_ok")),
            "proposals_by_parameter": dict(Counter(p.get("parameter") for p in props)),
            "results_mine": sum(1 for e in ev if e["event"] == "result" and e.get("mine")),
            "a1_policies": sum(1 for e in ev if e["event"] == "a1_policy"),
            "subscriptions": sorted({str((e.get("response") or {}).get("SubscriptionId")) for e in ev
                                     if e["event"] == "subscription_request" and isinstance(e.get("response"), dict)}),
        }
    rdl_ev = load(xlog / "kpm_probe_events.jsonl")
    rdl_subids = Counter(e.get("sub_id") for e in rdl_ev if e["event"] == "rmr_message" and e.get("mtype") == 12050)
    decisions = [e for e in rdl_ev if e["event"] in ("control_request", "control_decision")]
    seen, by_xapp, levels, sources, ctypes = set(), Counter(), Counter(), Counter(), Counter()
    rdl_info = None
    n_with_proposals = n_multi = 0
    for e in decisions:
        d = e.get("decision") or {}
        key = (d.get("kpm_node_sha256"), d.get("kpm_ues_sha256"))
        if key in seen:          # o B0 gera um control_request por Control da mesma decisão
            continue
        seen.add(key)
        rdl_info = rdl_info or d.get("rdl")
        props = d.get("proposals") or []
        if props:
            n_with_proposals += 1
        xs = {p["xapp_id"] for p in props}
        if len(xs) > 1:
            n_multi += 1
        by_xapp.update(p["xapp_id"] for p in props)
        for r in d.get("resolutions") or []:
            levels[r.get("level", "N1 (sem roteador)")] += 1
            sources[r.get("source", "H_RDL")] += 1
            ctypes[r.get("conflict_type")] += 1
    controls = [e for e in rdl_ev if e["event"] == "control_request"]
    outcomes = [e for e in rdl_ev if e["event"] == "control_outcome"]
    summary = {
        "run_id": run_id,
        "rdl": {"info": rdl_info, "indications_by_sub_id": {str(k): v for k, v in rdl_subids.items()},
                "decisions": len(seen), "decisions_with_proposals": n_with_proposals,
                "decisions_with_proposals_from_2plus_xapps": n_multi,
                "proposals_by_xapp": dict(by_xapp), "resolutions_by_level": dict(levels),
                "resolutions_by_source": dict(sources), "conflict_types": dict(ctypes),
                "controls_sent": len(controls), "control_outcomes": dict(Counter(o.get("outcome") or o.get("mtype_name") or o.get("mtype") for o in outcomes)),
                "foreign_acks": sum(1 for e in rdl_ev if e["event"] == "control_outcome_foreign")},
        "xapps": pods,
    }
    if as_json:
        print(json.dumps(summary, indent=1, ensure_ascii=False))
        return
    r = summary["rdl"]
    print(f"== {run_id}")
    print(f"RDL: {r['info']}")
    print(f"  Indications por subid: {r['indications_by_sub_id']}")
    print(f"  decisões: {r['decisions']}; com propostas: {r['decisions_with_proposals']}; "
          f"com propostas de 2 ou mais xApps: {r['decisions_with_proposals_from_2plus_xapps']}")
    print(f"  propostas por xApp: {r['proposals_by_xapp']}")
    print(f"  resoluções por nível: {r['resolutions_by_level']}; por origem: {r['resolutions_by_source']}")
    print(f"  tipos de conflito: {r['conflict_types']}")
    print(f"  Controls: {r['controls_sent']}; resultados: {r['control_outcomes']}; ACK alheio: {r['foreign_acks']}")
    print(f"{'xApp':28} {'subid: Indications':28} {'propostas':>9} {'recusas':>8} {'A1':>3}")
    for name, p in pods.items():
        print(f"{name:28} {json.dumps(p['indications_by_sub_id']):28} {p['proposals']:>9} {p['results_mine']:>8} "
              f"{p['a1_policies']:>3}  {p['proposals_by_parameter']}")


if __name__ == "__main__":
    main(sys.argv[1:])
