# Autor: George Barbosa
"""Contrato entre o orquestrador da malha fechada e o rApp RO, com registros reais do repositório.

Até 2026-12-15 o orquestrador passava ``thp_mbps``/``delay_ms``, o rApp lia ``embb_thp_mbps``/``embb_delay_ms`` e o
relatório da RDL não era entregue: a regra de SLA e as de arbitragem perdida e conflito implícito nunca atuavam.
"""
import json
from pathlib import Path

import pytest

from scripts.closed_loop import orchestrator as orc
from tests.dados_locais import raiz

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "experiments" / "runs"
CONGESTIONADO = "aq_adqp_S2_N12_completo_seed16801"


def _saudavel():
    return sorted((raiz() / "experiments/runs").glob("cl_s9s15_S10_B3_completo_seed*"))[0]


def _passos(run, **kw):
    with open(RUNS / run / "raw" / "closed_loop_log.jsonl", encoding="utf-8") as fh:
        linhas = [json.loads(x) for x in fh]
    rapp = orc.RAppStep([], kw.pop("baseline", object()), kw.pop("intent", {}), 2, {}, **kw)
    rapp.on_hello(linhas[0]["hello"])
    return [e for e in (rapp.step(w["kpm"]) for w in linhas if w.get("type") == "window") if e]


def test_primeiro_passo_nao_julga_o_sla_antes_do_trafego():
    e = _passos(CONGESTIONADO)[0]
    assert e["kpi"]["embb_thp_mbps"] is None and e["sla_at_risk"] is False


def test_rede_congestionada_poe_o_sla_em_risco():
    e = _passos(CONGESTIONADO)[1]
    assert e["kpi"]["embb_thp_mbps"] < 0.9 * e["kpi"]["embb_offered_mbps"]
    assert e["intent"]["embb_target_mbps"] == pytest.approx(0.9 * e["kpi"]["embb_offered_mbps"])
    assert e["sla_at_risk"] and e["policies"]["20001"]["sla_weight"] == 0.75
    assert e["policies"]["21001"]["es_min_active_cells"] == 2


def test_rede_que_entrega_a_oferta_nao_fica_em_risco():
    passos = _passos(_saudavel())
    assert len(passos) > 1 and not any(e["sla_at_risk"] for e in passos)
    assert passos[1]["kpi"]["embb_thp_mbps"] > 0


def test_intencao_do_cenario_tem_precedencia():
    e = _passos(CONGESTIONADO, intent={"embb_target_mbps": 1.0})[1]
    assert e["intent"]["embb_target_mbps"] == 1.0 and e["policies"]["21000"]["embb_min_thp_mbps"] == 1.0


def test_relatorio_da_rdl_chega_ao_plano(monkeypatch):
    baseline = orc.WindowBaseline("B3")
    try:
        app = baseline.stream.app
        relatorio = app._governance_view()
        monkeypatch.setattr(app, "_governance_view", lambda: relatorio)
        recebidos = []
        rapp = orc.RAppStep([], baseline, {}, 2, {}, governance=False)
        plan = rapp.rapp.plan
        monkeypatch.setattr(rapp.rapp, "plan", lambda *a, **k: recebidos.append(k) or plan(*a, **k))
        with open(RUNS / CONGESTIONADO / "raw" / "closed_loop_log.jsonl", encoding="utf-8") as fh:
            rapp.step(json.loads(fh.readlines()[1])["kpm"])
        assert recebidos[0]["report"] is relatorio
        assert "by_xapp" in relatorio["rejections"] and "implicit_conflicts" in relatorio
    finally:
        baseline.close()
