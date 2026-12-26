"""Achados 117 e 118: proposta repetida da mesma xApp e incumbente de alvo com a vencedora do TVS barrada."""
import types

import pytest

from src.conflict_types import ConflictType, XAppAction
from src.core import proposal_registry as preg


def act(xapp, node, param, value, prio, **kw):
    return XAppAction(xapp_id=xapp, node_id=node, parameter=param, value=float(value), priority=prio, **kw)


@pytest.fixture
def app(monkeypatch, tmp_path):
    topo = tmp_path / "topo.json"
    topo.write_text('{"neighbors": {"gnb_0": ["gnb_1"]}}', encoding="utf-8")
    monkeypatch.setenv("RDL_TOPOLOGY_FILE", str(topo))
    from src.rdl_xapp import RDLxApp
    instance = RDLxApp()
    instance.sent, instance.now = [], [100.0]
    instance.dispatcher.dispatch_control = lambda decision, **_: instance.sent.append(decision.selected_actions[0]) or "req"
    instance.xapp = types.SimpleNamespace(rmr_send=lambda *a, **k: True, stop=lambda: None)
    instance.refinement.clock = instance.perception.clock = lambda: instance.now[0]
    yield instance
    instance.stop()


def confirm(app, action, after_s=0.2):
    """Controle aplicado e confirmado pela RAN; o relógio anda menos que o intervalo mínimo."""
    app.process_actions([action])
    app.perception.commit_actions([action])
    app.now[0] += after_s
    app.sent.clear()


def seen_by_eevs(app):
    """Registra o que chega ao EEVS: (tipo do conflito, ações)."""
    calls, resolve = [], app.reasoning.resolve

    def spy(conflict):
        if conflict.conflict_type != ConflictType.DIRECT:
            calls.append((conflict.conflict_type, list(conflict.involved_xapps)))
        return resolve(conflict)
    app.reasoning.resolve = spy
    return calls


def reasons(app):
    return {e["action_id"]: e for e in app.proposals.query()}


def test_newest_proposal_of_the_same_xapp_wins_even_with_lower_priority(app):
    old, new = act("a", "gnb_0", "PRB_QUOTA", 80, 80), act("a", "gnb_0", "PRB_QUOTA", 40, 60)
    app.process_actions([old, new])
    assert app.sent == [new]
    entry = reasons(app)[old.action_id]
    assert entry["reason"] == preg.LOST_ARBITRATION and "superseded" in entry["detail"]


def test_unsafe_newest_does_not_supersede_the_valid_one(app):
    valid, unsafe = act("a", "gnb_0", "TX_POWER", 30, 60), act("a", "gnb_0", "TX_POWER", 60, 60)
    app.process_actions([valid, unsafe])
    assert app.sent == [valid] and reasons(app)[unsafe.action_id]["reason"] == preg.SAFETY


@pytest.mark.parametrize("owner", ["p", "b"])
def test_incumbent_of_a_held_target_still_opposes_in_the_indirect_stage(app, owner):
    """A dona da ação em vigor pode ser outra xApp ou uma das que propõem agora."""
    incumbent = act(owner, "gnb_0", "TX_POWER", 40, 70)
    confirm(app, incumbent)
    calls = seen_by_eevs(app)
    quota = act("a", "gnb_0", "PRB_QUOTA", 80, 90)
    b, c = act("b", "gnb_0", "TX_POWER", 30, 60), act("c", "gnb_0", "TX_POWER", 35, 65)
    app.process_actions([quota, b, c])
    assert len(calls) == 1 and calls[0][0] == ConflictType.INDIRECT
    assert {a.action_id for a in calls[0][1]} == {quota.action_id, incumbent.action_id}
    assert all(a.parameter != "TX_POWER" for a in app.sent)          # o alvo barrado não recebe controle
    for p in (b, c):                                                 # e o motivo continua sendo o intervalo mínimo
        assert reasons(app)[p.action_id]["reason"] == preg.HYSTERESIS
        assert reasons(app)[p.action_id]["retry_after_ms"] > 0


def test_held_target_without_incumbent_stays_blocked(app):
    calls = seen_by_eevs(app)
    first = act("p", "gnb_0", "TX_POWER", 40, 70)
    app.process_actions([first])                                     # enviado, mas a RAN não confirmou
    app.now[0] += 0.2
    app.sent.clear()
    quota = act("a", "gnb_0", "PRB_QUOTA", 80, 90)
    app.process_actions([quota, act("b", "gnb_0", "TX_POWER", 30, 60), act("c", "gnb_0", "TX_POWER", 35, 65)])
    assert app.sent == [quota] and calls == []


@pytest.mark.parametrize("priority, barred", [(60, False), (85, True)])   # a incumbente vence o TVS ou a vencedora é barrada
@pytest.mark.parametrize("in_force, opposes", [(5, True), (40, False)])
def test_inter_cell_incumbent_only_opposes_if_it_breaks_the_rule(app, in_force, opposes, priority, barred):
    """O handover para a gnb_1 só encontra oposição se a potência em vigor nela for reduzida."""
    incumbent = act("p", "gnb_1", "TX_POWER", in_force, 70)
    confirm(app, incumbent)
    calls = seen_by_eevs(app)
    handover = act("a", "gnb_0", "HANDOVER", 1, 80)
    lower = [act("b", "gnb_1", "TX_POWER", 4, priority), act("c", "gnb_1", "TX_POWER", 3, priority)]
    app.process_actions([handover, *lower])
    assert {reasons(app)[p.action_id]["reason"] for p in lower} == {preg.HYSTERESIS if barred else preg.LOST_ARBITRATION}
    inter = [acts for kind, acts in calls if kind == ConflictType.INTER_CELL]
    assert bool(inter) == opposes
    if opposes:
        assert incumbent in inter[0]
    else:
        assert app.sent == [handover]
