"""Etapa 1 da escala (docs/01 §C.8): registros da decisão numa só ida ao SDL e índice dos conflitos por alvo.

As decisões vêm de execuções gravadas (S5) e das propostas do catálogo; o grafo aleatório confere o índice contra a
busca que ele substituiu."""

import random

import pytest

from src.closed_loop.ric_windows import RicWindows
from src.closed_loop.window_decision import HrdlStream
from src.conflict_types import ConflictEvent, ConflictSeverity, ConflictType, XAppAction
from src.core.knowledge_graph import KnowledgeGraph
from src.infrastructure.sdl_repository import SdlIndisponivel
from tests.sdl_real import novo_sdl
from tests.unit.test_kg_sdl import decide
from tests.unit.test_ric_windows import CATALOG, CLOSED_LOOP, clean_sdl, kpm_of, meid_of, native_windows  # noqa: F401


class Storage:
    """Conta as idas ao SDL; ``broken`` simula o DBaaS fora do ar."""

    def __init__(self, inner):
        self.inner, self.sets, self.broken = inner, [], False

    def set(self, ns, values):
        if self.broken:
            raise ConnectionError("fora do ar")
        self.sets.append(dict(values))
        return self.inner.set(ns, values)

    def __getattr__(self, name):
        return getattr(self.inner, name)


def spy(memory):
    memory._storage = Storage(memory._storage)
    return memory._storage


def action(i=0, value=80.0):
    return XAppAction(f"x{i}", "gnb_0", "PRB_QUOTA", value, 50 + i)


# ---------------------------------------------------------------- gravação em lote
def test_batch_writes_once_and_reads_see_what_is_waiting():
    repo = novo_sdl()
    storage = spy(repo)
    with repo.batch():
        for i in range(50):
            repo.add_action(action(i))
        repo.save_decision("d1", {"strategy": "TVS"})
        with repo.batch():                                         # bloco interno não grava
            repo.save_rejection("a1", {"reason": "HYSTERESIS"})
        assert storage.sets == [] and repo.get_rejection("a1") == {"reason": "HYSTERESIS"}
        assert repo._get("decisions:d1") == {"strategy": "TVS"}
    assert len(storage.sets) == 1 and len(storage.sets[0]) == 52
    assert len(repo.keys("action_proposals:*")) == 50              # nenhuma proposta sobrescreve outra
    repo.save_decision("d2", {})                                   # fora do bloco, grava na hora
    assert len(storage.sets) == 2


def test_failed_batch_keeps_the_records_for_the_next_one():
    repo = novo_sdl()
    storage = spy(repo)
    storage.broken = True
    with pytest.raises(SdlIndisponivel, match="1 registros"):
        with repo.batch():
            repo.save_decision("d1", {"strategy": "TVS"})
    storage.broken = False
    with repo.batch():
        repo.save_decision("d2", {"strategy": "EEVS"})
    assert repo.keys("decisions:*") == ["decisions:d1", "decisions:d2"]


def test_records_made_before_an_error_are_still_written():
    repo = novo_sdl()
    with pytest.raises(ValueError):
        with repo.batch():
            repo.save_decision("d1", {})
            raise ValueError("erro na decisão")
    assert repo.keys("decisions:*") == ["decisions:d1"]


def test_decision_makes_at_most_two_trips_and_keeps_every_record():
    stream = HrdlStream()
    try:
        stream.app.persist_knowledge_graph(restore=True)
        storage = spy(stream.app.memory)
        decide(stream, windows=4)
        assert len(storage.sets) == 2 * 4                          # em cada decisão, o grafo e os registros
        kinds = {k.split(":")[0].split("_")[0] for values in storage.sets[1::2] for k in values}
        assert {"action", "conflict", "decisions", "rejection"} <= kinds
    finally:
        stream.close()


def _s5(run_id, deferred=True):
    run = RicWindows("S5", "B3", CATALOG, run_id, closed_loop=CLOSED_LOOP, proposals="xapps", window_s=0.2)
    run.app.memory.deferred = deferred
    return run, spy(run.app.memory)


def _window(run, w):
    messages = [dict(p, node_id=meid_of(p["gnb"]), ue=p["ue"] + 1 if p["ue"] >= 0 else -1) for p in w["proposals"]]
    t_ms = int(round(w["t"] * 1000))
    run.observe_state(t_ms, kpm_of(w))
    d = run.decide(t_ms, kpm_of(w), messages)
    return d["decision"].get("selected"), [(c["meid"], c["parameter"], c["value"]) for c in d["controls"]]


def test_window_decides_without_touching_the_sdl_and_decisions_do_not_change():
    run, storage = _s5("adiado")
    other, _ = _s5("na-hora", deferred=False)
    try:
        chosen = []
        for w in native_windows():
            storage.sets.clear()
            one = _window(run, w)
            assert storage.sets == []                              # nada vai ao SDL antes do controle
            run.save_window()
            assert len(storage.sets) <= 3                          # grafo, registros e estado
            assert one == _window(other, w)
            other.save_window()
            chosen.append(one)
        assert any(c for _, c in chosen)
        for prefix in ("conflict_*", "decisions:*", "rejection:*", "action_proposals:*"):
            assert len(run.app.memory.keys(prefix)) == len(other.app.memory.keys(prefix)) > 0
    finally:
        other.close()                                              # na ordem inversa: cada uma repõe o ambiente
        run.close()


def test_sdl_down_invalidates_the_window_only_after_the_decision():
    run, storage = _s5("sem-sdl")
    try:
        w = next(w for w in native_windows() if w["proposals"])
        storage.broken = True
        assert _window(run, w)[0] is not None
        with pytest.raises(SdlIndisponivel):
            run.save_window()
        storage.broken = False
        assert storage.sets == []
    finally:
        run.close()
    assert any(k.startswith("action_proposals:") for values in storage.sets for k in values)   # gravado ao encerrar


# ---------------------------------------------------------------- índice do histórico
def scan(kg, cell, parameter=None, since=0.0):
    """A busca anterior: percorre todas as ações da célula."""
    found = set()
    for aid in kg.predecessors(cell, "TARGETS"):
        if parameter is not None and kg.edge(aid, "TARGETS", cell).get("parameter") != parameter:
            continue
        found |= {c for c in kg.predecessors(aid, "INVOLVES") if kg.node(c).attrs.get("detected_at", 0.0) >= since}
    return sorted(found)


def scan_routed(kg, cell, parameter, since, until):
    times = {c: kg.node(c).attrs.get("t_route") for c in scan(kg, cell, parameter)}
    return sorted(c for c, t in times.items() if t is not None and since <= t <= until)


@pytest.mark.parametrize("seed", range(6))
def test_index_matches_the_scan_with_retention_and_changes(seed):
    rng = random.Random(seed)
    kg = KnowledgeGraph(max_events=40)
    cells, params, pool = ["gnb_0", "gnb_1"], ["PRB_QUOTA", "TX_POWER"], []

    def check(graph):
        for cell in cells:
            for p in params:
                assert graph.conflicts_on(cell, p) == scan(graph, cell, p)
                assert sorted(graph.routed_conflicts(cell, p, now - 5, now)) == scan_routed(graph, cell, p, now - 5, now)
            assert graph.conflicts_on(cell) == scan(graph, cell)
            assert graph.conflicts_on(cell, since=1000.0 + now / 2) == scan(graph, cell, since=1000.0 + now / 2)

    for step in range(120):
        now = float(step)
        pool.append(XAppAction(f"x{rng.randrange(5)}", rng.choice(cells), rng.choice(params), 10.0, 50))
        involved = rng.sample(pool[-8:], min(len(pool), rng.choice((1, 2, 3))))
        if rng.random() < 0.1:
            involved[0].parameter = rng.choice(params)             # a mesma ação regravada com outro alvo
        c = ConflictEvent(ConflictType.DIRECT, ConflictSeverity.HIGH, involved, detected_at=1000.0 + step)
        cid = kg.record_conflict(c)
        if rng.random() < 0.8 and kg.has_node(cid):
            kg.add_node(cid, "conflict", t_route=now)
            if rng.random() < 0.2:
                kg.add_node(cid, "conflict", t_route=now - rng.random() * 8)
        check(kg)
    back = KnowledgeGraph(max_events=40)                           # o índice também volta do SDL
    back.restore([dict(kg._event_record(n)) for n in kg._events])
    for cell in cells:
        for p in params:
            assert back.conflicts_on(cell, p) == kg.conflicts_on(cell, p)
    live = {n.id for n in kg.nodes("conflict")}
    assert {c for by in kg._by_target.values() for found in by.values() for c in found} <= live
    assert {c for times in kg._routed.values() for _, c in times} <= live and set(kg._targets) <= live
