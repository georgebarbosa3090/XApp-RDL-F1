#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Procura conflitos implícitos em execuções já gravadas do RIC real, com o mesmo código da janela ao vivo, sem simular.

    python scripts/closed_loop/refazer_implicito.py [--json saida.json] <execução> ...

Lê ``ric/kpm-probe_events.jsonl.gz``: o KPM de cada janela, os controles escolhidos e o estado confirmado pela RAN.
"""

import argparse
import gzip
import json
import multiprocessing as mp
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts.closed_loop.registro_nori3 import _entry  # noqa: E402
from src.closed_loop.implicit_watch import ImplicitWatch, cell_metrics  # noqa: E402


def refaz(run):
    """Achados e contagens da execução; ``celulas_com_teto`` e ``celulas_desligadas``: janelas de célula conferidas."""
    vigia, visto, estado, achados, teto, sono, maior = ImplicitWatch(), {}, {}, [], 0, 0, None
    cab = {"execucao": Path(run).name}
    with gzip.open(Path(run) / "ric/kpm-probe_events.jsonl.gz", "rt", encoding="utf-8") as fh:
        for e in map(json.loads, filter(str.strip, fh)):
            if e["event"] == "kpm":
                visto[e["sha256"]] = e
            elif e["event"] == "window_run_start":
                estado = e.get("ran_state") or {}
                cab.update(cenario=e.get("scenario"), braco=e.get("arm"))
            elif e["event"] == "ran_state":
                estado = e["cells"]
            elif e["event"] == "window_decision":
                kpm = {m: _entry(h, visto) for m, h in e["kpm_sha256"].items()}
                fora = {a["action_id"] for a in e["not_actuated"]}
                ids = set(e["decision"].get("selected") or []) - fora
                vigia.decided(e["proposals"], [p for p in e["proposals"] if p["id"] in ids], e["t_ms"] / 1000.0)
                achados += vigia.observe(e["t_ms"], kpm, estado, bool(e.get("prb_by_slice")))
                for (nome, p), c in vigia._confirmed.items():
                    sono += p == "CELL_STATE" and c.value == 0
                    teto += p == "PRB_QUOTA" and c.value < 100
                for m, k in kpm.items():
                    nome = f"gnb_{int(m.rsplit('_', 1)[-1], 16) - 1}"
                    c, x = vigia._confirmed.get((nome, "PRB_QUOTA")), cell_metrics(k, bool(e.get("prb_by_slice")))
                    uso = x.get("sst1_prb_share_pct", x.get("cell_prb_share_pct"))
                    if c and c.value < 100 and uso is not None and e["t_ms"] / 1000.0 - c.t_ack >= vigia.detector.grace_s:
                        maior = max(uso - c.value, maior if maior is not None else -999.0)
    return {**cab, **vigia.summary(), "celulas_com_teto": teto, "celulas_desligadas": sono,
            "maior_excesso_sobre_o_teto": None if maior is None else round(maior, 1), "achados": achados}


def resume(linhas):
    por = {}
    for r in linhas:
        c = por.setdefault(r["cenario"], dict.fromkeys(("execucoes", "conferencias", "com_teto", "desligadas", "achados", "erros"), 0))
        for k, v in (("execucoes", 1), ("conferencias", r["checks"]), ("com_teto", r["celulas_com_teto"]),
                     ("desligadas", r["celulas_desligadas"]), ("achados", r["findings"]), ("erros", r["errors"])):
            c[k] += v
        x, m = r["maior_excesso_sobre_o_teto"], c.setdefault("maior_excesso_sobre_o_teto", None)
        c["maior_excesso_sobre_o_teto"] = m if x is None else x if m is None else max(x, m)
    return {"cenarios": dict(sorted(por.items())), "com_achado": [r for r in linhas if r["achados"]]}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    with mp.Pool(min(2, mp.cpu_count())) as p:
        out = resume(p.map(refaz, sorted(set(a.execucoes)), chunksize=1))
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for cen, c in out["cenarios"].items():
        print(cen, c)
    for r in out["com_achado"]:
        for f in r["achados"]:
            print(r["execucao"], f["t"], f["node_id"], f["detail"], "| dono:", f["committed_xapp"], "| suspeitas:", ", ".join(f["suspects"]))


if __name__ == "__main__":
    main()
