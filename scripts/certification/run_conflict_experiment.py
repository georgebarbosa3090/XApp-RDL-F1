#!/usr/bin/env python3
"""
Experimento de conflito multi-xApp com atuação real na RAN simulada (ns-3.48 + 5G-LENA v5.1).

Fluxo:
  1. Lê as propostas das xApps do catálogo (simulations/ns3/conflicts/catalog.json).
  2. Aplica o baseline escolhido e produz o cronograma de ações que chega à RAN:
       B0  sem coordenação: cada proposta é aplicada no instante em que chega;
       B1  FIFO: por janela de decisão (200 ms) e alvo, vence a primeira proposta;
       B2  prioridade estática: por janela e alvo, vence a maior prioridade;
       B3  RDL-N1: as propostas de cada janela passam pelo pipeline real da xApp RDL
           (RDLxApp.process_actions: Perception, Reasoning TVS/EEVS, Refinement),
           com o relógio do Refinement substituído pelo relógio simulado.
  3. Executa o cenário ns-3 pelo executor certificado (saída ao vivo), que aplica o
     cronograma na RAN (rdl-nr-common.h) e grava a evidência em experiments/runs/<run_id>/.

O cronograma e o log de decisões viram anexos da execução (raw/), cobertos pelos hashes.
Esta é uma avaliação em malha aberta da decisão: não há E2 nem realimentação de KPM
(para isso, a pilha NORI). As ações decididas são aplicadas no fechamento da janela.

Uso:
  python scripts/certification/run_conflict_experiment.py --scenario S1 --baseline B3 --seed 1001
  python scripts/certification/run_conflict_experiment.py --scenario S1 --baseline B0 --seed 1001 --dry-run
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import math
import os
import subprocess
import sys
import tempfile
import time as _time
from collections import OrderedDict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.core import baselines as bl  # noqa: E402  regra única de B0–B2
# decisão por janela, comum a este executor, ao orquestrador e à kpm-probe (RIC real)
from src.closed_loop.window_decision import (KNOWLEDGE_ABLATION, HrdlStream, _arrival, _SimClock,  # noqa: E402,F401
                                             _target, ablate_knowledge, expand_proposals)

CATALOG = ROOT / "simulations" / "ns3" / "conflicts" / "catalog.json"
RUNNER = ROOT / "scripts" / "certification" / "run_ns3_certified.sh"
# B3: RDL-N1 atual (EEVS aditivo, padrão desde o pré-registro 09). B3A: apelido do B3, nome usado nas
# execuções do pré-registro 09. B3M: RDL-N1 com o EEVS por média, para reproduzir as campanhas até a 10.
# B3I, B3C e B3K: ablações do conhecimento da RDL-N1 (pré-registro 13); o resto do pipeline é o do B3.
BASELINES = ("B0", "B1", "B2", "B3", "B3A", "B3M", "B3I", "B3C", "B3K")
SCHEDULE_FIELDS = ["time_s", "gnb", "parameter", "value", "ue", "xapp_id", "action_id"]


def load_catalog(path: Path = CATALOG) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _windows(events: List[Dict[str, Any]], window: float) -> "OrderedDict[int, List[Dict[str, Any]]]":
    grouped: "OrderedDict[int, List[Dict[str, Any]]]" = OrderedDict()
    for e in events:
        grouped.setdefault(int(math.floor(e["t"] / window + 1e-9)), []).append(e)
    return grouped


def _entry(e: Dict[str, Any], at: float) -> Dict[str, Any]:
    return {"time_s": round(at, 6), "gnb": e["gnb"], "parameter": e["parameter"], "value": e["value"],
            "ue": e["ue"], "xapp_id": e["xapp_id"], "action_id": e["id"]}


def baseline_b0(events, window):
    """Sem coordenação: toda proposta chega à RAN no instante em que é emitida."""
    schedule = [_entry(e, e["t"]) for e in events]
    log = [{"t_close": e["t"], "proposal_ids": [e["id"]], "selected": [e["id"]], "rule": bl.B0_ON_ARRIVAL}
           for e in events]
    return schedule, log


def _per_window(events, window, baseline):
    schedule, log = [], []
    for k, group in _windows(events, window).items():
        t_close = (k + 1) * window
        winners = bl.select_per_target(group, baseline, _target, _arrival, lambda e: e["priority"])
        schedule += [_entry(w, t_close) for w in winners]
        log.append({"t_close": round(t_close, 6), "proposal_ids": [e["id"] for e in group],
                    "selected": [w["id"] for w in winners], "rule": bl.RULES[baseline]})
    return schedule, log


def baseline_b1(events, window):
    """FIFO: por janela e alvo, a primeira proposta a chegar."""
    return _per_window(events, window, "B1")


def baseline_b2(events, window):
    """Prioridade estática: por janela e alvo, a maior prioridade (empate: a mais antiga)."""
    return _per_window(events, window, "B2")


def baseline_b3(events, window, knowledge_ablation=()):
    """RDL-N1: pipeline real da xApp RDL por janela de decisão, no relógio simulado."""
    stream = HrdlStream(knowledge_ablation=knowledge_ablation)
    by_id = {e["id"]: e for e in events}
    schedule, log = [], []
    try:
        for k, group in _windows(events, window).items():
            t_close = (k + 1) * window
            selected, entry = stream.decide(group, t_close)
            schedule += [_entry(by_id[a], t_close) for a in selected if a in by_id]
            log.append(entry)
    finally:
        stream.close()
    return schedule, log


def _with_eevs(mode: str, knowledge_ablation=()):
    """RDL-N1 com a agregação do EEVS fixada (independe do ambiente)."""
    def decider(events, window):
        previous = os.environ.get("RDL_EEVS_AGGREGATION")
        os.environ["RDL_EEVS_AGGREGATION"] = mode
        try:
            return baseline_b3(events, window, knowledge_ablation)
        finally:
            if previous is None:
                os.environ.pop("RDL_EEVS_AGGREGATION", None)
            else:
                os.environ["RDL_EEVS_AGGREGATION"] = previous
    decider.__doc__ = f"RDL-N1 (RDLxApp.process_actions) com EEVS {mode}"
    return decider


EEVS_BY_BASELINE = {"B3": "additive", "B3A": "additive", "B3M": "mean",
                    **{b: "additive" for b in KNOWLEDGE_ABLATION}}
DECIDERS = {"B0": baseline_b0, "B1": baseline_b1, "B2": baseline_b2,
            "B3": _with_eevs("additive"), "B3A": _with_eevs("additive"), "B3M": _with_eevs("mean"),
            **{b: _with_eevs("additive", parts) for b, parts in KNOWLEDGE_ABLATION.items()}}


def decide(scenario_id: str, baseline: str, catalog: Dict[str, Any]):
    spec = catalog["scenarios"][scenario_id]
    events = expand_proposals(spec)
    window = float(catalog.get("decision_window_s", 0.2))
    # Topologia do cenário (vizinhança entre gNBs) para as regras entre células do B3
    topology_file = None
    if spec.get("topology"):
        import tempfile
        fd, topology_file = tempfile.mkstemp(suffix=".json", prefix="rdl_topology_")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(spec["topology"], fh)
    previous = os.environ.get("RDL_TOPOLOGY_FILE")
    if topology_file:
        os.environ["RDL_TOPOLOGY_FILE"] = topology_file
    try:
        schedule, log = DECIDERS[baseline](events, window)
    finally:
        if topology_file:
            os.remove(topology_file)
            if previous is None:
                os.environ.pop("RDL_TOPOLOGY_FILE", None)
            else:
                os.environ["RDL_TOPOLOGY_FILE"] = previous
    schedule.sort(key=lambda r: (r["time_s"], r["action_id"]))
    return spec, events, schedule, log


def _git(args: List[str]) -> Optional[str]:
    """Saída de um comando git no repositório; usa o git do WSL se o do Windows não estiver disponível."""
    candidates = [["git", "-C", str(ROOT)] + args]
    if os.name == "nt":
        candidates.append(["wsl", "-d", "Ubuntu", "--", "git", "-C", to_wsl(ROOT)] + args)
    for cmd in candidates:
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        except (FileNotFoundError, subprocess.TimeoutExpired):
            continue
        if out.returncode == 0:
            return out.stdout.replace("\0", "")
    return None


def repo_git_sha() -> str:
    """Commit atual (SHA completo). "unknown" só quando nenhum git responde, com aviso."""
    sha = (_git(["rev-parse", "HEAD"]) or "").strip()
    if not sha:
        print("[aviso] commit do repositório não identificado; decision_log fica com repo_git_sha=unknown",
              file=sys.stderr)
        return "unknown"
    return sha


def repo_dirty() -> Optional[bool]:
    """Há mudança não commitada no código que decide (src, scripts, simulations, configs)? None se o git não responde."""
    out = _git(["-c", "core.filemode=false", "-c", "core.autocrlf=true", "status", "--porcelain", "--untracked-files=normal", "--", "src", "scripts", "simulations", "configs"])
    return None if out is None else bool(out.strip())


def write_outputs(directory: Path, scenario_id, baseline, spec, events, schedule, log) -> Tuple[Path, Path]:
    schedule_path = directory / "action_schedule.csv"
    with open(schedule_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=SCHEDULE_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(schedule)
    git_sha = repo_git_sha()
    decision = {
        "scenario": scenario_id, "baseline": baseline, "ns3_scenario": spec["ns3"],
        "summary": spec.get("summary"), "conflict_window_s": spec.get("conflict_window_s"),
        "engine": "src/rdl_xapp.py RDLxApp.process_actions" if baseline in EEVS_BY_BASELINE else DECIDERS[baseline].__doc__,
        "eevs_aggregation": EEVS_BY_BASELINE.get(baseline),
        "knowledge_ablation": list(KNOWLEDGE_ABLATION.get(baseline, ())),
        "repo_git_sha": git_sha, "repo_dirty": repo_dirty(), "proposals": events, "windows": log, "schedule": schedule,
    }
    decision_path = directory / "decision_log.json"
    decision_path.write_text(json.dumps(decision, indent=2, ensure_ascii=False), encoding="utf-8")
    return schedule_path, decision_path


def to_wsl(path: Path) -> str:
    """Caminho do Windows (C:/...) para o WSL (/mnt/c/...); no Linux, um caminho C:/ não é resolvido."""
    raw = str(path).replace("\\", "/")
    if len(raw) > 1 and raw[1] == ":":
        return f"/mnt/{raw[0].lower()}{raw[2:]}"
    p = str(Path(path).resolve()).replace("\\", "/")
    if len(p) > 1 and p[1] == ":":
        return f"/mnt/{p[0].lower()}{p[2:]}"
    return p


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scenario", required=True, help="S0..S7")
    parser.add_argument("--baseline", required=True, choices=BASELINES)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--dry-run", action="store_true", help="só gera e mostra o cronograma")
    parser.add_argument("--sim-arg", action="append", default=[], help="argumento extra do cenário")
    parser.add_argument("--no-build", action="store_true",
                        help="não recompila o ns-3 (execuções paralelas; exige binário atualizado)")
    args = parser.parse_args(argv)

    catalog = load_catalog()
    if args.scenario not in catalog["scenarios"]:
        parser.error(f"cenário desconhecido: {args.scenario}")
    if not catalog["scenarios"][args.scenario].get("ns3"):
        parser.error(f"{args.scenario} só roda na bancada NORI (scripts/run_nori_scenario.sh)")
    spec, events, schedule, log = decide(args.scenario, args.baseline, catalog)
    print(f"=== {args.scenario} ({spec['ns3']}) baseline {args.baseline}: "
          f"{len(events)} propostas -> {len(schedule)} ações na RAN ===")
    for row in schedule:
        print(f"  t={row['time_s']:7.3f}s gnb={row['gnb']} {row['parameter']}={row['value']:g} "
              f"[{row['xapp_id']}] {row['action_id']}")

    run_id = args.run_id or f"nr_{args.scenario}_{args.baseline}_seed{args.seed}"
    with tempfile.TemporaryDirectory() as tmp:
        schedule_path, decision_path = write_outputs(Path(tmp), args.scenario, args.baseline, spec, events, schedule, log)
        if args.dry_run:
            print(schedule_path.read_text(encoding="utf-8"))
            return 0
        cmd = ["bash", to_wsl(RUNNER), "--scenario", spec["ns3"], "--seed", str(args.seed),
               "--baseline", args.baseline, "--run-id", run_id,
               "--action-schedule", to_wsl(schedule_path), "--attach", to_wsl(decision_path)]
        if args.baseline in EEVS_BY_BASELINE:
            cmd += ["--extra-source", "HRDL_RUNTIME"]
        if args.no_build:
            cmd += ["--no-build"]
        cmd += ["--", *spec.get("args", []), *args.sim_arg]
        if os.name == "nt":
            cmd = ["wsl", "-d", "Ubuntu", "--", *cmd]
        print("$ " + " ".join(cmd), flush=True)
        return subprocess.call(cmd)


if __name__ == "__main__":
    sys.exit(main())
