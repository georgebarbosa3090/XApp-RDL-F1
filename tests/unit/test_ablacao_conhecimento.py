"""Ablações do conhecimento da RDL-N1 (B3I, B3C e B3K; pré-registro 13), com as propostas do catálogo de cenários."""
import copy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "scripts" / "certification"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import run_conflict_experiment as rce  # noqa: E402

CATALOG = rce.load_catalog()


def _kinds(log):
    return {r["conflict_type"] for w in log for r in w.get("resolutions", [])}


@pytest.mark.parametrize("scenario,kind,arm", [("S2", "INDIRECT", "B3I"), ("S4", "INTER_CELL", "B3C"),
                                               ("S2", "INDIRECT", "B3K"), ("S4", "INTER_CELL", "B3K")])
def test_ablation_removes_only_its_kind_of_conflict(scenario, kind, arm):
    full_log = rce.decide(scenario, "B3", CATALOG)[3]
    ablated_log = rce.decide(scenario, arm, CATALOG)[3]
    assert kind in _kinds(full_log)
    assert kind not in _kinds(ablated_log)


@pytest.mark.parametrize("scenario", ["S4", "S5", "S9", "S10", "S11", "S13", "G2"])
def test_without_inter_cell_rules_the_schedule_changes(scenario):
    assert rce.decide(scenario, "B3C", CATALOG)[2] != rce.decide(scenario, "B3", CATALOG)[2]


def test_direct_conflict_is_untouched_by_every_ablation():
    _, _, full, log = rce.decide("S1", "B3", CATALOG)
    assert _kinds(log) == {"DIRECT"}
    for arm in rce.KNOWLEDGE_ABLATION:
        assert rce.decide("S1", arm, CATALOG)[2] == full


def test_ablation_does_not_leak_to_the_next_b3():
    before = rce.decide("S4", "B3", CATALOG)[2]
    rce.decide("S4", "B3K", CATALOG)
    assert rce.decide("S4", "B3", CATALOG)[2] == before


def test_unknown_ablation_is_rejected():
    with pytest.raises(ValueError):
        rce.ablate_knowledge(None, ("tudo",))

@pytest.mark.parametrize("scenario", ["S4", "S5", "S9", "S10", "S11", "S13", "G2"])
def test_neighbor_list_is_not_what_changes_these_decisions(scenario):
    """Nesses cenários basta o destino do handover: sem a lista de vizinhas, o B3 decide igual (docs/06 §4.5)."""
    bare = copy.deepcopy(CATALOG)
    bare["scenarios"][scenario].pop("topology", None)
    assert rce.decide(scenario, "B3", bare)[2] == rce.decide(scenario, "B3", CATALOG)[2]
