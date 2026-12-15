"""GET /kg da RDL no pod da kpm-probe, lido pelo CronJob do kg-neo4j (docs/04 §A.6)."""

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
RDL_POD = ROOT / "deploy/helm/xapp-kpm-probe/files/rdl_pod.py"


@pytest.fixture()
def rdl_pod():
    sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location("rdl_pod_kg", RDL_POD)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _graph():
    from src.core.knowledge_graph import KnowledgeGraph
    kg = KnowledgeGraph()
    kg.record_decision("d1", "priority", [])
    kg.add_node("cell:gnb_0", "cell")
    return kg


def test_kg_sem_decisor_devolve_none(rdl_pod):
    rdl_pod._decider = None
    assert rdl_pod.knowledge_graph({"full": ["true"]}) is None


def test_kg_contagens_e_grafo_inteiro(rdl_pod):
    kg = _graph()
    rdl_pod._decider = SimpleNamespace(app=SimpleNamespace(knowledge_graph=kg))
    assert rdl_pod.knowledge_graph({}) == kg.stats()
    full = rdl_pod.knowledge_graph({"full": ["true"]})
    assert full["schema"] == "xapp-rdl/knowledge-graph/v1"
    assert full == kg.to_dict()


def test_kg_neo4j_le_a_kpm_probe_por_padrao():
    values = yaml.safe_load((ROOT / "deploy/helm/kg-neo4j/values.yaml").read_text(encoding="utf-8"))
    assert values["source"]["url"] == "http://service-ricxapp-kpm-probe-http.ricxapp:8080"
    handler = (ROOT / "deploy/helm/xapp-kpm-probe/files/kpm_probe.py").read_text(encoding="utf-8")
    assert '"/kg"' in handler and "rdl_pod.knowledge_graph(" in handler
