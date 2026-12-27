"""Troca da ordem de chegada (pré-registro 23), com as propostas gravadas na referência S6Ex12, semente 9901."""
import json
from pathlib import Path

import pytest

from scripts.closed_loop.ordem_chegada_mappo import inverte

LOG = Path(__file__).resolve().parents[2] / "experiments/runs/pr23ref_S6Ex12_N12_seed9901/raw/closed_loop_log.jsonl"


@pytest.mark.skipif(not LOG.exists(), reason="execução fora deste checkout")
def test_inverte_so_a_ordem_das_xapps():
    with LOG.open(encoding="utf-8") as fh:
        propostas = next(e for e in map(json.loads, fh) if e["type"] == "window" and e["proposals"])["proposals"]
    outra = inverte(propostas)
    xapps = lambda ps: list(dict.fromkeys(p["xapp_id"] for p in ps))
    assert len(xapps(propostas)) > 1 and xapps(outra) == xapps(propostas)[::-1]
    assert [p["arrival"] for p in outra] == list(range(1, len(propostas) + 1))
    sem_ordem = lambda ps: sorted(json.dumps({k: v for k, v in p.items() if k != "arrival"}, sort_keys=True) for p in ps)
    assert sem_ordem(outra) == sem_ordem(propostas)
    for x in xapps(propostas):
        assert [p["id"] for p in outra if p["xapp_id"] == x] == [p["id"] for p in propostas if p["xapp_id"] == x]
