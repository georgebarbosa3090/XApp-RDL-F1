"""Faixa de potência das células de satélite (S9 e S15), pelo ``tx_power_limits_dbm`` da topologia do catálogo.

Na execução ``img_S15_B3_seed19100`` (RIC real, 2026-12-25), a RDL aceitou 5 dBm da xApp rogue num satélite de 77 dBm, e a
rede parou. O teste refaz as janelas gravadas dessa execução."""

import json
import re
from pathlib import Path

import pytest

from src.closed_loop.ric_windows import RicWindows
from src.core.inter_cell import InterCellRules
from tests.dados_locais import RUNS
from tests.unit.test_ric_windows import CATALOG, CLOSED_LOOP, clean_sdl, kpm_of, meid_of, native_windows  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]
RUN = "img_S15_B3_seed19100"


def nominal_power(scenario):
    return float(re.search(r"--txPowerDbm=(\S+)", " ".join(CATALOG["scenarios"][scenario]["args"]))[1])


@pytest.mark.parametrize("scenario", ["S9", "S15"])
def test_satellite_range_follows_the_nominal_power_and_the_standard(scenario):
    low, high = InterCellRules.from_config(CATALOG["scenarios"][scenario]["topology"]).tx_power_limits_dbm
    assert high == nominal_power(scenario) == json.loads(
        (ROOT / f"simulations/nori/cenarios/{scenario}.json").read_text(encoding="utf-8"))["radio"]["potenciaDbm"]
    assert low == round(high - 20.2)               # 3GPP TS 38.108, tabela 6.3.3.2-1: 20 MHz, 15 kHz


def test_only_the_satellite_scenarios_change_the_range():
    assert {s for s, spec in CATALOG["scenarios"].items() if "tx_power_limits_dbm" in (spec.get("topology") or {})} == {"S9", "S15"}
    with pytest.raises(ValueError):
        InterCellRules.from_config({"tx_power_limits_dbm": [77, 57]})


def test_recorded_s15_no_longer_accepts_the_power_that_stopped_the_network():
    windows = [w for w in native_windows(RUNS / RUN / "raw/closed_loop_log.jsonl") if w["proposals"]]
    accepted_before = {(p["xapp_id"], p["value"]) for w in windows for p in w["proposals"]
                       if p["parameter"] == "TX_POWER" and p["id"] in (w["decision"].get("selected") or [])}
    assert accepted_before == {("rogue_xapp", 5.0)}
    run = RicWindows("S15", "B3", CATALOG, "teste-potencia-satelite", closed_loop=CLOSED_LOOP, proposals="xapps",
                     initial_power_dbm={"gnb_0": nominal_power("S15"), "gnb_1": nominal_power("S15")})
    power, others = [], set()
    try:
        for w in windows:
            sent = [{"xapp_id": p["xapp_id"], "node_id": meid_of(p["gnb"]), "parameter": p["parameter"], "value": p["value"],
                     "priority": p["priority"], "ue": -1} for p in w["proposals"]]
            out = run.decide(round(w["t"] * 1000), kpm_of(w), sent, {})
            reasons = {r["action_id"]: r["reason"] for r in out["decision"].get("rejections") or []}
            for p in out["proposals"]:
                if p["parameter"] == "TX_POWER":
                    power.append((p["value"], reasons.get(p["id"], "aceita")))
                elif p["id"] in out["decision"]["selected"]:
                    others.add((p["xapp_id"], p["parameter"]))
    finally:
        run.close()
    assert {v for v, _ in power} == {45.0, 5.0, 2.0} and {r for _, r in power} == {"SAFETY"}
    assert others == {("traffic_steering", "HANDOVER"), ("energysaver_greenran", "CELL_STATE")}
