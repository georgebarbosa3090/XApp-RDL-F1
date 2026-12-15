"""Diagnóstico de atraso do tempo real no slice_effect (docs/01 §B.6.2): Control aplicado depois do fim da simulação."""

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("slice_effect_rt", ROOT / "scripts/certification/slice_effect.py")
se = importlib.util.module_from_spec(_spec)
sys.modules["slice_effect_rt"] = se
_spec.loader.exec_module(se)


def _series(lag_per_sim_s: float):
    """Série de 0,5 a 39,5 s simulados; a parede anda (1 + lag) s por s simulado, a partir de 1000."""
    rows = [(t / 2, 1000.0 + (t / 2 - 0.5) * (1 + lag_per_sim_s), 0.0) for t in range(1, 80)]
    return {1: rows, 2: rows}


def _dissection(*walls):
    return {"messages": [{"role": "control_request", "direction": "RIC->E2_NODE", "time_epoch": w} for w in walls]}


def test_controls_after_simulation_end_are_counted():
    series = _series(7.0)   # 39 s simulados em 312 s de parede: atraso de 273 s no fim
    d = se.realtime_diagnostics(series, _dissection(1050.0, 1300.0))
    assert d["simulation_end_s"] == 39.5
    assert round(d["realtime_lag_end_s"]) == 273
    assert d["controls_in_pcap"] == 2
    # aplicação = parede − (parede_0 − t_0): 50,5 s e 300,5 s, ambos depois do fim (39,5 s)
    assert d["controls_applied_within_simulation"] == 0


def test_sim_time_patch_applies_at_reception(tmp_path):
    series = _series(7.0)
    # parede 1050 corresponde a t = 0,5 + 50/8 = 6,75 s simulados; com o 0004 aplica em 6,751 s
    assert abs(se.apply_time_sim(series, 1050.0) - 6.751) < 1e-9
    d = se.realtime_diagnostics(series, _dissection(1050.0, 1300.0), sim_time_apply=True)
    assert d["controls_applied_within_simulation"] == 2
    run = tmp_path / "run"
    run.mkdir()
    (run / "execution_manifest.json").write_text(
        '{"nori_patches": [{"file": "0001-rc-control-ack.patch"}, {"file": "0004-rdl-control-no-tempo-simulado.patch"}]}',
        encoding="utf-8")
    assert se.applies_in_sim_time(run)
    (run / "execution_manifest.json").write_text('{"nori_patches": [{"file": "0001-rc-control-ack.patch"}]}',
                                                 encoding="utf-8")
    assert not se.applies_in_sim_time(run)


def test_control_inside_simulation_is_counted():
    d = se.realtime_diagnostics(_series(0.0), _dissection(1010.0))
    assert d["realtime_lag_end_s"] == 0
    assert d["controls_applied_within_simulation"] == 1
