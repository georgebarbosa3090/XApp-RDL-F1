"""Pós-renderizador do RIC: leitura de mensagens SCTP inteiras no E2Term (deploy/ric/e2term-rdl).

O manifesto de entrada é a saída real de ``helm -n ricplt get manifest r4-e2term`` (Release J, revisão 3), gravada na
bancada em 16/12/2026, antes da correção.
"""

import hashlib
import importlib.util
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[2]
MANIFESTO = (RAIZ / "tests/fixtures/ric/e2term_r4_relj_rev3_manifest.yaml").read_text(encoding="utf-8")
FONTE = RAIZ / "deploy/ric/e2term-rdl/leitura_sctp.c"

_spec = importlib.util.spec_from_file_location(
    "ric_helm_post_renderer_e2term", RAIZ / "deploy/ric/helm-postrenderer/ric_helm_post_renderer.py")
assert _spec is not None and _spec.loader is not None
pr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pr)


def _deployment(texto):
    return next(d for d in yaml.safe_load_all(texto)
                if d and d["kind"] == "Deployment" and d["metadata"]["name"] == pr.E2TERM_DEPLOYMENT)


def _limpa(monkeypatch):
    for v in ("RIC_RTMGR_BINARY", "RIC_DBAAS_PERSIST_SIZE", "RIC_E2TERM_SCTP_LIB"):
        monkeypatch.delenv(v, raising=False)


def test_sem_variavel_o_e2term_fica_como_o_chart(monkeypatch):
    _limpa(monkeypatch)
    out, log = pr.transform(MANIFESTO)
    assert _deployment(out) == _deployment(MANIFESTO) and log == []


def test_biblioteca_carregada_sem_mudar_o_resto(monkeypatch):
    _limpa(monkeypatch)
    monkeypatch.setenv("RIC_E2TERM_SCTP_LIB", str(FONTE))       # qualquer arquivo serve: só o caminho e o hash entram
    antes, depois = _deployment(MANIFESTO), _deployment(pr.transform(MANIFESTO)[0])
    pod = depois["spec"]["template"]
    c = pod["spec"]["containers"][0]
    assert c["env"].pop(0) == {"name": "LD_PRELOAD", "value": pr.E2TERM_LIB}
    assert c["volumeMounts"].pop(0) == {"mountPath": pr.E2TERM_LIB, "name": "e2term-sctp-lib", "readOnly": True}
    assert pod["spec"]["volumes"].pop(0) == {"name": "e2term-sctp-lib", "hostPath": {"path": str(FONTE), "type": "File"}}
    sha = pod["metadata"].pop("annotations")["rdl.oran/e2term-sctp-lib-sha256"]
    assert sha == hashlib.sha256(FONTE.read_bytes()).hexdigest()
    assert depois == antes
