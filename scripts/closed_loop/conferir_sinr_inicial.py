#!/usr/bin/env python3
"""
Pedidos de potência da Beamformer e da CCO feitos antes da primeira medida de SINR (docs/07, achado 126).

O NORI informa ``RF.serving.RSSINR`` igual a 0 até a primeira medida de cada UE. Este script lê ``raw/closed_loop_log.jsonl``
e conta, por braço, os aumentos de potência que as duas xApps pediram e o que o KPM da mesma janela mostrava:
  beamformer  causado pelo zero: a célula tem UE com SINR 0 e, só com os UEs medidos, a média não fica abaixo de 10 dB;
  cco         sem base: menos de 20 % dos UEs da célula com SINR < 0 dB ou RSRP da própria célula < -115 dBm.
Não lê nenhuma medida de comparação entre braços. Execução repetida em mais de uma pasta conta uma vez.

Uso: python scripts/closed_loop/conferir_sinr_inicial.py <pasta experiments/runs>... [--padrao '*_S6_*']
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path


def caused_by_zero(sinrs):
    """A média só fica abaixo de 10 dB (``bf_min_sinr_db``) por causa dos zeros?"""
    measured = [x for x in sinrs if x]
    return len(measured) < len(sinrs) and (not measured or sum(measured) / len(measured) >= 10.0)


def has_edge(ues, cell_id):
    """A regra da CCO: mais de 20 % dos UEs na borda."""
    edge = sum((u["sinr_db"] or 0.0) < 0.0 or u["rsrp_dbm"].get(str(cell_id), 0.0) < -115.0 for u in ues)
    return bool(ues) and edge / len(ues) > 0.2


def count(run: Path) -> Counter:
    out = Counter(execucoes=1)
    for w in map(json.loads, (run / "raw/closed_loop_log.jsonl").open(encoding="utf-8")):
        if w["type"] != "window":
            continue
        selected = set(w["decision"].get("selected") or [])
        cells = {c["gnb"]: c for c in w["kpm"]["cells"]}
        for p in w.get("proposals") or []:
            cell = cells.get(p["gnb"])
            if p["parameter"] != "TX_POWER" or p["xapp_id"] not in ("beamformer", "cco") or cell is None \
                    or p["value"] <= (cell["tx_power_dbm"] or 0.0):
                continue
            ues = [u for u in w["kpm"]["ues"] if u["gnb"] == p["gnb"] and u["connected"]]
            name = p["xapp_id"]
            out[f"{name}: aumentos pedidos"] += 1
            bad = caused_by_zero([u["sinr_db"] for u in ues if u["sinr_db"] is not None]) if name == "beamformer" \
                else not has_edge(ues, cell["cell_id"])
            if bad:
                out[f"{name}: sem base"] += 1
                out[f"{name}: sem base e aceitos"] += p["id"] in selected
                out[f"{name}: execucoes com algum sem base"] |= 1
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pastas", nargs="+", type=Path)
    ap.add_argument("--padrao", default="*_S6*_seed*")
    args = ap.parse_args()
    runs = {}
    for folder in args.pastas:
        for run in sorted(folder.expanduser().glob(args.padrao)):
            if (run / "raw/closed_loop_log.jsonl").exists():
                runs.setdefault(run.name, run)
    groups = defaultdict(Counter)
    for name, run in runs.items():
        m = re.match(r"(?P<pre>.+?)_(?P<sc>S\d+[A-Z]?)(?:x\d+)?_(?P<arm>.+)_seed\d+$", name)
        if m:
            c = count(run)
            groups[(m["sc"], m["arm"])].update(c)
            groups[(m["sc"], "todos")].update(c)
    for key, c in sorted(groups.items()):
        print(*key, json.dumps(dict(c), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
