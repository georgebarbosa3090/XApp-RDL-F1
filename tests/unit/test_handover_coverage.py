# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Cobertura do destino no HANDOVER, braço B3FS (achado 120, docs/07 §4.2)."""

import json
from pathlib import Path

import pytest

from scripts.certification import run_conflict_experiment as rce
from src.closed_loop.ric_windows import RicWindows
from src.closed_loop.window_decision import DEFAULT_ARM

ROOT = Path(__file__).resolve().parents[2]
CLOSED_LOOP = json.loads((ROOT / "simulations/ns3/conflicts/closed_loop.json").read_text(encoding="utf-8"))
MEID = "gnb_268_341_0000000{}"
# o caso gravado: a célula 2 melhora 3,9 dB o UE 22 e piora 42,8 dB o UE 29
GRAVADO = {22: (-112.5, -108.6), 29: (-103.7, -146.6)}


def kpm_of(sinais, t=1.0):
    """UEs na célula 3, com (RSRP da célula 3, RSRP da célula 2); devolve o KPM por nó e o da janela."""
    por_no = {MEID.format(c): {"node": {}, "ues": [{"ue_id": u, "measurements": {}} for u in sinais] if c == 4 else []}
              for c in (3, 4)}
    ues = [{"ue": u, "gnb": 3, "cell_id": 4, "connected": True, "sst": 1, "thp_mbps": 1.0,
            "rsrp_dbm": {c: v for c, v in (("4", a), ("3", b)) if v is not None}} for u, (a, b) in sinais.items()]
    cells = [{"gnb": g, "cell_id": g + 1, "prb_util": 0.1} for g in (2, 3)]
    return por_no, {"t": t, "prb_by_slice": False, "cells": cells, "ues": ues}


@pytest.fixture
def run_of():
    runs = []

    def make(arm="B3FS"):
        runs.append(RicWindows("S6", arm, rce.load_catalog(), "teste-cobertura", closed_loop=CLOSED_LOOP,
                               proposals="xapps"))
        return runs[-1]
    yield make
    for r in runs:
        r.close()


def move(run, sinais, ue=-1, t=1.0, extra=None):
    por_no, janela = kpm_of(sinais, t)
    msg = {"xapp_id": "traffic_steering", "node_id": MEID.format(4), "parameter": "HANDOVER", "value": 2, "priority": 80}
    if ue >= 0:
        msg["ue_id"] = ue
    return run.decide(int(t * 1000), por_no, [msg, *(extra or [])], native=janela)


def moved(out):
    return sorted(c["ue_id"] for c in out["controls"] if c["parameter"] == "HANDOVER")


def test_the_recorded_case_keeps_the_uncovered_ue(run_of):
    out = move(run_of(), GRAVADO)
    assert moved(out) == [22]
    (blocked,) = out["decision"]["uncovered_ues"].values()
    assert blocked == [{"ue": 29, "origin_dbm": -103.7, "target_dbm": -146.6}]
    assert out["decision"]["rejections"] == [] and out["not_actuated"] == []


@pytest.mark.parametrize("arm", ["B3", "B3F", "B2"])
def test_other_arms_are_unchanged(run_of, arm):
    out = move(run_of(arm), GRAVADO)
    assert moved(out) == [22, 29] and "uncovered_ues" not in out["decision"]
    assert DEFAULT_ARM == "B3F"


def test_nobody_covered_refuses_the_proposal(run_of):
    run = run_of()
    out = move(run, {29: GRAVADO[29]})
    assert out["controls"] == [] and [r["reason"] for r in out["decision"]["rejections"]] == ["COVERAGE"]
    # não conta como SAFETY: o rApp GO poria a xApp em quarentena
    assert run.app._governance_view()["rejections"]["by_xapp"]["traffic_steering"] == {"COVERAGE": 1}


@pytest.mark.parametrize("sinais,vai", [
    ((-60.0, -109.9), True),      # evacuação: bem pior, mas coberto
    ((-120.0, -122.9), True),     # sem cobertura nas duas, diferença menor que 3 dB
    ((-120.0, -123.0), False),
    ((-107.1, -110.1), False),
    ((-120.0, None), True),       # sem a medida do destino, vale a regra atual
    ((None, -146.6), True)])
def test_both_conditions_are_needed(run_of, sinais, vai):
    assert moved(move(run_of(), {7: sinais})) == ([7] if vai else [])


def test_handover_of_one_ue(run_of):
    assert moved(move(run_of(), GRAVADO, ue=22)) == [22]
    assert moved(move(run_of(), GRAVADO, ue=29)) == []


def test_scenario_event_is_exempt_and_kpm_is_replaced(run_of):
    run = run_of()
    por_no, janela = kpm_of(GRAVADO)
    run.baseline.observe_kpm(janela, None)
    event = {"t": 1.0, "xapp_id": "falha", "gnb": 3, "parameter": "HANDOVER", "value": 2.0, "priority": 99, "ue": -1,
             "arrival": 0, "id": "evento", "node_id": "gnb_3", "scenario_event": True}
    actions, entry = run.baseline.decide([event], 1.0)
    assert [a["id"] for a in actions] == ["evento"] and "uncovered_ues" not in entry
    # janela seguinte sem UEs medidos: nada de sinal velho
    run.baseline.observe_kpm({"t": 9.0, "cells": janela["cells"], "ues": []}, None)
    actions, entry = run.baseline.decide([dict(event, id="ts", xapp_id="traffic_steering", scenario_event=False)], 9.0)
    assert "uncovered_ues" not in entry


def test_summary_of_the_redone_runs():
    from scripts.closed_loop.refazer_cobertura import resume
    base = {"cenario": "S6E", "repete_o_gravado": True}
    caso = {"xapp": "traffic_steering", "voltou_em_2s": True, "vazao_antes": 40.0, "vazao_depois": 3.0}
    r = resume([{**base, "primeira_diferenca_s": 5.8, "ues_movidos": 2, "ues_barrados": [caso, {**caso, "vazao_antes": None}],
                 "erros_db": [0.0, 4.0, 1.0]},
                {**base, "primeira_diferenca_s": None, "ues_movidos": 3, "ues_barrados": [], "erros_db": []},
                {**base, "repete_o_gravado": False}])["S6E"]
    assert (r["execucoes"], r["nao_repetem"], r["com_diferenca"], r["ues_movidos"], r["ues_barrados"]) == (3, 1, 1, 5, 2)
    assert r["barrados_que_a_rede_devolveu"] == 2 and r["por_xapp"] == {"traffic_steering": 2}
    assert r["vazao_dos_barrados"] == {"casos": 1, "ganharam": 0, "perderam": 1, "media_antes_mbps": 40.0, "media_depois_mbps": 3.0}
    assert r["erro_do_sinal_db"] == {"trocas": 3, "mediana": 1.0, "p90": 1.0}
