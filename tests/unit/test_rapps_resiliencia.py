"""rApps em serviço (Resource_Optimizer_GR e governança) não caem quando o RIC fica indisponível no A1-PMS.

Visto em 3/12/2026: o DBaaS reiniciou, o A1 Mediator perdeu os tipos de política, o A1-PMS marcou o ric1 como
UNAVAILABLE e passou a responder 423 aos rApps, que saíam com código 1 (CrashLoopBackOff). Em serviço, a
política fica pendente e é republicada no ciclo seguinte; com --once, o erro continua sendo devolvido.
"""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load(nome):
    spec = importlib.util.spec_from_file_location(nome, ROOT / "rapps" / f"{nome}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _Fim(Exception):
    pass


def _sono_limitado(ciclos):
    chamadas = []

    def dorme(_s):
        chamadas.append(_s)
        if len(chamadas) >= ciclos:
            raise _Fim
    return dorme, chamadas


@pytest.mark.parametrize("nome, args", [
    ("resource_optimizer_gr", ["--interval-s", "1", "--hour", "23"]),
    ("governance_rapp", ["--interval-s", "1", "--rdl-url", "http://rdl"]),
])
def test_servico_republica_depois_de_423(monkeypatch, nome, args):
    mod = _load(nome)
    respostas = iter([423, 503] + [201] * 10)
    publicadas = []

    def publica(_url, body):
        st = next(respostas)
        publicadas.append((body["policy_id"], st))
        return st
    monkeypatch.setattr(mod, "publish", publica)
    if hasattr(mod, "fetch_report"):
        monkeypatch.setattr(mod, "fetch_report", lambda _u: {})
    dorme, _ = _sono_limitado(3)
    monkeypatch.setattr(mod.time, "sleep", dorme)
    with pytest.raises(_Fim):  # o laço segue até o sono limitado interromper: não houve return 1
        mod.main(args)
    assert [st for _, st in publicadas][:2] == [423, 503]
    assert 201 in [st for _, st in publicadas]  # republicada depois da falha


@pytest.mark.parametrize("nome, args", [
    ("resource_optimizer_gr", ["--once", "--hour", "23"]),
    ("governance_rapp", ["--once", "--rdl-url", "http://rdl"]),
])
def test_once_devolve_erro(monkeypatch, nome, args):
    mod = _load(nome)
    monkeypatch.setattr(mod, "publish", lambda _u, _b: 423)
    if hasattr(mod, "fetch_report"):
        monkeypatch.setattr(mod, "fetch_report", lambda _u: {})
    assert mod.main(args) == 1


def test_governanca_tolera_rdl_fora_do_ar(monkeypatch):
    mod = _load("governance_rapp")

    def falha(_u):
        raise ConnectionError("RDL fora do ar")
    monkeypatch.setattr(mod, "fetch_report", falha)
    dorme, chamadas = _sono_limitado(2)
    monkeypatch.setattr(mod.time, "sleep", dorme)
    with pytest.raises(_Fim):
        mod.main(["--interval-s", "1", "--rdl-url", "http://rdl"])
    assert len(chamadas) == 2
