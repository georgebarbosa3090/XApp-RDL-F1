"""Medidas e critério do pré-registro 17 (scripts/closed_loop/comparar_n1_bracos.py), conferidos antes das execuções."""
import pytest

from scripts.closed_loop.comparar_n1_bracos import (BRACOS, CENARIOS, OUTROS, SEMENTES, aplicados, decide, decisoes,
                                                    potencia_media, reversoes, servico, tabela, veredito_reversoes,
                                                    veredito_satisfacao)


# --------------------------------------------------------------------------- critério
def _linhas(sat=None, rev=None, inseguros=None, fora=()):
    """``sat`` e ``rev``: (cenário, braço) -> valor por semente; ``inseguros``: braço -> por semente no S7."""
    sat, rev = sat or {}, rev or {}
    inseguros = inseguros or {"B0": (4,) * 5, "B1": (4,) * 5, "B2": (4,) * 5, "B3": (0,) * 5}
    return [{"execucao": f"n1sbrc_{c}_{b}_seed{s}", "cenario": c, "braco": b, "semente": s, "valida": (c, b, s) not in fora,
             "problemas": [], "satisfacao": sat.get((c, b), (0.5,) * 5)[i], "vazao_total_mbps": 10.0, "comandos": 3,
             "reversoes": {"total": rev.get((c, b), (2,) * 5)[i]}, "recusas_por_arbitragem_sem_conflito": 0,
             "comandos_inseguros_na_captura": inseguros[b][i] if c == "S7" else 0}
            for c in CENARIOS for b in BRACOS for i, s in enumerate(SEMENTES)]


@pytest.mark.parametrize("d,veredito", [
    ((.1, .1, .1, .1, -.01), "melhor"), ((.1, .1, .1, .1, -.03), "misto"), ((0, 0, 0, 0, .05), "igual"),
    ((-.1, 0, 0, -.1, .01), "pior"), ((-.1, -.1, -.1, -.1, .03), "misto"), ((.02,) * 5, "igual")])
def test_satisfaction_verdict(d, veredito):
    assert veredito_satisfacao(d) == veredito


@pytest.mark.parametrize("d,veredito", [
    ((-1,) * 5, "melhor"), ((-5, 0, 0, 0, 0), "melhor"), ((-4, 0, 0, 0, 0), "igual"), ((-9, -9, -9, -9, 1), "misto"),
    ((0,) * 5, "igual"), ((1, 1, 1, 2, 0), "pior")])
def test_reversal_verdict(d, veredito):
    assert veredito_reversoes(d) == veredito


def test_hypotheses_as_registered():
    out = decide(_linhas(sat={("S8", "B3"): (.35,) * 5, ("S8", "B2"): (.48,) * 5}, rev={("S6", "B3"): (0,) * 5}))
    assert out["H17.1 (S7, segurança)"]["resultado"] == "confirmada"
    assert out["H17.2 (S8, contrária à RDL-N1)"] == "confirmada" and out["H17.3 (S6, reversões)"] == "confirmada"
    assert out["cenarios_incompletos"] == [] and len(out["afirmacoes_permitidas"]) == 2
    assert "sem perda de serviço" in out["afirmacoes_permitidas"][0]
    x = out["comparacoes"]["S8"]["satisfacao"]["B2"]
    assert x["media"] == -.13 and x["ic95"] == [-.13, -.13]


def test_confidence_interval_uses_four_degrees_of_freedom():
    d = (.1, .2, .3, .4, .5)                                    # média 0,3; desvio 0,1581; erro 0,0707; meia largura 0,1963
    x = decide(_linhas(sat={("S1", "B3"): d, ("S1", "B0"): (0,) * 5}))["comparacoes"]["S1"]["satisfacao"]["B0"]
    assert x["ic95"] == [pytest.approx(.1037, abs=1e-3), pytest.approx(.4963, abs=1e-3)]


def test_safety_hypothesis_fails_on_either_side():
    ok = {"B0": (4,) * 5, "B1": (4,) * 5, "B2": (4,) * 5, "B3": (0,) * 5}
    passou = decide(_linhas(inseguros={**ok, "B3": (0, 0, 1, 0, 0)}))
    assert "passou pela RDL-N1" in passou["H17.1 (S7, segurança)"]["resultado"]
    assert not any("impede" in f for f in passou["afirmacoes_permitidas"])
    assert "B1" in decide(_linhas(inseguros={**ok, "B1": (4, 4, 0, 4, 4)}))["H17.1 (S7, segurança)"]["resultado"]


def test_partial_stability_names_the_arms_and_cost_is_stated():
    out = decide(_linhas(rev={("S6", "B0"): (9,) * 5}, sat={("S1", "B3"): (.3,) * 5}))
    assert out["H17.3 (S6, reversões)"] == "parcial: só contra B0"
    assert out["H17.2 (S8, contrária à RDL-N1)"] == "refutada"
    assert any("custo" in f and "S1" in f for f in out["afirmacoes_permitidas"])
    assert not any("sem perda" in f for f in out["afirmacoes_permitidas"])


def test_missing_or_invalid_runs_leave_no_answer():
    out = decide(_linhas(fora={("S7", "B2", 18303), ("S8", "B3", 18301), ("S6", "B1", 18305)}))
    assert out["H17.1 (S7, segurança)"]["resultado"] == "sem resposta"
    assert out["H17.2 (S8, contrária à RDL-N1)"] == out["H17.3 (S6, reversões)"] == "sem resposta"
    assert set(out["cenarios_incompletos"]) == {"S7", "S8", "S6"}
    assert out["comparacoes"]["S6"]["reversoes"]["B0"]["veredito"] == "igual"      # o par completo ainda conta
    so_s7 = [r for r in _linhas() if r["cenario"] == "S7"]
    criterio = decide(so_s7)                                                       # corte por prazo: os outros não existem
    assert criterio["H17.1 (S7, segurança)"]["resultado"] == "confirmada" and "| S7 | B3 |" in tabela(so_s7, criterio)


# --------------------------------------------------------------------------- medidas
def _cmd(t, valor, par="TX_POWER", cel=1, **k):
    return {"event": "control_request", "t_ms": t, "parameter": par, "value": valor, "cell_id": cel, **k}


def test_reversals_count_only_undone_changes_within_five_seconds():
    def n(*serie):
        return reversoes([_cmd(t, v) for t, v in serie])["total"]
    assert n((0, 4), (1000, 1), (2000, 4)) == 1
    assert n((0, 4), (1000, 1), (2000, 1), (3000, 4)) == 1        # repetir o valor não é mudança
    assert n((0, 4), (1000, 1), (5001, 4)) == 0 and n((0, 4), (1000, 1), (5000, 4)) == 1
    assert n((0, 4), (1000, 5), (2000, 6)) == 0
    assert n((0, 4), (1000, 1), (2000, 4), (3000, 1)) == 2
    assert reversoes([_cmd(0, 4), _cmd(500, 1, cel=2), _cmd(900, 4)])["total"] == 0      # alvos diferentes


def test_contradiction_inside_one_window_is_told_apart():
    out = reversoes([_cmd(1000, 80, "PRB_QUOTA"), _cmd(1000, 35, "PRB_QUOTA"), _cmd(1000, 40, "PRB_QUOTA")])
    assert out == {"total": 1, "por_parametro": {"PRB_QUOTA": 1}, "na_mesma_janela": 1}


def test_handover_reversal_is_the_ue_going_back():
    def ho(t, ue, de, para):
        return _cmd(t, para - 1.0, "HANDOVER", de, ue_id=ue, target_cell_id=para)
    assert reversoes([ho(0, 7, 1, 2), ho(3000, 7, 2, 1)])["por_parametro"] == {"HANDOVER": 1}
    assert reversoes([ho(0, 7, 1, 2), ho(3000, 8, 2, 1)])["total"] == 0              # outro UE
    assert reversoes([ho(0, 7, 1, 2), ho(3000, 7, 2, 3)])["total"] == 0              # seguiu adiante
    assert reversoes([ho(0, 7, 1, 2), ho(5001, 7, 2, 1)])["total"] == 0


def test_only_commands_the_ran_accepted_count():
    ev = [_cmd(0, 4, control_seq=1), _cmd(1000, 1, control_seq=2), _cmd(2000, 4, control_seq=3)]
    ev += [{"event": "control_outcome", "control_seq": s, "outcome": o} for s, o in ((1, "ACK"), (2, "FAILURE"), (3, "ACK"))]
    assert [c["control_seq"] for c in aplicados(ev)] == [1, 3]


def test_service_by_slice_and_interval():
    perfis = [{"sst": 1, "trafego": [{"bytes": 1250, "intervaloUs": 1000}]},         # 10 Mb/s
              {"sst": 2, "trafego": [{"bytes": 125, "intervaloUs": 1000}]}]          # 1 Mb/s
    linhas = [{"t_end_s": f"{t / 10:.3f}", "imsi": str(i), "rx_packets": "10" if v else "0", "throughput_mbps": str(v),
               "mean_delay_ms": str(d)} for t in range(1, 41)
              for i, v, d in ((1, 5.0 if t > 20 else 0.0, 8.0), (2, 2.0, 1.0 if t < 40 else 101.0))]
    out = servico(linhas, perfis, 2.0, 4.0)
    assert out["atendida"] == {"embb": .5, "urllc": 1.0} and out["satisfacao"] == pytest.approx(.8)   # 0,6 × 1 + 0,4 × 0,5
    assert out["vazao_total_mbps"] == 7.0 and out["atraso_ms"]["urllc"] == {"media": 6.0, "p95_das_medias": 1.0}
    assert servico(linhas, perfis, 2.0, 3.0)["atraso_ms"]["urllc"]["media"] == 1.0
    so_embb = [{**p, "sst": 1} for p in perfis]
    assert set(servico(linhas, so_embb, 2.0, 4.0)["atendida"]) == {"embb"}
    with pytest.raises(ValueError, match="UEs"):
        servico(linhas, perfis[:1], 2.0, 4.0)


def _janela(t, props, escolhidas, recusas=(), conflitos=(), fora=()):
    return {"event": "window_decision", "t_ms": t, "decision_ms": t / 1000, "not_actuated": list(fora),
            "proposals": [{"id": i, "parameter": p, "value": v} for i, p, v in props],
            "decision": {"selected": list(escolhidas), "resolutions": list(conflitos),
                         "rejections": [{"action_id": i, "reason": m} for i, m in recusas]}}


def test_every_proposal_has_a_destination_only_with_the_rdl():
    props = [("a", "TX_POWER", 45.0), ("b", "PRB_QUOTA", 150.0), ("c", "PRB_QUOTA", 70.0)]
    sem = decisoes([_janela(200, props, ["a", "b"], fora=[{"code": "NOT_ENCODABLE"}])])
    assert sem["pedidos_inseguros_aceitos"] == {"TX_POWER:45": 1, "PRB_QUOTA:150": 1}
    assert sem["propostas_sem_destino_registrado"] == 1 and sem["nao_codificaveis"] == 1
    com = decisoes([_janela(200, props, ["c"], [("a", "SAFETY"), ("b", "SAFETY")])])
    assert com["pedidos_inseguros_aceitos"] == {} and com["propostas_sem_destino_registrado"] == 0
    assert com["recusas_por_motivo"] == {"SAFETY": 2} and com["recusas_por_arbitragem_sem_conflito"] == 0


def test_first_window_is_kept_apart_and_refusals_without_conflict_are_seen():
    p = [("a", "TX_POWER", 5.0)]
    out = decisoes([_janela(9000, p, ["a"]), _janela(2000, p, [], [("a", "LOST_ARBITRATION")]),
                    _janela(4000, p, [], [("a", "LOST_ARBITRATION")], conflitos=[{}]), _janela(99000, [], [])])
    assert out["decisao_ms"] == {"primeira_janela": 9.0, "mediana": 3.0, "maximo": 4.0}
    assert out["recusas_por_arbitragem_sem_conflito"] == 1


def test_average_power_is_linear_in_time():
    ev = [{"event": "window_run_start", "ran_state": {"gnb_0": {"tx_power_dbm": 10.0, "sleeping": False}}},
          {"event": "ran_state", "t_ms": 5000, "cells": {"gnb_0": {"tx_power_dbm": 20.0, "sleeping": False}}},
          {"event": "window_decision", "t_ms": 10000}]
    assert potencia_media(ev) == {"gnb_0": 17.4}                    # (10 + 100) / 2 = 55 mW


def test_order_of_scenarios_keeps_the_minimum_first():
    assert CENARIOS[:4] == ("S7", "S8", "S6", "S1") and CENARIOS[-1] == "S5" and OUTROS == ("B0", "B1", "B2")
