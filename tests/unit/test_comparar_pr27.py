# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Pré-registro 27: plano, cenário sem SRS, abortos do simulador e hipóteses."""

import json
from pathlib import Path

import pytest

from scripts.closed_loop import comparar_pr27 as a

ROOT = Path(__file__).resolve().parents[2]


def campanha(ganho=0.0, inseguros=0):
    return [{"cenario": "S6", "braco": b, "semente": s, "valida": True, "comandos_inseguros_na_captura": inseguros * (b == "B3F"),
             "satisfacao": 0.7 + 0.001 * (s % 3) + ganho * (b == "B3F"), "reversoes": {"total": 9}} for _, b, s in a.plano()]


def refeitas(muda=()):
    return [{"cenario": "S6", "semente": s, "execucao": f"pr27_S6_B3F_seed{s}", "repete_o_gravado": True,
             "janelas_com_outra_decisao": int(s in muda)} for s in a.SEMENTES]


def hipoteses(linhas, ref=None, abortos=None):
    d = a.decide(linhas, refeitas() if ref is None else ref, abortos or {})
    return [v for k, v in d.items() if k.startswith("H27")]


def test_o_s6_roda_sem_srs():
    assert json.loads((ROOT / "simulations/nori/cenarios/S6.json").read_text(encoding="utf-8"))["radio"]["srs"] is False


def test_plano():
    p = a.plano()
    assert len(p) == len(set(p)) == 60
    primeiros = [b for _, b, _ in p[::2]]
    assert primeiros.count("B2") == primeiros.count("B3F") == 15


@pytest.mark.parametrize("ganho,esperado", [(0.0, "confirmada"), (0.05, "confirmada"), (-0.05, "refutada")])
def test_satisfacao_decide_a_segunda(ganho, esperado):
    assert hipoteses(campanha(ganho)) == ["confirmada", esperado, "confirmada"]


def test_inconclusivo_nao_confirma_nem_refuta():
    x = campanha()
    for r in x:
        if r["braco"] == "B3F":
            r["satisfacao"] += 0.2 if r["semente"] % 2 else -0.2
    assert hipoteses(x)[1] == "inconclusiva"


def test_aborto_refuta_a_primeira_mesmo_com_as_60_validas():
    assert hipoteses(campanha(), abortos={"pr27_S6_B3F_seed27001_t1_20270101000000": "x"})[0] == "refutada"


def test_execucao_faltando_deixa_sem_resposta():
    assert hipoteses(campanha()[1:], refeitas()[1:]) == ["sem resposta"] * 3


def test_uma_decisao_diferente_refuta_a_terceira():
    assert hipoteses(campanha(), refeitas({27007})) == ["confirmada", "confirmada", "refutada"]


def test_comando_inseguro_e_informado():
    assert a.decide(campanha(inseguros=1), refeitas(), {})["comandos_inseguros_B3F"] == 30


@pytest.mark.parametrize("janelas,log,esperado", [
    (58, 'msg="Not allowed state for starting SRS reception.", +11.6s', "Not allowed state for starting SRS reception."),
    (99, "corrupted double-linked list\nterminate called without an active exception", None),
    (0, 'msg="menos de 7 assinatura(s) KPM por gNB em 180 s"', None), (40, "interrompida", None)])
def test_so_conta_erro_fatal_depois_da_primeira_janela(tmp_path, janelas, log, esperado):
    (tmp_path / "ric").mkdir()
    (tmp_path / "logs").mkdir()
    (tmp_path / "ric/conferencia.json").write_text(json.dumps({"janelas": janelas}), encoding="utf-8")
    (tmp_path / "logs/stdout.log").write_text(log, encoding="utf-8")
    assert a.aborto(tmp_path) == esperado


def test_falha_sem_coleta_nao_e_aborto(tmp_path):
    assert a.aborto(tmp_path) is None


def test_validacao_e_outras_campanhas_ficam_fora():
    assert a.da_campanha("pr27_S6_B2_seed27001") and a.da_campanha("pr27_S6_B3F_seed27030_t1_20270101000000")
    assert not a.da_campanha("pr27_S6_B3F_seed27000") and not a.da_campanha("pr26_S6_B3F_seed26001")
