"""Resposta direta do RDL_ACTION_RESULT (30001) à proponente, por wormhole (docs/01 §B.6.3)."""

import importlib.util
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FILE = ROOT / "deploy/helm/xapp-kpm-probe/files/kpm_probe.py"


@pytest.fixture(scope="module")
def kp(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("kpm_probe")
    env = {"XAPP_HTTP_HOST": "h", "XAPP_RMR_HOST": "r", "E2MGR_URL": "http://e", "SUBMGR_URL": "http://s",
           "APPMGR_URL": "http://a", "EVENTS_FILE": str(tmp / "logs" / "events.jsonl"), "ASN_DIR": str(tmp / "asn")}
    old = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    sys.path.insert(0, str(ROOT))
    try:
        spec = importlib.util.spec_from_file_location("kpm_probe_result_direct", FILE)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    except Exception as exc:  # noqa: BLE001 - dependências do pod ausentes no ambiente de teste
        pytest.skip(f"kpm_probe.py não importa fora do pod: {exc}")
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    return mod


class FakeRmr:
    RMR_OK = 0
    RMR_MS_MSG_STATE = "state"

    def __init__(self, wh_id=7, wh_state=0):
        self.wh_id, self.wh_state = wh_id, wh_state
        self.opened, self.wh_sent, self.table_sent, self.closed = [], [], [], []

    def rmr_wh_open(self, ctx, target):
        self.opened.append(target)
        return self.wh_id

    def rmr_alloc_msg(self, ctx, size, payload=None, gen_transaction_id=True, mtype=None):
        return {"payload": payload, "mtype": mtype}

    def rmr_wh_send_msg(self, ctx, whid, sbuf):
        self.wh_sent.append((whid, sbuf))
        return {**sbuf, "state": self.wh_state}

    def rmr_send_msg(self, ctx, sbuf):
        self.table_sent.append(sbuf)
        return {**sbuf, "state": 0}

    def message_summary(self, sbuf):
        return {"state": sbuf["state"]}

    def rmr_free_msg(self, sbuf):
        pass

    def rmr_wh_close(self, ctx, whid):
        self.closed.append(whid)


def test_result_goes_by_wormhole_to_the_proposer(kp):
    kp.PROPOSER_SRC.clear(); kp.WORMHOLES.clear()
    kp.PROPOSER_SRC["embb_throughput"] = "service-ricxapp-xapp-embb-throughput-rmr.ricxapp:4560"
    rmr = FakeRmr()
    assert kp._send_result(rmr, None, b"{}", "embb_throughput") == (
        "wormhole", "service-ricxapp-xapp-embb-throughput-rmr.ricxapp:4560", 0)
    assert rmr.opened == [b"service-ricxapp-xapp-embb-throughput-rmr.ricxapp:4560"]
    assert rmr.wh_sent[0][1]["mtype"] == kp.RDL_ACTION_RESULT and not rmr.table_sent
    kp._send_result(rmr, None, b"{}", "embb_throughput")   # reaproveita o wormhole aberto
    assert len(rmr.opened) == 1 and len(rmr.wh_sent) == 2


def test_rdl_xapp_sends_result_by_wormhole(monkeypatch):
    import types
    from src.rdl_xapp import RDLxApp
    fake = FakeRmr()
    pkg = types.ModuleType("ricxappframe")
    sub = types.ModuleType("ricxappframe.rmr")
    sub.rmr = fake
    pkg.rmr = sub
    monkeypatch.setitem(sys.modules, "ricxappframe", pkg)
    monkeypatch.setitem(sys.modules, "ricxappframe.rmr", sub)
    rdl = RDLxApp.__new__(RDLxApp)
    sent = []
    rdl.xapp = types.SimpleNamespace(_mrc=object(), rmr_send=lambda body, mtype: sent.append(mtype) or True)
    rdl._proposer_src = {"qslice": "service-ricxapp-xapp-qslice-rmr.ricxapp:4560"}
    rdl._result_wormholes = {}
    assert rdl._send_result(b"{}", "qslice") == "wormhole"
    assert fake.opened == [b"service-ricxapp-xapp-qslice-rmr.ricxapp:4560"] and not sent
    assert rdl._send_result(b"{}", "outra") == "route_table" and sent == [30001]


def test_unknown_proposer_or_failed_wormhole_falls_back_to_route_table(kp):
    kp.PROPOSER_SRC.clear(); kp.WORMHOLES.clear()
    rmr = FakeRmr()
    assert kp._send_result(rmr, None, b"{}", "desconhecida")[0] == "route_table"
    kp.PROPOSER_SRC["qslice"] = "service-ricxapp-xapp-qslice-rmr.ricxapp:4560"
    rmr = FakeRmr(wh_state=3)   # envio pelo wormhole falhou
    delivery, target, _ = kp._send_result(rmr, None, b"{}", "qslice")
    assert delivery == "route_table" and rmr.closed == [7] and target not in kp.WORMHOLES
    rmr = FakeRmr(wh_id=-1)     # não abriu o wormhole
    assert kp._send_result(rmr, None, b"{}", "qslice")[0] == "route_table"
