"""Critério do pré-registro 23 (scripts/closed_loop/aprender_dependencias.py), com séries fabricadas de efeito conhecido."""

import gzip
import json

import numpy as np
import pytest

from scripts.closed_loop import aprender_dependencias as a

TABELA = {"PRB_QUOTA": ["DRB.UEThpDl", "RRU.PrbUsedDl"], "TX_POWER": ["L1M.DL-sinr", "DRB.UEThpDl"]}
THP, PRB, SINR, DELAY = range(4)


@pytest.fixture(autouse=True)
def fewer_draws(monkeypatch):
    monkeypatch.setattr(a, "SORTEIOS", 2000)          # o menor p ainda passa na correção de Holm


def run(seed, param="PRB_QUOTA", effect=(), ramp=(), cells=1, step=200):
    """Dois UEs (eMBB e URLLC) por célula. ``effect``: (gNB, fatia, KPI, salto) a partir do controle; ``ramp``: o mesmo,
    mas começando 1 s antes dele. O controle sobe e desce o valor no gNB 0 a cada 4 s."""
    rng = np.random.default_rng(seed)
    n = 60_000 // step + 1
    ues = {(g, s): (s, 100 + rng.normal(0, 1, (4, n))) for g in range(cells) for s in (1, 2)}
    controls = []
    for i, t in enumerate(range(4000, 56_000, 4000)):
        controls.append((t, 0, param, None, 80.0 if i % 2 else 40.0))
        sign = 1 if i % 2 else -1
        for early, changes in ((0, effect), (1000 // step, ramp)):
            for g, s, k, jump in changes:
                ues[g, s][1][k, t // step + 1 - early:] += sign * jump
    return {"passo": step, "n": n, "ues": ues, "controles": controls}


def campaign(**kw):
    return [((c, s), f"x_{c}_B3_seed{s}", a.medidas(run(1000 * i + s, **kw))) for i, c in enumerate(("S7", "S6E")) for s in range(1, 6)]


POWER = campaign(param="TX_POWER", effect=[(0, 1, SINR, 5), (0, 2, SINR, 5)])      # o controle do método


def test_opposite_effects_in_slices_are_hidden_by_the_cell():
    res, d = a.compara(campaign(effect=[(0, 1, THP, 5), (0, 2, THP, -5)]) + POWER, TABELA)
    own = ("PRB_QUOTA", "propria")
    assert res[(*own, "fatia", "embb", "DRB.UEThpDl")]["efeito"] > 1 > -1 > res[(*own, "usuario", "urllc", "DRB.UEThpDl")]["efeito"]
    assert res[(*own, "celula", "todas", "DRB.UEThpDl")]["situacao"] == "não passa"
    assert d["controle_do_metodo"] and d["H23.1 (a média da célula esconde dependências)"] == "confirmada"
    assert d["H23.2 (algo que a tabela fixa não diz)"] == "refutada" and "pré-registro 18" in d["decisao"]


def test_no_effect_finds_nothing_and_without_the_control_there_is_no_answer():
    res, d = a.compara(campaign(), TABELA)
    assert not [k for k, r in res.items() if r["situacao"] == "passa"]
    assert d["H23.1 (a média da célula esconde dependências)"] == "sem resposta" and "controle do método" in d["decisao"]
    _, d = a.compara(campaign() + POWER, TABELA)
    assert d["H23.1 (a média da célula esconde dependências)"] == d["H23.2 (algo que a tabela fixa não diz)"] == "refutada"


def test_change_that_starts_before_the_control_does_not_pass():
    res, _ = a.compara(campaign(ramp=[(0, 1, THP, 8)]) + POWER, TABELA)
    r = res["PRB_QUOTA", "propria", "fatia", "embb", "DRB.UEThpDl"]
    assert r["situacao"] == "não passa" and abs(r["antes"]) > 1


def test_pair_outside_the_table_and_neighbor_effect_propose_the_campaign():
    for kw in ({"effect": [(0, 2, DELAY, -5)]}, {"effect": [(1, 1, THP, -5), (1, 2, THP, -5)], "cells": 2}):
        _, d = a.compara(campaign(**kw) + POWER, TABELA)
        assert d["H23.2 (algo que a tabela fixa não diz)"] == "confirmada" and d["decisao"] == "propor a campanha do B3L"
        assert bool(d["na_vizinha"]) == ("cells" in kw)


def test_few_groups_have_no_data():
    res, _ = a.compara(campaign(effect=[(0, 1, THP, 5)])[:7], TABELA)
    assert {r["situacao"] for r in res.values()} == {"sem dados"}


def test_one_second_reports_use_the_window_that_ends_at_the_control():
    serie = np.array([0.0, 0, 0, 7, 7, 7])
    assert a.diferenca(serie, 1000)[2] == 7 and a.diferenca(serie, 1000)[3] == 0
    fast = np.r_[np.zeros(10), np.full(10, 3.0)]                                   # muda depois da janela 9
    assert a.diferenca(fast, 200)[9] == 3


@pytest.mark.parametrize("controls, expected", [
    ([(4000, 40.0), (8000, 80.0)], {1}),                                           # o primeiro não tem valor anterior
    ([(4000, 40.0), (8000, 40.0)], set()),                                         # repetir o valor não é mudança
    ([(4000, 40.0), (8000, 80.0), (9000, 40.0)], set()),                           # a 1 s um do outro: não isolados
    ([(1000, 40.0), (1800, 80.0)], set()),                                         # antes de 2 s
])
def test_controls_that_count(controls, expected):
    r = run(1)
    r["controles"] = [(t, 0, "PRB_QUOTA", None, v) for t, v in controls]
    assert {m["controle"] for m in a.medidas(r)} == expected


def test_holm_and_names():
    res = {i: {"situacao": "testada", "p": p} for i, p in enumerate((0.01, 0.04, 0.03))}
    a.holm(res)
    assert [res[i]["p_holm"] for i in range(3)] == [0.03, 0.06, 0.06]
    assert a.grupo_de("pr19_S6Ex08_B2_seed19101") == a.grupo_de("pr19_S6Ex10_B3_seed19101") == ("S6E", 19101)
    assert a.grupo_de("n1sbrc_S8_B0_seed18303") == ("S8", 18303)


def test_reads_the_probe_file(tmp_path):
    d = tmp_path / "x_S8_B3_seed1"
    (d / "ric").mkdir(parents=True)
    (d / "raw").mkdir()
    (d / "ric/conferencia.json").write_text('{"problemas": []}')
    (d / "raw/cenario_resolvido.json").write_text('{"janelaDecisao": 1.0, "simTime": 5}')
    meid = "gnb_268_341_00000001"
    ev = [{"event": "kpm", "meid": meid, "t_raw": 2000, "node": {}},
          {"event": "kpm", "meid": meid, "t_raw": 2000, "ues": [{"ue_id": 7, "DRB.UEThpDl": 5.0, "DRB.NetworkSlicing.SST": 2}]},
          {"event": "control_request", "control_seq": 1, "t_ms": 2000, "cell_id": 1, "parameter": "PRB_QUOTA", "value": 40, "ue_id": None},
          {"event": "control_request", "control_seq": 2, "t_ms": 3000, "cell_id": 1, "parameter": "PRB_QUOTA", "value": 50, "ue_id": None},
          {"event": "control_outcome", "control_seq": 1, "outcome": "ACK"}, {"event": "control_outcome", "control_seq": 2, "outcome": "FAILURE"}]
    with gzip.open(d / "ric/kpm-probe_events.jsonl.gz", "wt", encoding="utf-8") as fh:
        fh.writelines(json.dumps(e) + "\n" for e in ev)
    r = a.ler(d)
    sst, m = r["ues"][0, 7]
    assert (r["passo"], r["n"], sst, m[THP, 2]) == (1000, 6, 2, 5.0) and np.isnan(m[PRB, 2]) and np.isnan(m[THP, 1])
    assert r["controles"] == [(2000, 0, "PRB_QUOTA", None, 40.0)]
    (d / "ric/conferencia.json").write_text('{"problemas": ["x"]}')
    with pytest.raises(SystemExit):
        a.ler(d)
