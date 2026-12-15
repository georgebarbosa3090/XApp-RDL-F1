"""Relógio da RAN do refinamento na kpm-probe (src/closed_loop/ran_clock.py).

Na campanha de 2/12 a trava de 1000 ms do refinamento contava o relógio de parede do pod: 23 dos 213 intervalos
entre Controls consecutivos ficaram com até 1 s de tempo simulado. Com o relógio da RAN, a trava conta períodos
de reporte do KPM, que o NORI envia a cada período de tempo simulado.
"""

import importlib.util
import sys
import time
from pathlib import Path

import pytest

from src.closed_loop.ran_clock import RanClock
from src.conflict_types import XAppAction
from src.core.refinement import Refinement

ROOT = Path(__file__).resolve().parents[2]


def test_cada_indication_de_no_avanca_um_periodo():
    clock = RanClock(1000)
    assert clock() == 0.0
    assert clock.tick("gnb_1") == 1.0
    assert clock.tick("gnb_1") == 2.0
    assert clock.periods("gnb_1") == 2


def test_varios_nos_seguem_o_mais_adiantado():
    clock = RanClock(500)
    for _ in range(4):
        clock.tick("a")
    clock.tick("b")
    assert clock() == pytest.approx(2.0)


def test_fim_da_execucao_nao_volta_o_relogio():
    clock = RanClock(1000)
    for _ in range(40):
        clock.tick("gnb_1")
    clock.reset("gnb_1")
    assert clock() == 40.0
    assert clock.tick("gnb_1") == 41.0      # nova execução continua de onde a anterior parou
    clock.reset("desconhecido")              # nó que nunca enviou KPM: nada muda
    assert clock() == 41.0


def test_periodo_invalido():
    with pytest.raises(ValueError):
        RanClock(0)


def _quota(value):
    return XAppAction(xapp_id="ts", node_id="gnb_1", parameter="PRB_QUOTA", value=value, priority=1)


def test_trava_conta_tempo_da_ran_e_nao_o_relogio():
    from tests.sdl_real import novo_sdl
    clock = RanClock(1000)
    guard = Refinement(novo_sdl(), clock=clock)
    clock.tick("gnb_1")
    assert guard.validate_single_action(_quota(60))[0]
    # o relógio de parede passa, mas a RAN não avançou um período: o mesmo alvo continua travado
    time.sleep(0.05)
    ok, _, reason = guard.validate_single_action(_quota(50))
    assert not ok and "Control frequency exceeded" in reason
    assert guard.remaining_lockout_ms(_quota(50)) == pytest.approx(1000.0)
    clock.tick("gnb_1")                      # um período da RAN depois
    assert guard.validate_single_action(_quota(50))[0]


def test_rdl_pod_usa_o_relogio_recebido(monkeypatch):
    sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location("rdl_pod_clock", ROOT / "deploy/helm/xapp-kpm-probe/files/rdl_pod.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "LEVEL", "N1")
    clock = RanClock(1000)
    try:
        decider = mod.build(clock=clock)
        assert decider.app.refinement.clock is clock
        assert mod.info()["refinement_clock"] == "RanClock"
    finally:
        mod._decider = None


def test_kpm_probe_liga_o_relogio_da_ran():
    probe = (ROOT / "deploy/helm/xapp-kpm-probe/files/kpm_probe.py").read_text(encoding="utf-8")
    assert "RAN_CLOCK = RanClock(REPORTING_PERIOD_MS)" in probe
    assert "ran_time_s=RAN_CLOCK.tick(meid)" in probe          # Indication de formato 1 avança o relógio
    assert "rdl_pod.build(clock=RAN_CLOCK)" in probe            # refinamento (e N2) usam o tempo da RAN
    assert "RAN_CLOCK.reset(meid)" in probe                     # fim da execução não volta o relógio
