"""Grafo de conhecimento guardado no SDL e remontado depois de uma queda da RDL (docs/02 §4.5).

Usa o DBaaS real e as propostas do catálogo, decididas pela RDL-N1."""

import sys
import time
from pathlib import Path

import pytest

from src.closed_loop.window_decision import HrdlStream, expand_proposals
from src.conflict_types import XAppAction
from src.infrastructure.sdl_repository import SdlIndisponivel, SdlRepository

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "scripts" / "certification"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import run_conflict_experiment as rce  # noqa: E402

SPEC = rce.load_catalog()["scenarios"]["S1"]
EVENTS = ("action", "conflict", "decision")


def decide(stream, windows=4):
    """Primeiras janelas do S1 com proposta, no relógio simulado."""
    groups = {}
    for e in expand_proposals(SPEC):
        groups.setdefault(round(e["t"], 3), []).append(e)
    for t in sorted(groups)[:windows]:
        stream.decide(groups[t], t + 0.2)


def events_of(graph):
    """Nós e arestas dos eventos, sem a marca de recarga."""
    data = graph.to_dict()
    ids = {n["id"] for n in data["nodes"] if n["kind"] in EVENTS}
    nodes = {n["id"]: {k: v for k, v in n.items() if k != "restored"} for n in data["nodes"] if n["id"] in ids}
    edges = sorted(str(e) for e in data["edges"] if e["src"] in ids or e["dst"] in ids)
    return nodes, edges


@pytest.fixture()
def stream(sdl_isolado):
    s = HrdlStream()
    s.app.persist_knowledge_graph(restore=True)
    yield s
    s.close()


def test_graph_comes_back_after_a_crash(stream):
    decide(stream)
    before = stream.app.knowledge_graph
    assert before.stats()["conflict"] > 0 and before.stats()["decision"] > 0
    # queda: o processo some sem avisar; a RDL nova só tem o que já estava no SDL
    other = HrdlStream()
    try:
        assert other.app.knowledge_graph.stats().get("conflict") is None
        info = other.app.persist_knowledge_graph(restore=True)
        after = other.app.knowledge_graph
        assert "error" not in info and info["events"] == sum(before.stats()[k] for k in EVENTS)
        assert events_of(after) == events_of(before)
        assert list(after._events) == list(before._events)           # a retenção continua pela ordem original
        assert after.op_totals()["writes"] == other_writes(after)
        cell, parameter = next((e["dst"], e["parameter"]) for e in after.to_dict()["edges"] if e["relation"] == "TARGETS")
        assert after.conflicts_on(cell, parameter) == before.conflicts_on(cell, parameter) != []
    finally:
        other.close()


def other_writes(graph):
    """Escritas contadas só pela montagem da topologia: a recarga não entra na conta do painel."""
    from src.core.knowledge_graph import KnowledgeGraph
    fresh = KnowledgeGraph()
    from src.core.perception import Perception
    Perception(knowledge_graph=fresh)
    return fresh.op_totals()["writes"]


def test_without_restore_the_run_starts_empty(stream):
    decide(stream)
    other = HrdlStream()
    try:
        other.app.persist_knowledge_graph(restore=False)
        assert other.app.knowledge_graph.stats().get("conflict") is None
    finally:
        other.close()


def test_retention_also_removes_from_the_sdl(stream, sdl_isolado):
    graph = stream.app.knowledge_graph
    graph.max_events = 5
    decide(stream)
    repo = SdlRepository(namespace=sdl_isolado)
    try:
        stored = {r["id"] for r in repo.load_graph_events()}
    finally:
        repo.close()
    assert stored == set(graph._events) and len(stored) == 5


def test_sdl_failure_does_not_stop_the_decision(stream, monkeypatch):
    original = stream.app.memory.save_graph_events

    def broken(changed, gone):
        raise SdlIndisponivel("DBaaS fora do ar")

    monkeypatch.setattr(stream.app.memory, "save_graph_events", broken)
    decide(stream, windows=1)
    graph = stream.app.knowledge_graph
    assert graph.stats()["decision"] == 1 and graph._dirty            # decidiu; as mudanças esperam a próxima gravação
    monkeypatch.setattr(stream.app.memory, "save_graph_events", original)
    stream.app._save_knowledge_graph()
    assert not graph._dirty and len(stream.app.memory.load_graph_events()) == len(graph._events)


def test_restored_conflict_keeps_its_real_age_in_the_router_clock(stream):
    """O relógio do roteador recomeça com o processo: um conflito antigo não pode parecer recente."""
    from src.core.knowledge_graph import KnowledgeGraph
    decide(stream)
    graph = stream.app.knowledge_graph
    cid = next(n.id for n in graph.nodes("conflict"))
    graph.add_node(cid, "conflict", t_route=900.0)                    # como faz o roteador da Fase 2
    records, _ = graph.take_changes()
    stored = [graph._event_record(n) for n in graph._events]
    assert cid in records
    back = KnowledgeGraph()
    back.restore(stored, clock=lambda: 3.0)
    age = time.time() - back.node(cid).attrs["detected_at"]
    assert back.node(cid).attrs["t_route"] == pytest.approx(3.0 - age, abs=0.5)


def test_action_of_a_lost_proposal_is_kept(stream):
    """A proposta que perdeu também volta: é ela que responde "por que esta proposta perdeu?"."""
    actions = [XAppAction(xapp_id=e["xapp_id"], node_id=f"gnb_{e['gnb']}", parameter=e["parameter"], value=e["value"],
                          priority=e["priority"], action_id=e["id"]) for e in expand_proposals(SPEC)[:2]]
    stream.app.process_actions(actions)
    ids = {r["id"] for r in stream.app.memory.load_graph_events()}
    assert {f"action:{a.action_id}" for a in actions} <= ids
