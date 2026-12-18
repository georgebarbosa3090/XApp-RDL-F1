"""Grafo de estado da rede (src/core/network_state.py): retrato da janela, alcance dos conflitos, auditoria no
registro de cada resolução e o critério de alcance do braço N12A."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.closed_loop.ric_windows import RicWindows
from src.closed_loop.window_decision import route_by_footprint
from src.core.network_state import NetworkStateGraph

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "scripts" / "certification"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import run_conflict_experiment as rce  # noqa: E402

CATALOG = rce.load_catalog()


def meid(g):
    return f"gnb_001_001_{g + 1:08x}"


def ue(i, sst, rsrp):
    """UE com o RSRP de cada célula (ID = índice + 1); a primeira da lista o atende."""
    u = {"ue_id": i, "DRB.NetworkSlicing.SST": sst, "DRB.UEThpDl": 10.0 * i, "RF.serving.RSSINR": 5.0, "DRB.RlcSduDelayDl": 2.0}
    u.update({f"RF.RSRP.cell.{c + 1}": v for c, v in rsrp.items()})
    return u


def kpm():
    # gNB 0 atende 1, 2 e 3; o UE 3 escuta a gNB 1 (a 4 dB). gNB 1 atende 4, que escuta a gNB 0 (a 2 dB). gNB 2 atende 5, isolado.
    return {meid(0): {"node": {"RRU.PrbUsedDl": 50, "RRU.PrbAvailDl": 100},
                      "ues": [ue(1, 1, {0: -80, 1: -100}), ue(2, 2, {0: -85, 1: -110}), ue(3, 1, {0: -90, 1: -94})]},
            meid(1): {"node": {"RRU.PrbUsedDl": 20, "RRU.PrbAvailDl": 100}, "ues": [ue(4, 3, {1: -88, 0: -90})]},
            meid(2): {"node": {"RRU.PrbUsedDl": 5, "RRU.PrbAvailDl": 100}, "ues": [ue(5, 1, {2: -70, 0: -120})]}}


def grafo():
    g = NetworkStateGraph(gnb_of_cell=lambda c: int(c) - 1)
    g.update(1.0, kpm(), lambda m: int(m.rsplit("_", 1)[-1], 16) - 1)
    return g


def acao(node, parameter, value=0.0, ue_id=None):
    return SimpleNamespace(node_id=node, parameter=parameter, value=value, ue_id=ue_id)


def test_snapshot_has_cells_ues_and_who_hears_whom():
    g = grafo()
    assert g.cells[0]["ues"] == 3 and g.cells[0]["RRU.PrbUsedDl"] == 50.0 and g.cells[0]["DRB.UEThpDl"] == 60.0
    assert g.ues[3]["hears"] == [1] and g.ues[4]["hears"] == [0] and g.ues[1]["hears"] == [] and g.ues[5]["hears"] == []
    rel = {(e["src"], e["relation"], e["dst"]) for e in g.edges()}
    assert ("cell:0", "SERVES", "ue:3") in rel and ("ue:3", "HEARS", "cell:1") in rel and ("ue:2", "IN_SLICE", "slice:2") in rel


def test_prb_quota_reaches_only_the_cell_and_its_ues():
    fp = grafo().footprint([acao("gnb_0", "PRB_QUOTA", 30)])
    assert fp["cells"] == [0] and fp["ues"] == 3 and fp["ues_by_slice"] == {"1": 2, "2": 1} and fp["ues_total"] == 5


def test_power_reaches_the_ues_that_hear_the_cell_and_their_cells():
    fp = grafo().footprint([acao("gnb_0", "TX_POWER", 10)])
    assert fp["cells"] == [0, 1] and fp["ues"] == 4          # os 3 da gNB 0 e o 4, da gNB 1, que a escuta
    assert set(fp["cells_kpi"]) == {"0", "1"}


def test_handover_of_one_ue_reaches_that_ue_and_both_cells():
    fp = grafo().footprint([acao("gnb_0", "HANDOVER", 1, ue_id=3)])
    assert fp["cells"] == [0, 1] and fp["ues"] == 1


def test_a3_offset_reaches_the_ues_that_can_move():
    fp = grafo().footprint([acao("gnb_0", "A3_OFFSET", 3)])
    assert fp["cells"] == [0, 1] and fp["ues"] == 1


def test_every_resolution_records_the_affected_neighbourhood():
    run = RicWindows("S1", "B3", CATALOG, "teste-grafo-estado")
    nodes = {meid(0): {"node": {"RRU.PrbUsedDl": 80, "RRU.PrbAvailDl": 100},
                       "ues": [ue(i, 1 + i % 2, {0: -80}) for i in range(1, 7)]}}
    seen = []
    try:
        for k in range(1, max(run.catalog.by_window) + 2):
            out = run.decide(round(k * run.window_s * 1000), nodes)
            seen += out["decision"].get("resolutions") or []
    finally:
        run.close()
    assert seen and all(r["vizinhanca"]["cells"] == [0] and r["vizinhanca"]["ues"] == 6 for r in seen)
    assert run.info()["network_state"]["hear_margin_db"] == 6.0


class _Router:
    def __init__(self, level):
        self.level, self.knowledge_graph = level, None

    def route(self, conflict):
        return self.level, {"level": self.level, "route_reason": "baixa complexidade"}


def test_footprint_sends_a_wide_conflict_to_the_n2_and_never_the_reverse():
    g = grafo()
    wide, narrow = SimpleNamespace(conflict_id="a", involved_xapps=[acao("gnb_0", "TX_POWER", 10)]), \
        SimpleNamespace(conflict_id="b", involved_xapps=[acao("gnb_2", "PRB_QUOTA", 30)])
    r = _Router("N1")
    assert route_by_footprint(r, g, cells=2, ues_frac=0.5) == {"cells": 2, "ues_frac": 0.5}
    level, info = r.route(wide)
    assert level == "N2" and info["level"] == "N2" and info["route_reason"].startswith("alcance: 2 célula(s), 4 de 5 UEs")
    assert r.route(narrow)[0] == "N1"                         # 1 célula, 1 de 5 UEs
    r2 = _Router("N2")
    route_by_footprint(r2, g, cells=2, ues_frac=0.5)
    assert r2.route(narrow)[0] == "N2"                        # o alcance nunca tira um conflito da RDL-N2


def test_n12a_needs_the_network_state():
    with pytest.raises(RuntimeError):
        route_by_footprint(_Router("N1"), None)
