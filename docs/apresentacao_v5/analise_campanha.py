#!/usr/bin/env python3
"""Análise da campanha S0–S8 com a RDL no SDL real (2026-12-02), só leitura da evidência.

Lê, para cada execução: o manifesto (experiments/runs), a dissecação independente do PCAP
(experiments/e2_dissection), os eventos da kpm-probe e das xApps (experiments/xapp_logs) e os vereditos de
efeito na RAN (slice_effect*.json). Escreve uma linha por execução e os agregados por modo e cenário.

Uso (no repositório da bancada):
    python analise_campanha.py --repo ~/XApp-RDL-F1 --out dados \
        --runs 'nori_S8_B3_xapps_seed96*' 'nori_S?_B3_seed950?' nori_S8_B3_seed9402 nori_S8_B3_seed9403
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional

CHAIN = ("e2_setup", "subscription", "kpm_t0", "control_request", "control_ack", "kpm_t1")


def load_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def events(path: Path) -> List[Dict[str, Any]]:
    out = []
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    pass
    except OSError:
        pass
    return out


def effect(path: Path) -> Optional[Dict[str, Any]]:
    d = load_json(path)
    if not d:
        return None
    return {
        "rule": d.get("rule"), "verdict": d.get("verdict"), "reason": d.get("reason"),
        "control_apply_time_s": d.get("control_apply_time_s"),
        "realtime_lag_end_s": d.get("realtime_lag_end_s"),
        "controls_in_pcap": d.get("controls_in_pcap"),
        "window_before": d.get("window_before"), "window_after": d.get("window_after"),
        "quotas": [(q.get("sst"), q.get("max_prb_ratio")) for q in d.get("quotas_from_pcap") or []],
        "slices": {s: {"cap": v.get("cap_max_prb_pct"), "before": v.get("throughput_before_mbps"),
                       "after": v.get("throughput_after_mbps"), "change": v.get("relative_change"),
                       "predicted": v.get("predicted_after_mbps") or (v.get("curve_prediction") or {}).get("predicted_after_mbps"),
                       "note": (v.get("curve_prediction") or {}).get("reason"), "met": v.get("met")}
                   for s, v in (d.get("slices") or {}).items()},
    }


def decision_summary(dec: Dict[str, Any]) -> Dict[str, Any]:
    res = dec.get("resolutions") or []
    return {
        "proposals": len(dec.get("proposals") or []),
        "conflicts": [r.get("conflict_type") for r in res],
        "strategies": [r.get("strategy") or r.get("strategy_used") for r in res],
        "selected": [(s.get("xapp_id"), s.get("parameter"), s.get("value")) for s in dec.get("selected") or []],
        "not_selected": len(dec.get("not_selected") or []),
        "not_actuated": len(dec.get("not_actuated") or []),
        "rejected": len(dec.get("rejected") or dec.get("safety_rejections") or []),
        "reason": dec.get("reason"),
        "decision_wall_ms": dec.get("decision_wall_ms"),
        "a1_sla_weight": (dec.get("a1_policy") or {}).get("sla_weight"),
        "a1_energy_weight": (dec.get("a1_policy") or {}).get("energy_weight"),
        "level": ((dec.get("rdl") or {}).get("route") or {}).get("level") if isinstance(dec.get("rdl"), dict) else None,
        "keys": sorted(dec.keys()),
    }


def analyse_run(repo: Path, run_id: str) -> Dict[str, Any]:
    man = load_json(repo / "experiments" / "runs" / run_id / "execution_manifest.json") or {}
    dis = load_json(repo / "experiments" / "e2_dissection" / run_id / "e2_messages.json") or {}
    ev = events(repo / "experiments" / "xapp_logs" / run_id / "kpm_probe_events.jsonl")
    roles = dis.get("chain_roles") or {}
    reqs = [e for e in ev if e.get("event") == "control_request"]
    outs = [e for e in ev if e.get("event") == "control_outcome"]
    decs_all = [e.get("decision") or {} for e in ev if e.get("event") in ("control_request", "control_decision")]
    mode = next((d.get("mode") for d in decs_all if d.get("mode")), None)
    first = reqs[0] if reqs else None
    proposals = Counter(e.get("xapp_id") for e in ev if e.get("event") == "proposal" and e.get("accepted"))
    if not proposals:   # modo catalog: as propostas vêm do catálogo, dentro da decisão
        for d in decs_all[:1]:
            proposals = Counter(p.get("xapp_id") for p in d.get("proposals") or [])
    xapps = {}
    for f in sorted((repo / "experiments" / "xapp_logs" / run_id).glob("xapp-*_events.jsonl")):
        xe = events(f)
        xapps[f.name.replace("_events.jsonl", "")] = dict(Counter(e.get("event") for e in xe))
    lat = [e["latency_ms"] for e in outs if isinstance(e.get("latency_ms"), (int, float))]
    return {
        "run_id": run_id,
        "scenario": run_id.split("_")[1],
        "mode": mode or ("xapps" if "_xapps_" in run_id else None),
        "seed": int(run_id.rsplit("seed", 1)[-1]),
        "run_status": man.get("run_status"), "exit_code": man.get("exit_code"),
        "started_at_utc": man.get("started_at_utc"), "finished_at_utc": man.get("finished_at_utc"),
        "repo_git_sha": man.get("repo_git_sha"), "xapp_src_commit": man.get("xapp_src_commit"),
        "nori_patches": [p.get("file") for p in man.get("nori_patches") or []],
        "role_counts": dis.get("role_counts") or {},
        "chain_roles": roles,
        "chain_complete": all(roles.get(r) for r in CHAIN),
        "chain_missing": [r for r in CHAIN if not roles.get(r)],
        "controls": len(reqs),
        "outcomes": dict(Counter(e.get("outcome") for e in outs)),
        "ack_latency_ms": lat,
        "correlated": sum(1 for e in outs if e.get("correlated_with_request")),
        "first_control": None if not first else {
            "trigger_kpm_seq": first.get("trigger_kpm_seq"),
            "quotas": [(q.get("sst"), q.get("max_prb_ratio")) for q in first.get("quotas") or []],
            "decision": decision_summary(first.get("decision") or {}),
        },
        "decisions": [decision_summary(d) for d in decs_all],
        "proposals_by_xapp": dict(proposals),
        "kpm_received": sum(1 for e in ev if e.get("event") == "kpm"),
        "events_kpm_probe": dict(Counter(e.get("event") for e in ev)),
        "events_xapps": xapps,
        "effect_v5": effect(repo / "experiments" / "e2_dissection" / run_id / "slice_effect.json"),
        "effect_v6": effect(repo / "experiments" / "e2_dissection" / run_id / "slice_effect_v6.json"),
        "effect_per_control": effect_per_control(repo, run_id, reqs),
    }


def effect_per_control(repo: Path, run_id: str, reqs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Leitura adicional (não é regra do certificador): vazão de cada fatia enquanto a cota de cada Control
    vigorou (do Control + 0,5 s até o Control seguinte) contra os 4 s antes dele, na série do NORI.
    O instante simulado de cada Control vem do relógio de parede do evento, mapeado pela série."""
    import csv
    from datetime import datetime
    f = repo / "experiments" / "runs" / run_id / "raw" / "slice_series.csv"
    if not f.exists() or not reqs:
        return []
    acc: Dict[int, Dict[float, float]] = defaultdict(lambda: defaultdict(float))
    wall: Dict[float, float] = {}
    with f.open() as h:
        for row in csv.DictReader(h):
            t = float(row["sim_time_s"])
            acc[int(row["sst"])][t] += float(row["rx_bytes"])
            wall[t] = float(row["wall_epoch_s"])
    pares = sorted(wall.items())

    def sim(w: float) -> Optional[float]:
        for (t0, w0), (t1, w1) in zip(pares, pares[1:]):
            if w0 <= w <= w1:
                return t0 + (t1 - t0) * (w - w0) / max(w1 - w0, 1e-9)
        return None

    def thp(sst: int, a: float, b: float) -> Optional[float]:
        pts = acc.get(sst) or {}
        ts = [t for t in sorted(pts) if a - 1e-9 <= t <= b + 1e-9]
        if len(ts) < 2 or ts[-1] - ts[0] < 0.5:
            return None
        return (pts[ts[-1]] - pts[ts[0]]) * 8 / (ts[-1] - ts[0]) / 1e6

    end = max(wall) if wall else 0.0
    ctrls = []
    for e in reqs:
        t = sim(datetime.fromisoformat(e["t_utc"].replace("Z", "+00:00")).timestamp())
        if t is not None:
            ctrls.append((t, {q.get("sst"): q.get("max_prb_ratio") for q in e.get("quotas") or []}))
    out = []
    for i, (t, q) in enumerate(ctrls):
        t_next = ctrls[i + 1][0] if i + 1 < len(ctrls) else end
        item = {"sim_time_s": round(t, 3), "quotas": q, "hold_s": round(t_next - t, 3), "slices": {}}
        for sst in sorted(acc):
            item["slices"][str(sst)] = {"before": thp(sst, t - 4.0, t), "during": thp(sst, t + 0.5, t_next)}
        out.append(item)
    return out


def aggregate(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in rows:
        groups[f"{r['mode']}:{r['scenario']}"].append(r)
    out = {}
    for key, rs in sorted(groups.items()):
        lat = [x for r in rs for x in r["ack_latency_ms"]]
        conf = Counter(c for r in rs for d in r["decisions"] for c in d["conflicts"] if c)
        out[key] = {
            "runs": len(rs),
            "success": sum(1 for r in rs if r["run_status"] == "SUCCESS"),
            "chain_complete": sum(1 for r in rs if r["chain_complete"]),
            "controls": sum(r["controls"] for r in rs),
            "acks": sum(r["outcomes"].get("ACK", 0) for r in rs),
            "failures": sum(r["outcomes"].get("FAILURE", 0) for r in rs),
            "correlated": sum(r["correlated"] for r in rs),
            "ack_latency_ms": {"n": len(lat), "median": statistics.median(lat) if lat else None,
                               "p95": sorted(lat)[int(0.95 * (len(lat) - 1))] if lat else None,
                               "max": max(lat) if lat else None},
            "conflicts": dict(conf),
            "decisions": sum(len(r["decisions"]) for r in rs),
            "not_actuated": sum(d["not_actuated"] for r in rs for d in r["decisions"]),
            "rejected": sum(d["rejected"] for r in rs for d in r["decisions"]),
            "proposals_by_xapp": dict(sum((Counter(r["proposals_by_xapp"]) for r in rs), Counter())),
            "verdict_v5": dict(Counter((r["effect_v5"] or {}).get("verdict") for r in rs)),
            "verdict_v6": dict(Counter((r["effect_v6"] or {}).get("verdict") for r in rs)),
            "first_control_quotas": dict(Counter(str(r["first_control"]["quotas"]) for r in rs if r["first_control"])),
            "realtime_lag_s": [((r["effect_v6"] or {}).get("realtime_lag_end_s")) for r in rs],
        }
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--runs", nargs="+", required=True, help="run_ids ou padrões (fnmatch) de experiments/runs")
    a = ap.parse_args()
    names = sorted(p.name for p in (a.repo / "experiments" / "runs").iterdir() if p.is_dir())
    chosen = sorted({n for pat in a.runs for n in names if fnmatch.fnmatch(n, pat)})
    rows = [analyse_run(a.repo, r) for r in chosen]
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "execucoes.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    agg = aggregate(rows)
    (a.out / "resumo.json").write_text(json.dumps(agg, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"{len(rows)} execuções")
    for k, v in agg.items():
        print(f"{k:14s} n={v['runs']:2d} cadeia={v['chain_complete']:2d} Controls={v['controls']:3d} ACK={v['acks']:3d} "
              f"FAIL={v['failures']} lat_med={v['ack_latency_ms']['median']} conflitos={v['conflicts']} "
              f"v6={v['verdict_v6']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
