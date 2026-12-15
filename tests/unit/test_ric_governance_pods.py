"""ric-governance na bancada de pods (docs/04 §A.6.2): os rótulos das políticas batem com os dos pods."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def _text(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_rdl_e_controlador_sao_a_kpm_probe():
    v = yaml.safe_load(_text("deploy/helm/ric-governance/values-rdl-pods.yaml"))
    assert v["ricxapp"]["rdl"]["podLabels"] == {"app.kubernetes.io/name": "kpm-probe"}
    assert v["ricxapp"]["e2Controllers"] == [{"app.kubernetes.io/name": "kpm-probe"}]
    assert v["routes"]["enabled"] is False
    # o seletor do pod da kpm-probe tem o rótulo usado pela política
    assert "app.kubernetes.io/name: {{ include \"kpm-probe.name\" . }}" in _text(
        "deploy/helm/xapp-kpm-probe/templates/_helpers.tpl")


def test_proponentes_e_adqp_tem_o_rotulo_e_o_ts_nao():
    v = yaml.safe_load(_text("deploy/helm/ric-governance/values-rdl-pods.yaml"))
    key, value = next(iter(v["ricxapp"]["rdl"]["proposerLabel"].items()))
    rotulo = f'{key}: "{value}"'
    assert rotulo in _text("deploy/helm/xapps-proponentes/templates/xapps.yaml")
    ts = _text("deploy/helm/xapp-ts-original/templates/ts.yaml")
    linhas = [ln for ln in ts.splitlines() if "labels:" in ln and "app.kubernetes.io/name:" in ln]
    adqp = [ln for ln in linhas if "xapp-ts-adqp" in ln]
    ts_pod = [ln for ln in linhas if "name: xapp-ts-original," in ln]
    assert adqp and all(rotulo in ln for ln in adqp)
    assert ts_pod and not any(rotulo in ln for ln in ts_pod)


def test_governanca_entra_no_tudo_depois_dos_pods():
    script = _text("scripts/implantar_servidor.sh")
    linha = next(ln for ln in script.splitlines() if ln.startswith("FASES_TUDO="))
    fases = linha.split("(", 1)[1].rstrip(")").split()
    assert fases.index("governanca") > max(fases.index(f) for f in ("rdl", "xapps", "ts", "rapps"))
    assert "values-rdl-pods.yaml" in script and "verificar_governanca" in script
