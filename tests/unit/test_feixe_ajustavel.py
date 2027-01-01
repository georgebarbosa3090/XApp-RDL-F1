# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Feixe ajustável (docs/07, achado 124; docs/08 §4.4): largura por célula (BEAM_COLUMNS) e feixe da grade por UE
(BEAM_INDEX), do cenário e do KPM à guarda, à percepção e ao RIC Control."""

import importlib.util
import json
import re
from pathlib import Path

import pytest

from src.closed_loop.multicell_loop import ACTUABLE, expand_actions
from src.closed_loop.ric_xapps import RanState, samples_from_nori
from src.conflict_types import ConflictType, XAppAction
from src.core.perception import Perception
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
    changed = {k for k in b["radio"] if a["radio"].get(k) != b["radio"][k]}
    assert changed == {"antenaGnb", "colunasAtivas", "atualizacaoCanalMs"}
    assert "beamformer" in b["_xapps"]["ordem"][:b["_xapps"]["degraus"][0]]


@pytest.mark.parametrize("value,ok", [(1, True), (8, True), (0, False), (33, False), (2.5, False)])
def test_guard_and_parameter_table_agree(value, ok):
    assert validate_ran_parameter("BEAM_COLUMNS", value)[0] is ok
    guard = Refinement(None)
    assert guard.check_bounds(XAppAction("beamformer", "gnb_0", "BEAM_COLUMNS", value, 70))[0] is ok


def test_control_ids_match_the_patch():
    """O codec e o NORI têm de concordar no requestor, no estilo e na ação."""
    for parameter, name, patch in (("BEAM_COLUMNS", "BeamColumns", "0012-rdl-feixe-ajustavel"),
                                   ("BEAM_INDEX", "BeamIndex", "0013-rdl-grade-de-feixes")):
        spec = codec.RDL_CONTROLS[parameter]
        text = (PATCHES / f"{patch}.patch").read_text(encoding="utf-8")
        assert int(re.search(rf"\+ .*RDL_{parameter} = (\d+)", text)[1]) == spec["requestor"]
        assert int(re.search(rf"\+ .*kRdlAction{name} = (\d+)", text)[1]) == spec["action"]
        others = [v for k, v in codec.RDL_CONTROLS.items() if k != parameter]
        assert spec["requestor"] not in [v["requestor"] for v in others] + [codec.DECISION_END_REQUESTOR]
        assert spec["action"] not in [v["action"] for v in others] + [codec.RC_ACTION_DECISION_END]
        assert parameter in ACTUABLE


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


# --- grade de feixes: um feixe por UE ---------------------------------------------------------------------------------

def beam(value, ue, xapp="beamformer", node="gnb_0"):
    return XAppAction(xapp, node, "BEAM_INDEX", value, 70, ue_id=ue)


def test_only_the_grid_changes_from_s6f_to_s6g():
    a, b = scenario("S6F"), scenario("S6G")
    assert {k for k in a if a[k] != b[k]} == {"nome", "descricao", "_origem", "radio"}
    assert set(a["radio"]) ^ set(b["radio"]) == {"colunasAtivas", "gradeFeixes"}
    v, h = b["radio"]["gradeFeixes"]
    assert 2 <= v * h <= 256 and b["radio"]["antenaUe"] == [1, 1]
    assert "beam_columns" not in RanState(b).cells["gnb_0"]


def test_channel_follows_the_ue_wherever_a_beam_points_to_a_moving_ue():
    """docs/07, achado 128: antena com direção e UE que anda exigem o canal refeito, sem passar de 1 m por vez."""
    for path in sorted((ROOT / "simulations/nori/cenarios").glob("*.json")):
        c = json.loads(path.read_text(encoding="utf-8"))
        moving = [u["mobilidade"]["velocidade"] for u in c.get("ues", []) if "mobilidade" in u]
        rows, columns = c.get("radio", {}).get("antenaGnb", [1, 1])
        if moving and rows * columns > 1:
            assert 0 < max(moving) * c["radio"]["atualizacaoCanalMs"] / 1000 <= 1, path.name


def test_the_beam_measure_comes_from_the_simulated_channel():
    """docs/07, achado 129: só com a direção do UE, a medida aponta o feixe errado para UE sem visada."""
    text = (PATCHES / "0015-rdl-medida-de-feixe-pelo-canal.patch").read_text(encoding="utf-8")
    gains = text[text.index(" NoriRdlBeamforming::GetGains("):text.index("--- a/model/nori-rdl-beamforming.h")]
    removed = "\n".join(line for line in gains.splitlines() if line.startswith("-"))
    added = "\n".join(line for line in gains.splitlines() if line.startswith("+"))
    assert "CreateObject<DirectPathBeamforming>()" in removed and "DirectPathBeamforming" not in added
    assert "->GetChannel(" in added and "IsReverse(" in added


def test_beams_of_the_ue_come_from_the_kpm():
    kpm = {MEID: {"node": {}, "ues": [
        {"ue_id": 3, "measurements": {"RF.serving.BeamIndex": 5, "RF.L1RSRP.beam.5": -80.5, "RF.L1RSRP.beam.6": -75.0}},
        {"ue_id": 4, "measurements": {"RF.serving.RSSINR": 12.0}}]}}
    a, b = samples_from_nori(kpm, 1.0, {})["gnb_0"].ues
    assert (a.beam_index, a.beam_rsrp_dbm) == (5, {5: -80.5, 6: -75.0})
    assert (b.beam_index, b.beam_rsrp_dbm) == (None, {})


@pytest.mark.parametrize("value,ok", [(0, True), (31, True), (255, True), (-1, False), (256, False), (2.5, False)])
def test_guard_accepts_the_beam_range(value, ok):
    assert validate_ran_parameter("BEAM_INDEX", value)[0] is ok
    assert Refinement(None).check_bounds(beam(value, 3))[0] is ok


def test_the_interval_between_controls_is_per_ue():
    now = [10.0]
    guard = Refinement(None, clock=lambda: now[0])
    guard.commit_control_timestamps([beam(4, 3)])
    now[0] += 0.2
    assert not guard.validate_single_action(beam(5, 3))[0]
    assert guard.validate_single_action(beam(5, 7))[0]


def test_beams_of_different_ues_do_not_conflict():
    p = Perception()
    assert p.detect_action_group([beam(4, 3, "a"), beam(9, 7, "b")]) == []
    (c,) = p.detect_action_group([beam(4, 3, "a"), beam(9, 3, "b")])
    assert c.conflict_type == ConflictType.DIRECT
    # handover de outro UE não disputa com o feixe; o do mesmo UE, sim
    ho = lambda ue: XAppAction("load_balancer", "gnb_0", "HANDOVER", 1, 70, ue_id=ue)  # noqa: E731
    assert p.detect_action_group([beam(4, 3), ho(7)]) == []
    assert [c.conflict_type for c in p.detect_action_group([beam(4, 3), ho(3)])] == [ConflictType.INDIRECT]


def test_a_confirmed_beam_does_not_hold_the_power():
    """Na mesma janela, feixe e potência disputam a SINR. Feixe já confirmado não impede a potência depois."""
    p = Perception()
    power = XAppAction("cco", "gnb_0", "TX_POWER", 7.0, 70)
    assert [c.conflict_type for c in p.detect_action_group([beam(4, 3), power])] == [ConflictType.INDIRECT]
    p.commit_actions([beam(4, 3)])
    assert p.detect_action_group([power]) == []


def test_the_beam_control_goes_to_one_ue():
    a = {"gnb": 0, "parameter": "BEAM_INDEX", "value": 6, "xapp_id": "beamformer", "action_id": "x"}
    out = expand_actions([{**a, "ue_id": 3}], {0: MEID}, {})
    assert [(c["ue_id"], c["value"], c["meid"]) for c in out["controls"]] == [(3, 6.0, MEID)]
    assert expand_actions([{**a, "ue_id": -1}], {0: MEID}, {})["controls"] == []

    class Fake:
        def rc_control_header(self, style, action, plmn, ue_id=None):
            return bytes([style, ue_id])

        def rc_int_param_message(self, param_id, value):
            return bytes([param_id, value])

    built = codec.build_rdl_control(Fake(), "BEAM_INDEX", 6.0, b"\x00\xf1\x10", 1, ue_id=3)
    assert (built["requestor"], built["action"], built["header"], built["message"]) == \
        (1011, 65005, bytes([2, 3]), bytes([1, 6]))
    with pytest.raises(codec.CodecError):
        codec.build_rdl_control(Fake(), "BEAM_INDEX", 6, b"\x00\xf1\x10", 1)
    with pytest.raises(codec.ValueNotEncodable):
        codec.build_rdl_control(Fake(), "BEAM_INDEX", 256, b"\x00\xf1\x10", 1, ue_id=3)


@pytest.mark.parametrize("name", ["S6Fx06", "S6Gx06"])
def test_helm_values_start_the_six_xapps_of_the_beam_scenarios(name):
    spec = importlib.util.spec_from_file_location("valores_ric", ROOT / "scripts/closed_loop/valores_ric.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert "beamformer" in {x["name"] for x in mod.values(name, "xapps")["xapps"]} and mod.values(name, "assinaturas") == 7
    assert mod.values(name, "sonda")["rc"]["scenario"] == name[:3]
