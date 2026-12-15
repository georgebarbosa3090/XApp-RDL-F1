#!/usr/bin/env python3
# Autor: George Barbosa
"""
Refaz, sem ns-3, as decisões de execuções reais do B3 em malha fechada com os braços de ablação do conhecimento
(B3I, B3C e B3K; pré-registro 13). Mostra em que janelas a decisão mudaria.

Para cada execução, as propostas e as políticas A1 gravadas em ``raw/closed_loop_log.jsonl`` são entregues, na mesma
ordem, ao pipeline real. O B3 é refeito primeiro: se ele não reproduz as decisões gravadas, a execução é marcada
com ``b3_reproduz = false`` e não serve para comparar os braços.

Limite: depois da primeira janela diferente, a RAN e as xApps teriam reagido de outro modo, e as propostas seguintes
seriam outras. Por isso só a **primeira** divergência é exata; a contagem total é indicativa. O efeito na rede só se
mede rodando o ns-3.

Uso: python scripts/closed_loop/refazer_decisoes.py --saida resultado.json DIR_DA_EXECUCAO [...]
     (precisa do DBaaS, como a xApp: DBAAS_SERVICE_HOST e DBAAS_SERVICE_PORT)
"""

import argparse
import json
import os
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "scripts" / "certification"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import run_conflict_experiment as rce  # noqa: E402
from scripts.closed_loop.orchestrator import CLOSED_LOOP_CFG, WindowBaseline  # noqa: E402

ARMS = ("B3", *rce.KNOWLEDGE_ABLATION)


def topology_of(scenario: str) -> Dict[str, Any]:
    """Mesma ordem do orquestrador: a topologia do catálogo e, sem ela, a do closed_loop.json."""
    spec = rce.load_catalog()["scenarios"].get(scenario, {})
    cfg = json.loads(CLOSED_LOOP_CFG.read_text(encoding="utf-8"))["scenarios"].get(scenario, {})
    return spec.get("topology") or cfg.get("topology") or {}


def replay(windows: List[Dict[str, Any]], arm: str, topology: Dict[str, Any]) -> List[List[str]]:
    """Ids selecionados em cada janela, com o braço ``arm``, num namespace próprio do SDL."""
    from src.infrastructure.sdl_repository import SdlRepository
    before = {k: os.environ.get(k) for k in ("RDL_TOPOLOGY_FILE", "RDL_SDL_NAMESPACE")}
    os.environ["RDL_SDL_NAMESPACE"] = namespace = f"refazer-{uuid.uuid4().hex[:12]}"
    fd, topo_file = tempfile.mkstemp(suffix=".json", prefix="rdl_topology_")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(topology, fh)
    os.environ["RDL_TOPOLOGY_FILE"] = topo_file
    decider = None
    try:
        decider = WindowBaseline(arm)
        out = []
        for w in windows:
            policy = ((w.get("a1") or {}).get("policies") or {}).get("20001")
            if policy:
                decider.stream.app.a1_policies.put_policy("20001", "greenran-rdl", policy)
            governance = ((w.get("a1") or {}).get("governanca") or {}).get("20000")
            if governance and governance.get("accepted"):
                decider.stream.app.a1_policies.put_policy("20000", "rdl-governance", governance["body"])
            actions, _ = decider.decide(w["proposals"], float(w["t"]))
            out.append(sorted(a["id"] for a in actions))
        return out
    finally:
        if decider is not None:
            decider.close()
        repo = SdlRepository(namespace=namespace)
        repo.clear()
        repo.close()
        os.remove(topo_file)
        for k, v in before.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def analyse(run_dir: Path) -> Dict[str, Any]:
    with open(run_dir / "raw" / "closed_loop_log.jsonl", encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh]
    header = rows[0]
    windows = [r for r in rows if r.get("type") == "window"]
    topology = topology_of(header["scenario"])
    recorded = [sorted(w["decision"].get("selected") or []) for w in windows]
    decided = {arm: replay(windows, arm, topology) for arm in ARMS}
    result: Dict[str, Any] = {
        "run": run_dir.name, "scenario": header["scenario"], "seed": header["seed"], "windows": len(windows),
        "windows_with_proposals": sum(1 for w in windows if w["proposals"]),
        "b3_reproduz": decided["B3"] == recorded,
        "b3_janelas_diferentes_do_registro": sum(a != b for a, b in zip(decided["B3"], recorded)),
        "arms": {},
    }
    for arm in rce.KNOWLEDGE_ABLATION:
        changed = [i for i, (a, b) in enumerate(zip(decided[arm], decided["B3"])) if a != b]
        entry: Dict[str, Any] = {"janelas_diferentes_do_b3": len(changed)}
        if changed:
            i = changed[0]
            props = {p["id"]: p for p in windows[i]["proposals"]}
            show = lambda ids: [f"{props[a]['xapp_id']} gnb={props[a]['gnb']} {props[a]['parameter']}="
                                f"{props[a]['value']:g}" for a in ids]
            entry["primeira"] = {"t": windows[i]["t"],
                                 "so_na_ablacao": show(sorted(set(decided[arm][i]) - set(decided["B3"][i]))),
                                 "so_no_b3": show(sorted(set(decided["B3"][i]) - set(decided[arm][i])))}
        result["arms"][arm] = entry
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs", nargs="+", type=Path)
    ap.add_argument("--saida", type=Path, help="grava o resultado em JSON")
    args = ap.parse_args(argv)
    results = []
    for run_dir in args.runs:
        r = analyse(run_dir)
        results.append(r)
        print(f"{r['run']}: B3 reproduz={r['b3_reproduz']} ({r['b3_janelas_diferentes_do_registro']} dif.) | "
              + " | ".join(f"{a}: {e['janelas_diferentes_do_b3']} {e.get('primeira', '')}"
                           for a, e in r["arms"].items()), flush=True)
    if args.saida:
        args.saida.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
