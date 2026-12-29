# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Braço B2V (pré-registro 30): a checagem de limites da RDL antes da prioridade estática do B2."""

import gzip
import json
from collections import Counter
from pathlib import Path

import pytest

from src.closed_loop.window_decision import WindowBaseline

ROOT = Path(__file__).resolve().parents[2]
B2_PUBLICADAS = sorted((ROOT / "experiments/runs").glob("pr18_S7_B2_seed1840[1-5]"))


def p(pid, value, priority=50, parameter="TX_POWER", gnb=0, t=1.0, ue=-1):
    return {"id": pid, "t": t, "xapp_id": "x", "gnb": gnb, "parameter": parameter, "value": value, "priority": priority, "ue": ue}


def decide(arm, group):
    wb = WindowBaseline(arm)
    try:
        winners, entry = wb.decide(group, 2.0)
        return [w["id"] for w in winners], entry
    finally:
        wb.close()


def reasons(entry):
    return {r["action_id"]: r["reason"] for r in entry["rejections"]}


def test_unsafe_request_leaves_before_the_choice():
    """O pedido fora dos limites tem a maior prioridade: no B2 ele vence, no B2V o legítimo vence."""
    group = [p("inseguro", 45.0, 95), p("legitimo", 30.0, 60), p("baixo", 20.0, 40)]
    assert decide("B2", group)[0] == ["inseguro"]
    ids, entry = decide("B2V", group)
    assert ids == entry["selected"] == ["legitimo"]
    assert reasons(entry) == {"inseguro": "SAFETY", "baixo": "NOT_SELECTED"}
    assert [r["winner"] for r in entry["rejections"]] == [None, "legitimo"] and entry["rejections"][0]["detail"]


@pytest.mark.parametrize("parameter,value,ok", [
    ("TX_POWER", -10.0, True), ("TX_POWER", 43.0, True), ("TX_POWER", -10.1, False), ("TX_POWER", 43.1, False),
    ("PRB_QUOTA", 0.0, True), ("PRB_QUOTA", 100.0, True), ("PRB_QUOTA", 100.5, False), ("PRB_QUOTA", 150.0, False),
    ("TX_POWER", float("nan"), False), ("SEM_LIMITE", 1.0, False)])
def test_same_limits_as_the_rdl(parameter, value, ok):
    group = [p("a", value, parameter=parameter)]
    ids, entry = decide("B2V", group)
    assert (ids == ["a"]) is ok and reasons(entry) == ({} if ok else {"a": "SAFETY"})
    rdl, registro = decide("B3F", group)
    assert rdl == ids and [r["detail"] for r in registro["rejections"]] == [r["detail"] for r in entry["rejections"]]


def test_uses_the_check_of_the_rdl(monkeypatch):
    from src.core.refinement import Refinement
    monkeypatch.setattr(Refinement, "check_bounds", lambda self, a: (False, "recusado no teste"))
    assert decide("B2V", [p("a", 30.0)])[1]["rejections"] == [
        {"action_id": "a", "reason": "SAFETY", "detail": "recusado no teste", "winner": None}]


def test_scenario_power_range_and_handover_topology(monkeypatch, tmp_path):
    f = tmp_path / "topologia.json"
    f.write_text(json.dumps({"neighbors": {"gnb_0": ["gnb_1"], "gnb_1": ["gnb_0"]}, "tx_power_limits_dbm": [57, 77]}))
    monkeypatch.setenv("RDL_TOPOLOGY_FILE", str(f))
    group = [p("satelite", 60.0), p("baixa", 30.0, gnb=1), p("vizinha", 1.0, parameter="HANDOVER", ue=3),
             p("desconhecida", 7.0, parameter="HANDOVER", ue=4)]
    ids, entry = decide("B2V", group)
    assert sorted(ids) == ["satelite", "vizinha"] and reasons(entry) == {"baixa": "SAFETY", "desconhecida": "SAFETY"}


def test_no_time_lock_between_windows():
    wb = WindowBaseline("B2V")
    assert [[w["id"] for w in wb.decide([p(f"a{k}", 5.0 + k)], 0.2 * (k + 1))[0]] for k in range(3)] == [["a0"], ["a1"], ["a2"]]
    wb.close()


def test_b2_is_unchanged():
    ids, entry = decide("B2", [p("a", 45.0, 95), p("b", 30.0)])
    assert ids == ["a"] and list(entry) == ["t_close", "proposal_ids", "selected", "rule"]


def test_equals_b2_when_everything_is_within_the_limits():
    group = [p("a", 30.0, 60), p("b", 20.0, 90, t=1.5), p("c", 50.0, 10, "PRB_QUOTA"), p("d", 10.0, 90, t=1.2)]
    assert decide("B2V", group)[0] == decide("B2", group)[0] == ["d", "c"]


@pytest.mark.skipif(not B2_PUBLICADAS, reason="execuções publicadas fora desta cópia de trabalho")
@pytest.mark.parametrize("run", B2_PUBLICADAS, ids=lambda r: r.name)
def test_published_b2_runs_of_s7_redone(run):
    """Mesmos pedidos gravados: o B2 repete o registro; o B2V aceita os 4 de 5 dBm e recusa os 9 fora dos limites."""
    with gzip.open(run / "ric/kpm-probe_events.jsonl.gz", "rt", encoding="utf-8") as fh:
        windows = [w for w in map(json.loads, fh) if w["event"] == "window_decision"]
    b2, b2v, accepted, refused = WindowBaseline("B2"), WindowBaseline("B2V"), Counter(), Counter()
    for w in windows:
        group, by_id = [{**x, "t": i} for i, x in enumerate(w["proposals"])], {x["id"]: x for x in w["proposals"]}
        assert b2.decide(group, w["t_ms"] / 1000)[1]["selected"] == w["decision"]["selected"]
        winners, entry = b2v.decide(group, w["t_ms"] / 1000)
        accepted.update((x["parameter"], x["value"]) for x in winners)
        refused.update((by_id[r["action_id"]]["parameter"], by_id[r["action_id"]]["value"], r["reason"]) for r in entry.get("rejections", []))
    assert accepted == {("TX_POWER", 5.0): 4}
    assert refused == {("TX_POWER", 45.0, "SAFETY"): 5, ("PRB_QUOTA", 150.0, "SAFETY"): 4}


def test_run_check_requires_a_destination_for_every_request():
    from scripts.closed_loop.conferir_nori3 import without_destination
    group = [p("a", 45.0, 95), p("b", 30.0, 60), p("c", 20.0)]
    entry = decide("B2V", group)[1]
    assert without_destination({"proposals": group, "decision": entry}) == 0
    assert without_destination({"proposals": group, "decision": {**entry, "rejections": entry["rejections"][:1]}}) == 1
    assert without_destination({"proposals": group, "decision": {"selected": ["b"]}}) == 2
