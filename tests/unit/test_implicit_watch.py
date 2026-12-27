# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Conflito implícito no modo por janela: acha, registra e não muda decisão nenhuma (docs/02 §B.4, achado 120)."""

import json
from pathlib import Path

import pytest

from scripts.certification import run_conflict_experiment as rce
from src.closed_loop.implicit_watch import ImplicitWatch, cell_metrics
from src.closed_loop.ric_windows import RicWindows
from tests.unit.test_ric_windows import captured, feed, meid_of, probe  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]
CLOSED_LOOP = json.loads((ROOT / "simulations/ns3/conflicts/closed_loop.json").read_text(encoding="utf-8"))
NODE = "gnb_268_341_00000001"


def kpm(prb=0, thp_kbps=0.0, sst=1, total=100):
    ue = {"ue_id": 1, "measurements": {"DRB.UEThpDl": thp_kbps, "RRU.PrbUsedDl": prb, "DRB.NetworkSlicing.SST": sst}}
    return {NODE: {"node": {"RRU.PrbUsedDl": prb, "RRU.PrbTotDl": 100 * prb // total, "RRU.PrbAvailDl": total}, "ues": [ue]}}


def cells(sleeping=False, quota=100.0):
    return {"gnb_0": {"sleeping": sleeping, "prb_quota": quota}}


def windows(watch, samples, sliced=False):
    """``samples``: (KPM, estado confirmado) por janela de 200 ms. Achados, com a janela em que saíram."""
    return [(200 * i, f) for i, (k, c) in enumerate(samples, 1) for f in watch.observe(200 * i, k, c, sliced)]


def test_sleeping_cell_with_traffic_is_found_once_after_grace_and_persistence():
    w = ImplicitWatch(grace_s=2.0, persistence=3)
    w.decided([{"gnb": 0, "xapp_id": "cco"}, {"gnb": 0, "xapp_id": "es"}],
              [{"gnb": 0, "parameter": "CELL_STATE", "value": 0.0, "xapp_id": "es"}], 0.2)
    out = windows(w, [(kpm(50, 9000.0), cells(True))] * 30)
    # confirmado em 0,2 s, conferido a partir de 2,2 s, com três janelas seguidas
    assert [t for t, _ in out] == [2600]
    f = out[0][1]
    assert (f["committed_xapp"], f["suspects"], f["t"]) == ("es", ["cco"], 2.6)
    assert w.summary() == {"checks": 30, "findings": 1, "errors": 0}


def test_short_excess_awake_cell_and_new_value_are_not_conflicts():
    quiet, busy = (kpm(), cells(True)), (kpm(50, 9000.0), cells(True))
    assert windows(ImplicitWatch(2.0, 3), [quiet] * 12 + [busy, busy, quiet] * 5) == []
    assert windows(ImplicitWatch(2.0, 3), [(kpm(50, 9000.0), cells())] * 30) == []
    # o teto muda a cada 1,8 s: o prazo de graça recomeça
    assert windows(ImplicitWatch(2.0, 3), [(kpm(90), cells(quota=40.0 + 10 * (i // 9 % 2))) for i in range(40)]) == []


@pytest.mark.parametrize("sliced,sst,found", [(False, 1, 1), (False, 2, 1), (True, 1, 1), (True, 2, 0)])
def test_cap_is_of_the_embb_slice_or_of_the_whole_cell(sliced, sst, found):
    out = windows(ImplicitWatch(2.0, 3), [(kpm(70, 9000.0, sst), cells(quota=50.0))] * 20, sliced)
    assert len(out) == found
    assert windows(ImplicitWatch(2.0, 3), [(kpm(58, 9000.0, sst), cells(quota=50.0))] * 20, sliced) == []     # tolerância


def test_missing_slice_measure_is_not_checked():
    k = kpm(70)
    del k[NODE]["ues"][0]["measurements"]["RRU.PrbUsedDl"]
    assert cell_metrics(k[NODE], True)["sst1_prb_share_pct"] is None


def test_an_error_is_counted_and_never_raised():
    w = ImplicitWatch()
    assert w.observe(200, {NODE: None}, cells(), False) == []
    assert w.summary()["errors"] == 1 and "last_error" in w.summary()


def rode(monkeypatch, on):
    """Dez pedidos de corte e volta com o KPM em contradição com o teto; devolve as decisões e o que ficou visível."""
    monkeypatch.setenv("RDL_IMPLICIT_WATCH", str(on).lower())
    run = RicWindows("S1", "B3F", rce.load_catalog(), "teste-implicito", closed_loop=CLOSED_LOOP, proposals="xapps",
                     initial_power_dbm={"gnb_0": 10.0})
    out, found = [], []
    try:
        for i in range(1, 31):
            msgs = [{"xapp_id": x, "node_id": NODE, "parameter": "PRB_QUOTA", "value": v, "priority": p}
                    for x, v, p in (("qslice", 40.0, 70), ("embb_throughput", 60.0, 60))] if i % 6 == 1 else []
            d = run.decide(200 * i, kpm(95, 9000.0), msgs)
            out.append((d["controls"], d["decision"].get("selected"), d["decision"].get("rejections")))
            found += run.watch_implicit(200 * i, kpm(95, 9000.0), cells(quota=40.0), False)
        kinds = [n for n in run.app.knowledge_graph.to_dict()["nodes"] if "IMPLICIT" in json.dumps(n)]
        return out, found, run.app._governance_view()["implicit_conflicts"], kinds
    finally:
        run.close()


def test_decisions_governance_and_graph_do_not_change(monkeypatch):
    on, off = rode(monkeypatch, True), rode(monkeypatch, False)
    assert on[0] == off[0] and any(c for c, _, _ in on[0])
    assert len(on[1]) == 1 and off[1] == []
    assert on[2] == [] and on[3] == []


def test_probe_records_after_the_end_of_decision(probe, monkeypatch):  # noqa: F811
    from src.closed_loop import implicit_watch
    monkeypatch.setattr(implicit_watch.ImplicitConflictDetector, "_violation", lambda *a: "teste")
    monkeypatch.setenv("RDL_IMPLICIT_GRACE_S", "0")
    monkeypatch.setenv("RDL_IMPLICIT_PERSISTENCE", "1")
    meid = meid_of(0)
    probe.ACTIVE_NODES.add(meid)
    probe.OWN_SUBID[meid], probe.PLMN[meid] = 241, bytes.fromhex("00f110")
    feed(probe, meid, captured())
    probe.RUN["reset"] = True
    probe.window_tick(None, None)
    ev = [e for e in probe.test_events() if e["event"] in ("decision_end", "implicit_conflict", "window_run_end")]
    kinds = [e["event"] for e in ev]
    assert kinds[:2] == ["decision_end", "implicit_conflict"] and kinds.count("implicit_conflict") == 2      # um por parâmetro
    assert ev[-1]["event"] == "window_run_end" and ev[-1]["implicit"]["findings"] == 2 and ev[-1]["implicit"]["errors"] == 0
