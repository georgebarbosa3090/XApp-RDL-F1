#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Grava ``raw/closed_loop_log.jsonl`` de uma execução do NORI v3.00, no formato da malha nativa.

É o arquivo que o extrator de treino da Fase 2 lê (``experiments/closed_loop/extrair_transicoes.py``): um cabeçalho e
uma linha por janela, com KPM, propostas, decisão e ações. Tudo sai de ``ric/kpm-probe_events.jsonl.gz``; o KPM passa
pela mesma conversão da decisão ao vivo (``src/closed_loop/ric_xapps.py``, ``NativeKpm``), com as Indications de cada
janela achadas pelo sha256 e o estado das células na ordem em que a RDL o viu.

    python scripts/closed_loop/registro_nori3.py experiments/runs/<execução> [...]
"""

import gzip
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from src.closed_loop.multicell_loop import cell_of_gnb_index  # noqa: E402
from src.closed_loop.ric_xapps import NativeKpm  # noqa: E402


def _entry(hashes: Dict[str, Any], seen: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """KPM de um nó na janela, das Indications registradas (KeyError se faltar alguma)."""
    ues: Dict[Any, Dict[str, Any]] = {}
    for sha in filter(None, (hashes.get("ues") or "").split(",")):
        for ue in seen[sha]["ues"]:
            ues.setdefault(ue["ue_id"], {"ue_id": ue["ue_id"],
                                         "measurements": {k: v for k, v in ue.items() if k != "ue_id"}})
    return {"node": seen[hashes["node"]]["node"], "ues": list(ues.values())}


def build(run: Path) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """(cabeçalho, janelas) da execução."""
    manifest = json.loads((run / "execution_manifest.json").read_text(encoding="utf-8"))
    native = NativeKpm(json.loads((run / "raw/cenario_resolvido.json").read_text(encoding="utf-8")))
    seen: Dict[str, Dict[str, Any]] = {}
    state: Dict[str, Any] = {}
    start: Dict[str, Any] = {}
    windows: List[Dict[str, Any]] = []
    with gzip.open(run / "ric/kpm-probe_events.jsonl.gz", "rt", encoding="utf-8") as fh:
        for e in map(json.loads, filter(str.strip, fh)):
            if e["event"] == "kpm":
                seen[e["sha256"]] = e
            elif e["event"] == "window_run_start":
                start, state = e, e.get("ran_state") or {}
            elif e["event"] == "ran_state":
                state = e["cells"]
            elif e["event"] == "window_decision":
                t_s = e["t_ms"] / 1000.0
                kpm = native.convert({m: _entry(h, seen) for m, h in e["kpm_sha256"].items()}, t_s, state)
                out = {a["action_id"] for a in e["not_actuated"]}
                chosen = set(e["decision"].get("selected") or []) - out
                windows.append({"type": "window", "t": t_s, "kpm": kpm, "a1": e.get("a1_policy"),
                                "proposals": e["proposals"], "decision": e["decision"],
                                "actions": [p for p in e["proposals"] if p["id"] in chosen]})
    offered = native.offered()
    if not windows or not offered:
        raise ValueError(f"{run.name}: {len(windows)} janelas e {len(native.imsis)} de {len(native.profiles)} UEs no KPM")
    gnbs = [{"gnb": c["gnb"], "cell_id": cell_of_gnb_index(c["gnb"])} for c in windows[0]["kpm"]["cells"]]
    return {"type": "header", "scenario": start.get("scenario"), "baseline": start.get("arm"),
            "seed": manifest["seed"], "window_s": start.get("window_s"), "rdl_n2": start.get("rdl_n2"),
            "source": "ric/kpm-probe_events.jsonl.gz", "backend": manifest.get("backend"),
            "hello": {"gnbs": gnbs, "ue_offered_mbps": offered}}, windows


def write(run: Path) -> int:
    header, windows = build(run)
    with open(run / "raw/closed_loop_log.jsonl", "w", encoding="utf-8", newline="\n") as fh:
        for line in (header, *windows):
            fh.write(json.dumps(line, ensure_ascii=False) + "\n")
    return len(windows)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    for arg in sys.argv[1:]:
        print(f"{Path(arg).name}: {write(Path(arg))} janelas em raw/closed_loop_log.jsonl")
