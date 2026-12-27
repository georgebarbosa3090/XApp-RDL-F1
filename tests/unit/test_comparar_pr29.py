# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Pré-registro 29: plano, canal sem sorteio periódico, controle do método e hipóteses."""

import json
from pathlib import Path

import pytest

from scripts.closed_loop import comparar_pr29 as a

ROOT = Path(__file__).resolve().parents[2]
H1, H2, CONTROLE = ("H29.1 (o conflito continua)", "H29.2 (não atende pior que a prioridade estática)",
                    "controle do método (a RSRP fica parada)")


def campanha(ganho=0.0, conflito=5, saltos=0.0):
    return [{"cenario": c, "braco": b, "semente": s, "valida": True, "comandos_inseguros_na_captura": 0,
             "satisfacao": 0.7 + ganho * (b == "B3F"), "reversoes": {"total": 1}, "saltos_pct": saltos if c == "S2" else None,
             "janelas_com_conflito": int(b == "B3F" and s - 29000 <= conflito)} for c, b, s in a.plano()]


@pytest.mark.parametrize("cen", ["S2", "S3"])
def test_so_o_sorteio_da_condicao_saiu(cen):
    at = json.loads((ROOT / f"simulations/nori/cenarios/{cen}.json").read_text(encoding="utf-8"))["atributos"]
    assert at == {"ns3::ThreeGppChannelModel::UpdatePeriod": "100ms", "ns3::ThreeGppPropagationLossModel::ShadowingEnabled": "true"}


def test_plano():
    p = a.plano()
    assert len(p) == len(set(p)) == 20 and [c for c, _, _ in p] == ["S3"] * 10 + ["S2"] * 10
    assert p[:4] == [("S3", "B2", 29001), ("S3", "B3F", 29001), ("S3", "B3F", 29002), ("S3", "B2", 29002)]


@pytest.mark.parametrize("ganho,esperado", [(0.0, "confirmada"), (0.05, "confirmada"), (-0.05, "refutada")])
def test_satisfacao_decide_a_segunda(ganho, esperado):
    d = a.decide(campanha(ganho))
    assert [(d[c][H1], d[c][H2]) for c in ("S2", "S3")] == [("confirmada", esperado)] * 2


def test_misto_nao_conclui():
    x = campanha()
    for r in x:
        if r["braco"] == "B3F":
            r["satisfacao"] += 0.1 if r["semente"] % 2 else -0.1
    assert a.decide(x)["S2"][H2] == "sem conclusão"


def test_minimo_de_execucoes_com_conflito_por_cenario():
    d = a.decide(campanha(conflito=2))
    assert (d["S2"][H1], d["S3"][H1]) == ("refutada", "confirmada")
    assert d["S2"]["conclusao"].startswith("não adotar") and d["S3"]["conclusao"].startswith("propor")


@pytest.mark.parametrize("saltos", [None, 1.5])
def test_rsrp_que_ainda_muda_deixa_o_s2_sem_resposta(saltos):
    d = a.decide(campanha(saltos=saltos))
    assert (d["S2"][CONTROLE], d["S2"][H1], d["S2"][H2]) == ("falhou", "sem resposta", "sem resposta")
    assert d["S3"][CONTROLE] == "não se aplica" and d["S3"][H1] == "confirmada"


def test_execucao_faltando_so_afeta_o_cenario_dela():
    d = a.decide([r for r in campanha() if (r["cenario"], r["semente"]) != ("S2", 29003)])
    assert d["S2"]["conclusao"].startswith("sem resposta") and d["S3"][H1] == "confirmada"


@pytest.mark.parametrize("atributos,valida", [({}, True), ({a.ATRIBUTO: "100ms"}, False)])
def test_recusa_execucao_com_o_canal_sorteado(tmp_path, monkeypatch, atributos, valida):
    monkeypatch.setattr(a.p26, "analisa", lambda run: {"valida": True, "problemas": []})
    (tmp_path / "raw").mkdir()
    (tmp_path / "raw/cenario_resolvido.json").write_text(json.dumps({"atributos": atributos}), encoding="utf-8")
    w = {"type": "window", "decision": {"resolutions": [{}]}, "kpm": {
        "cells": [{"gnb": 0, "cell_id": 1, "tx_power_dbm": 30.0}], "ues": [{"ue": 1, "rsrp_dbm": {"1": -90.0}}]}}
    (tmp_path / "raw/closed_loop_log.jsonl").write_text("\n".join(json.dumps(w) for _ in range(3)), encoding="utf-8")
    r = a.analisa(tmp_path)
    assert (r["valida"], r["saltos_pct"], r["janelas_com_conflito"]) == (valida, 0.0, 3)


def test_validacao_e_outras_campanhas_ficam_fora():
    assert a.da_campanha("pr29_S2_B2_seed29001") and a.da_campanha("pr29_S3_B3F_seed29005")
    assert not a.da_campanha("pr29_S2_B3F_seed29000") and not a.da_campanha("pr26_S2_B3F_seed26001")
