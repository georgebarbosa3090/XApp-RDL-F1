"""Correções da RDL-N1 em avaliação (pré-registro 18): termo de vazão medido por fatia (B3T) e retorno antes de 1 s (B3R)."""

import json
from pathlib import Path

import pytest

from scripts.certification import run_conflict_experiment as rce
from src.closed_loop.ric_windows import RicWindows
from src.closed_loop.ric_xapps import NativeKpm
from src.core.slice_throughput import SliceThroughput

ROOT = Path(__file__).resolve().parents[2]
CATALOG = rce.load_catalog()
CLOSED_LOOP = json.loads((ROOT / "simulations/ns3/conflicts/closed_loop.json").read_text(encoding="utf-8"))
NODE = "gnb_268_341_00000001"

# Vazões medidas no RIC real com cada teto (pré-registro 17, S8; docs/06 §5.10): (teto, eMBB, URLLC) em Mb/s
S8_79, S8_40 = (79.0, 146.8, 79.8), (40.0, 146.8, 143.0)


def kpm(t, cap, embb, urllc, sliced=True):
    return {"t": t, "prb_by_slice": sliced, "cells": [{"gnb": 0, "prb_quota": cap}],
            "ues": [{"ue": 1, "gnb": 0, "connected": True, "sst": 1, "thp_mbps": embb},
                    {"ue": 2, "gnb": 0, "connected": True, "sst": 2, "thp_mbps": urllc}]}


def test_prediction_only_inside_the_measured_range():
    m = SliceThroughput()
    assert m.predict("gnb_0", 40) is None
    m.observe(kpm(1.0, *S8_79))
    assert m.predict("gnb_0", 79) == pytest.approx(226.6)
    assert m.predict("gnb_0", 40) is None and m.predict("gnb_0", 90) is None    # um teto só não diz nada dos outros
    m.observe(kpm(2.0, *S8_40))
    assert m.predict("gnb_0", 40) == pytest.approx(289.8)
    assert m.predict("gnb_0", 59.5) == pytest.approx((226.6 + 289.8) / 2)
    m.observe(kpm(31.5, 60.0, 100.0, 100.0))                                    # a de 1,0 s venceu; a de 2,0 s, não
    assert [c for c, _, _ in m.measured("gnb_0")] == [40.0, 60.0]
    m.observe(kpm(0.2, 50.0, 10.0, 10.0))                                       # o relógio voltou: outra simulação
    assert [c for c, _, _ in m.measured("gnb_0")] == [50.0]


@pytest.mark.parametrize("change", [{"prb_by_slice": False}, {"cells": [{"gnb": 0, "prb_quota": 100.0}]},
                                    {"cells": [{"gnb": 0}]}, {"ues": kpm(1.0, *S8_79)["ues"][:1]}])
def test_nothing_is_measured_without_slices_cap_or_both_slices(change):
    m = SliceThroughput()
    m.observe({**kpm(1.0, *S8_79), **change})
    assert m.measured("gnb_0") == []


def test_scenario_file_says_whether_the_cap_is_per_slice():
    for name, sliced in (("S8", True), ("S1", False)):
        scenario = json.loads((ROOT / f"simulations/nori/cenarios/{name}.json").read_text(encoding="utf-8"))
        assert NativeKpm(scenario).convert({}, 0.2)["prb_by_slice"] is sliced


def cap_dispute(arm, sliced=True, before=S8_40):
    """O teto de 79 % em vigor e o pedido de 40 %; ``before``: o teto e as vazões medidos antes do de 79 %."""
    run = RicWindows("S8", arm, CATALOG, f"teste-pr18-{arm}-{sliced}", closed_loop=CLOSED_LOOP, proposals="xapps")
    nodes = {NODE: {"node": {}, "ues": []}}

    def ask(t, xapp, value, prio, measured):
        """``measured``: (teto em vigor na janela, eMBB, URLLC)."""
        msg = [{"xapp_id": xapp, "node_id": NODE, "parameter": "PRB_QUOTA", "value": value, "priority": prio}]
        return run.decide(int(t * 1000), nodes, msg, native=kpm(t, *measured, sliced), offered={})["decision"]
    try:
        ask(2.0, "embb_throughput", 79.0, 60, before)
        return ask(6.0, "isac_radar", 40.0, 70, S8_79)
    finally:
        run.close()


def test_measured_term_reverses_the_choice_only_in_its_arms_and_only_with_slices():
    assert cap_dispute("B3")["selected"] == []
    for arm in ("B3T", "B3TR"):
        d = cap_dispute(arm)
        assert len(d["selected"]) == 1 and d["resolutions"][0]["throughput_term"] == "measured"
    d = cap_dispute("B3T", sliced=False)
    assert d["selected"] == [] and d["resolutions"][0]["throughput_term"] == "original"
    # com um só teto medido, o de 40 % não tem previsão: vale o termo original, como no B3
    assert cap_dispute("B3T", before=(79.0, 146.8, 79.8))["selected"] == []
    assert "throughput_term" not in cap_dispute("B3R")["resolutions"][0]


def power(arm, steps, initial=4.0):
    """``steps``: (ms, xApp, potência). Devolve, por passo, se o controle foi aceito, e o registro do último."""
    run = RicWindows("S1", arm, CATALOG, f"teste-pr18-pot-{arm}", closed_loop=CLOSED_LOOP, proposals="xapps",
                     initial_power_dbm={"gnb_0": initial} if initial is not None else None)
    nodes, sent, last = {NODE: {"node": {}, "ues": []}}, [], {}
    try:
        for t, xapp, value in steps:
            out = run.decide(t, nodes, [{"xapp_id": xapp, "node_id": NODE, "parameter": "TX_POWER", "value": value,
                                         "priority": 65}])
            sent.append(bool(out["controls"]))
            last = out["decision"]
        return sent, last
    finally:
        run.close()


ES, CCO = "energysaver", "cco"


def test_the_xapp_may_undo_its_own_cut_and_the_next_cut_waits():
    steps = [(1000, ES, 1.0), (1200, ES, 4.0), (1400, ES, 1.0), (2200, ES, 1.0)]
    assert power("B3", steps[:2])[0] == [True, False]
    assert power("B3T", steps[:2])[0] == [True, False]
    sent, last = power("B3R", steps[:2])
    assert sent == [True, True] and last["service_returns"][0]["after_ms"] == pytest.approx(200)
    assert power("B3R", steps)[0] == [True, True, False, True]       # o novo corte espera 1 s, contado do retorno


@pytest.mark.parametrize("second,initial", [((1200, ES, 4.5), 4.0), ((1200, CCO, 4.0), 4.0), ((1200, ES, 0.0), 4.0),
                                            ((1200, ES, 4.0), None)])
def test_the_lock_holds_above_the_old_value_for_others_and_without_reference(second, initial):
    assert power("B3R", [(1000, ES, 1.0), second], initial)[0] == [True, False]
