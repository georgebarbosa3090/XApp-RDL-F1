# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Feixe ajustável (docs/07, achado 124): do cenário à proposta da Beamformer, à guarda e ao RIC Control."""

import json
import re
from pathlib import Path

import pytest

from src.closed_loop.multicell_loop import ACTUABLE
from src.closed_loop.ric_xapps import RanState, samples_from_nori
from src.conflict_types import XAppAction
from src.core.refinement import Refinement
from src.e2.rc.control_parameter import validate_ran_parameter
from src.e2.v3 import codec

ROOT = Path(__file__).resolve().parents[2]
MEID = "gnb_001_001_00000001"
PATCHES = ROOT / "deploy/helm/nori-ns3/files/patches-v3"


def scenario(name):
    return json.loads((ROOT / f"simulations/nori/cenarios/{name}.json").read_text(encoding="utf-8"))


def test_beam_state_comes_from_the_scenario_and_changes_with_the_ack():
    state = RanState(scenario("S6F"))
    assert (state.cells["gnb_0"]["beam_columns"], state.cells["gnb_0"]["beam_columns_max"]) == (2.0, 8.0)
    assert state.acknowledged(0, "BEAM_COLUMNS", 4) and not state.acknowledged(0, "BEAM_COLUMNS", 4)
    s = samples_from_nori({MEID: {"node": {}}}, 1.0, state.cells)["gnb_0"]
    assert (s.beam_columns, s.beam_columns_max) == (4.0, 8.0)
    sem_feixe = RanState(scenario("S6E"))
    assert "beam_columns" not in sem_feixe.cells["gnb_0"] and not sem_feixe.acknowledged(0, "BEAM_COLUMNS", 4)
    assert samples_from_nori({MEID: {"node": {}}}, 1.0, sem_feixe.cells)["gnb_0"].beam_columns is None


def test_only_the_beam_changes_from_s6e_to_s6f():
    a, b = scenario("S6E"), scenario("S6F")
    assert {k for k in a if a[k] != b[k]} == {"nome", "descricao", "_origem", "_xapps", "radio"}
    assert {k for k in b["radio"] if a["radio"].get(k) != b["radio"][k]} == {"antenaGnb", "colunasAtivas"}
    assert "beamformer" in b["_xapps"]["ordem"][:b["_xapps"]["degraus"][0]]


@pytest.mark.parametrize("value,ok", [(1, True), (8, True), (0, False), (33, False), (2.5, False)])
def test_guard_and_parameter_table_agree(value, ok):
    assert validate_ran_parameter("BEAM_COLUMNS", value)[0] is ok
    guard = Refinement(None)
    assert guard.check_bounds(XAppAction("beamformer", "gnb_0", "BEAM_COLUMNS", value, 70))[0] is ok


def test_control_ids_match_the_patch():
    """O codec e o NORI têm de concordar no requestor, no estilo e na ação."""
    spec = codec.RDL_CONTROLS["BEAM_COLUMNS"]
    text = (PATCHES / "0012-rdl-feixe-ajustavel.patch").read_text(encoding="utf-8")
    assert int(re.search(r"RDL_BEAM_COLUMNS = (\d+)", text)[1]) == spec["requestor"]
    assert int(re.search(r"kRdlActionBeamColumns = (\d+)", text)[1]) == spec["action"]
    others = [v for k, v in codec.RDL_CONTROLS.items() if k != "BEAM_COLUMNS"]
    assert spec["requestor"] not in [v["requestor"] for v in others] + [codec.DECISION_END_REQUESTOR]
    assert spec["action"] not in [v["action"] for v in others] + [codec.RC_ACTION_DECISION_END]
    assert "BEAM_COLUMNS" in ACTUABLE


def test_value_reaches_the_message():
    class Fake:
        def rc_control_header(self, style, action, plmn, ue_id=None):
            return bytes([style])

        def rc_int_param_message(self, param_id, value):
            return bytes([param_id, value])

    built = codec.build_rdl_control(Fake(), "BEAM_COLUMNS", 4.0, b"\x00\xf1\x10", 1)
    assert (built["requestor"], built["style"], built["action"], built["message"]) == (1010, 2, 65004, bytes([1, 4]))
    with pytest.raises(codec.ValueNotEncodable):
        codec.build_rdl_control(Fake(), "BEAM_COLUMNS", 0, b"\x00\xf1\x10", 1)
