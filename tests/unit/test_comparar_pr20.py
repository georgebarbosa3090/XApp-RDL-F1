"""Critério do pré-registro 20 (scripts/closed_loop/comparar_pr20.py), conferido em execuções gravadas da parte B do 13."""

import json
from pathlib import Path

import pytest

from scripts.closed_loop import comparar_pr20 as p
from tests.dados_locais import RUNS

ROOT = Path(__file__).resolve().parents[2]
ANALISE = json.loads((ROOT / "reports/avaliacao/ablacao_conhecimento_ric_real_20261223.json").read_text(encoding="utf-8"))


def medidas(cenario):
    """B3 e B3C gravados, nos lugares da primeira e da segunda repetição."""
    lugar = {"B3": "pr20r1", "B3C": "pr20r2"}
    return {(lugar[r["braco"]], r["semente"]): r for r in ANALISE["execucoes"] if r["cenario"] == cenario}


def par(cenario, semente):
    return p.compara(*(RUNS / f"pr13b_{cenario}_{b}_seed{semente}" for b in ("B3", "B3C")))


def test_only_the_design_enters():
    assert p.NOME.search("pr20r2_S11_B3_seed18003").groups() == ("pr20r2", "18003")
    assert not p.NOME.search("pr13b_S11_B3C_seed18001") and not p.NOME.search("pr18_S8_B3_seed18401")


@pytest.mark.parametrize("semente,quando,acoes", [(18001, 12.5, [12.2]), (18003, 1.2, []), (18004, 10.9, [10.6])])
def test_first_difference_and_order_of_arrival(semente, quando, acoes):
    r = par("S11", semente)
    assert r == {"identicas": False, "rede_difere_em_s": quando, "assinaturas_em_outra_ordem": True,
                 "acoes_em_outra_ordem_em_s": acoes, "mesmo_conteudo_ate_la": True}


def test_other_order_may_leave_the_network_identical():
    r = par("S13", 18001)
    assert r["identicas"] and r["acoes_em_outra_ordem_em_s"] == [15.4, 16.8]


def test_verdicts_with_recorded_measures():
    s11 = p.decide(medidas("S11"), {s: par("S11", s) for s in p.SEMENTES})
    assert (s11["H20.1"], s11["H20.3"], s11["pares_nao_identicos"]) == ("confirmada", "confirmada", 5)
    atraso = s11["atraso_ms"]
    assert atraso["alcanca_o_limite"] == (atraso["media_dos_modulos_relativa"] >= 0.10)
    s13 = p.decide(medidas("S13"), {s: par("S13", s) for s in p.SEMENTES})
    assert (s13["H20.1"], s13["H20.2"], s13["H20.3"]) == ("refutada", "refutada", "sem resposta")


def test_different_commands_before_the_network_refute_the_order_explanation():
    r = par("G2", 18003)                          # a regra recusou um pedido aos 5,4 s: o conteúdo mudou, e não a ordem
    assert not r["mesmo_conteudo_ate_la"]
    assert p.decide(medidas("G2"), {s: par("G2", s) for s in p.SEMENTES})["H20.3"] == "refutada"


def test_missing_run_gives_no_answer():
    m = medidas("S11")
    del m["pr20r2", 18005]
    r = p.decide(m, {})
    assert r["H20.2"] == "sem resposta" and r["faltam"] == ["pr20r2 18005"]
