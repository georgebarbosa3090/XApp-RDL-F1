"""Dependências aprendidas dos registros (braço B3L): tabela por semente deixada de fora, troca da tabela fixa da
Percepção e regra entre células pelo efeito aprendido na vizinha."""
import json
from types import SimpleNamespace

import pytest

from src.conflict_types import ConflictType, XAppAction
from src.core.inter_cell import LEARNED_NEIGHBOR_EFFECT, InterCellRules
from src.core.learned_knowledge import apply_learned, load_fold, seed_of_run
from src.core.perception import Perception

TABELA = {"metodo": {"z_mediana": 1.5}, "sha256_fontes": "abc",
          "folds": {"9901": {"local": {"PRB_QUOTA": ["RRU.PrbUsedDl"], "TX_POWER": ["L1M.DL-sinr"]},
                             "vizinha": {"TX_POWER": ["RRU.PrbUsedDl"]}}}}


@pytest.fixture()
def arquivo(tmp_path, monkeypatch):
    p = tmp_path / "dep.json"
    p.write_text(json.dumps(TABELA), encoding="utf-8")
    monkeypatch.setenv("RDL_LEARNED_KNOWLEDGE_FILE", str(p))
    return p


def act(xapp, node, parameter, value, aid):
    return XAppAction(xapp_id=xapp, node_id=node, parameter=parameter, value=value, priority=50, action_id=aid, timestamp=0.0)


def test_fold_never_contains_the_seed_of_the_run(arquivo):
    assert seed_of_run("nori3_S4_B3L_seed9901-20261218T000000Z") == "9901"
    assert load_fold("nori3_S4_B3L_seed9901-x")["seed_left_out"] == "9901"
    with pytest.raises(ValueError):
        load_fold("nori3_S4_B3L_seed9902-x")          # sem tabela que exclua a 9902: não roda
    with pytest.raises(ValueError):
        load_fold("execucao-sem-semente")


def test_learned_table_replaces_the_fixed_one_and_keeps_the_rest_as_fallback(arquivo):
    p = Perception(inter_cell_rules=InterCellRules(neighbors={"gnb_0": {"gnb_1"}, "gnb_1": {"gnb_0"}}))
    app = SimpleNamespace(perception=p, inter_cell_rules=p.inter_cell_rules)
    fixed = dict(p.kpi_dependency_graph)
    info = apply_learned(app, load_fold("x_seed9901"))
    assert p.kpi_dependency_graph["PRB_QUOTA"] == ["RRU.PrbUsedDl"] and p.kpi_dependency_graph["TX_POWER"] == ["L1M.DL-sinr"]
    assert p.kpi_dependency_graph["HANDOVER"] == fixed["HANDOVER"] and "HANDOVER" in info["fixed_fallback"]
    assert info["learned"] == ["PRB_QUOTA", "TX_POWER"] and info["vizinha"] == ["TX_POWER"]


def test_learned_neighbour_effect_is_an_inter_cell_conflict(arquivo):
    rules = InterCellRules(neighbors={"gnb_0": {"gnb_1"}, "gnb_1": {"gnb_0"}})
    p = Perception(inter_cell_rules=rules)
    a, b = act("cco", "gnb_0", "TX_POWER", 10, "a"), act("qslice", "gnb_1", "PRB_QUOTA", 30, "b")
    assert rules.pair_conflict(a, b) is None                 # sem efeitos aprendidos: só as regras fixas
    assert not [c for c in p.detect_action_group([a, b]) if c.conflict_type == ConflictType.INTER_CELL]
    apply_learned(SimpleNamespace(perception=p, inter_cell_rules=rules), load_fold("x_seed9901"))
    assert rules.pair_conflict(a, b) == LEARNED_NEIGHBOR_EFFECT
    inter = [c for c in p.detect_action_group([a, b]) if c.conflict_type == ConflictType.INTER_CELL]
    assert len(inter) == 1 and inter[0].rule == LEARNED_NEIGHBOR_EFFECT
    far = act("qslice", "gnb_2", "PRB_QUOTA", 30, "c")      # célula que não é vizinha: nada
    assert rules.pair_conflict(a, far) is None
