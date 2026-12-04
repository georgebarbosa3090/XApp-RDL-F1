"""Pós-renderizador do RIC: DBaaS persistente (achado 85, gate GA1).

O manifesto de entrada é a saída real de ``helm get manifest r4-dbaas -n ricplt`` (chart dbaas-2.0.0 do ric-dep
Release J, revisão 2, antes da persistência), gravada na bancada em 3/12/2026:
tests/fixtures/ric/dbaas_r4_relj_rev2_manifest.yaml.
"""

import importlib.util
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
MANIFESTO = (RAIZ / "tests/fixtures/ric/dbaas_r4_relj_rev2_manifest.yaml").read_text(encoding="utf-8")

_spec = importlib.util.spec_from_file_location(
    "ric_helm_post_renderer", RAIZ / "deploy/ric/helm-postrenderer/ric_helm_post_renderer.py")
pr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pr)


def _doc(manifesto: str, kind: str, name: str) -> str:
    for doc in re.split(r"(?m)^---[ \t]*$", manifesto):
        if re.search(rf"(?m)^kind:\s*{kind}$", doc) and re.search(rf"(?m)^  name:\s*{name}$", doc):
            return doc
    raise AssertionError(f"{kind}/{name} ausente")


def test_sem_variavel_o_dbaas_fica_como_o_chart(monkeypatch):
    monkeypatch.delenv("RIC_DBAAS_PERSIST_SIZE", raising=False)
    monkeypatch.delenv("RIC_RTMGR_BINARY", raising=False)
    out, log = pr.transform(MANIFESTO)
    sts = _doc(out, "StatefulSet", pr.DBAAS_STATEFULSET)
    assert "volumeClaimTemplates" not in sts
    assert "- /data/redis.conf" in sts
    assert "appendonly no" in _doc(out, "ConfigMap", pr.DBAAS_CONFIGMAP)
    assert log == []


def test_persistencia_monta_pvc_em_data_e_config_em_conf(monkeypatch):
    monkeypatch.setenv("RIC_DBAAS_PERSIST_SIZE", "1Gi")
    monkeypatch.delenv("RIC_DBAAS_STORAGECLASS", raising=False)
    out, log = pr.transform(MANIFESTO)
    sts = _doc(out, "StatefulSet", pr.DBAAS_STATEFULSET)
    assert "- /conf/redis.conf" in sts and "/data/redis.conf" not in sts
    assert re.search(r"(?m)^        - mountPath: /conf\n          name: config\n          readOnly: true\n"
                     r"        - mountPath: /data\n          name: data$", sts)
    assert re.search(r"(?m)^  volumeClaimTemplates:\n  - metadata:\n      name: data\n", sts)
    assert "storage: 1Gi" in sts
    assert "storageClassName" not in sts
    assert any("PVC de 1Gi" in linha for linha in log)


def test_persistencia_liga_aof_no_redis_conf(monkeypatch):
    monkeypatch.setenv("RIC_DBAAS_PERSIST_SIZE", "1Gi")
    out, _ = pr.transform(MANIFESTO)
    cm = _doc(out, "ConfigMap", pr.DBAAS_CONFIGMAP)
    assert "\\nappendonly yes\\nappendfsync everysec\\n" in cm
    assert "appendonly no" not in cm
    assert 'dir \\"/data\\"' in cm


def test_storageclass_explicita(monkeypatch):
    monkeypatch.setenv("RIC_DBAAS_PERSIST_SIZE", "2Gi")
    monkeypatch.setenv("RIC_DBAAS_STORAGECLASS", "local-path")
    out, _ = pr.transform(MANIFESTO)
    sts = _doc(out, "StatefulSet", pr.DBAAS_STATEFULSET)
    assert "      storageClassName: local-path\n" in sts
    assert "storage: 2Gi" in sts


def test_outros_objetos_inalterados(monkeypatch):
    monkeypatch.setenv("RIC_DBAAS_PERSIST_SIZE", "1Gi")
    out, _ = pr.transform(MANIFESTO)
    assert _doc(out, "Service", "service-ricplt-dbaas-tcp").strip() == \
        _doc(MANIFESTO, "Service", "service-ricplt-dbaas-tcp").strip()
