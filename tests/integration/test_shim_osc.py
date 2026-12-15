"""
Backend OSC do libe42_shim (docs/08 §7.1, docs/01 §B.5) com as xApps originais do FlexRIC, sem alteração.

Equivalente de ``test_shim_es_orange.py`` (backend ns-3) para o backend OSC. O teste faz o papel do Near-RT RIC do
O-RAN SC:
  - AppMgr, E2Mgr e SubMgr por HTTP, com a resposta real do E2Mgr ao nó do NORI (fixtures/e2mgr_nodeb_nori.json);
  - E2Term e RDL pelo RMR real (librmr_si por ctypes, tabela de rotas estática): envia RIC Indications (12050) e
    recebe as propostas (30000).
As Indications são codificadas por um codificador independente do FlexRIC: o E2AP v03.01 em APER escrito à mão e o
E2SM-KPM v03.00 pelo ``asn1tools`` sobre o ASN.1 do NORI (``src/e2/v3/codec.py``). No shim, quem decodifica é o
FlexRIC; o Event Trigger e a Action Definition que o shim codifica com o FlexRIC são decodificados aqui pelo
``asn1tools``. Assim os dois codificadores se conferem nos dois sentidos.

O que se verifica:
  - xSlice: subscrição pelo SubMgr na função 200 com estilo 4 (o NORI anuncia o 1 primeiro); Indication formato 3
    entregue ao callback original (grava ``flexric/trandata/KPM_UE.txt``); Indication formato 1 não entregue; o
    agente de decisão (aqui o teste, no lugar do GNNRL) grava ``slice_ctrl.bin`` e o RC Control da xApp sai como
    proposta PRB_QUOTA pelo RMR 30000, com os bytes E2SM-RC do FlexRIC; ao terminar, a subscrição é apagada.
  - ES Orange: recebe as Indications com os nomes do ns-O-RAN e registra células e vizinhas, mas não emite
    controle. Em ``add_UE`` (linha 177 de xapp_es_with_cell_util.c), ``numOfConnectedUEs`` soma 1 a cada Indication,
    e o critério "no máximo 1 UE" nunca é atendido (o mesmo defeito do backend ns-3; o original não é alterado).

Requer os executáveis de ``SHIM_BACKEND=osc bash xapps-originais/shim/build.sh``, o RMR (librmr_si) e o ASN.1 do
NORI no cache (``src/e2/v3/codec.ensure_asn1``); é pulado sem eles.
"""
from __future__ import annotations

import ctypes
import json
import os
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

BUILD = Path(os.environ.get("RDL_SHIM_OSC_BUILD", os.path.expanduser("~/xapps-originais/shim-build-osc")))
RMR_LIB = Path(os.environ.get("RMR_LIB", os.path.expanduser("~/xapps-originais/install/lib/librmr_si.so")))
FIXTURE = Path(__file__).parent / "fixtures" / "e2mgr_nodeb_nori.json"
MEID = "gnb_268_341_00000001"
KPM_RF, RC_RF = 200, 300
E2_INSTANCE = 7

pytestmark = pytest.mark.skipif(
    os.name == "nt" or not (BUILD / "xapp_xslice_osc").exists() or not RMR_LIB.exists(),
    reason="requer o backend OSC compilado e o RMR no Linux/WSL")


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


# ------------------------------------------------------------------------------------------- RIC falso (HTTP)
class FakeRic:
    """AppMgr, E2Mgr e SubMgr num servidor HTTP; a notificação do SubMgr vai ao servidor HTTP do pod."""

    def __init__(self, xapp_http_port: int):
        self.node = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.xapp_http_port = xapp_http_port
        self.calls = []
        ric = self

        class H(BaseHTTPRequestHandler):
            def _send(self, code, obj):
                body = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                ric.calls.append(("GET", self.path, None))
                if self.path == "/v1/nodeb/states":
                    self._send(200, [{"inventoryName": MEID, "globalNbId": ric.node["globalNbId"],
                                      "connectionStatus": "CONNECTED"}])
                elif self.path == f"/v1/nodeb/{MEID}":
                    self._send(200, ric.node)
                else:
                    self._send(404, {})

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n) or b"{}")
                ric.calls.append(("POST", self.path, body))
                if self.path == "/ric/v1/subscriptions":
                    xi = body["SubscriptionDetails"][0]["XappEventInstanceId"]
                    self._send(201, {"SubscriptionId": "sub-osc-1", "SubscriptionInstances": None})
                    threading.Thread(target=ric._notify, args=(xi,), daemon=True).start()
                else:
                    self._send(201, {})

            def do_DELETE(self):
                ric.calls.append(("DELETE", self.path, None))
                self._send(204, {})

            def log_message(self, *a):
                pass

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def _notify(self, xapp_event_instance: int) -> None:
        import urllib.request
        time.sleep(0.2)
        body = json.dumps({"SubscriptionId": "sub-osc-1", "SubscriptionInstances": [
            {"E2EventInstanceId": E2_INSTANCE, "ErrorCause": " ", "ErrorSource": "E2Node",
             "XappEventInstanceId": xapp_event_instance}]}).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{self.xapp_http_port}/ric/v1/subscriptions/response",
                                     data=body, method="POST", headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=5).read()

    def posts(self, path):
        return [b for m, p, b in self.calls if m == "POST" and p == path]

    def close(self):
        self.srv.shutdown()


# ------------------------------------------------------------------------------------------- E2AP + KPM (independente)
@pytest.fixture(scope="module")
def e2sm():
    from src.e2.v3 import codec
    try:
        return codec.E2smCodec(codec.ensure_asn1(download=False), download=False)
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"ASN.1 do NORI ausente no cache: {exc}")


def ue_id(n: int):
    return ("gNB-UEID", {"amf-UE-NGAP-ID": n,
                         "guami": {"pLMNIdentity": b"\x62\x38\x14", "aMFRegionID": (b"\x01", 8),
                                   "aMFSetID": (b"\x00\x40", 10), "aMFPointer": (b"\x00", 6)},
                         "ran-UEID": n.to_bytes(8, "big")})


def meas_info(names):
    return [{"measType": ("measName", nm), "labelInfoList": [{"measLabel": {"noLabel": "true"}}]} for nm in names]


def indication(e2sm, sn: int, msg: dict) -> bytes:
    from src.e2.v3 import codec as c
    hdr = e2sm.kpm_lenient.encode("E2SM-KPM-IndicationHeader", {
        "indicationHeader-formats": ("indicationHeader-Format1", {"colletStartTime": struct.pack(">II", 3_950_000_000 + sn, 0)})})
    body = e2sm.kpm_lenient.encode("E2SM-KPM-IndicationMessage", {"indicationMessage-formats": msg})
    W = c.AperWriter
    ies = [(c.IE_RIC_REQUEST_ID, c.CRIT_REJECT, c._ric_request_id(3001, E2_INSTANCE)),
           (c.IE_RAN_FUNCTION_ID, c.CRIT_REJECT, W().constrained(KPM_RF, 0, 4095).to_bytes()),
           (15, c.CRIT_REJECT, W().constrained(1, 0, 255).to_bytes()),                  # RICactionID
           (27, c.CRIT_REJECT, W().constrained(sn, 0, 65535).to_bytes()),               # RICindicationSN
           (28, c.CRIT_REJECT, W().bits(0, 1).bits(0, 1).to_bytes()),                   # RICindicationType report
           (c.IE_RIC_INDICATION_HEADER, c.CRIT_REJECT, c._octet_string(hdr)),
           (c.IE_RIC_INDICATION_MESSAGE, c.CRIT_REJECT, c._octet_string(body))]
    return c.encode_e2ap_pdu(c.PDU_INITIATING, c.PROC_RIC_INDICATION, c.CRIT_IGNORE, ies)


def fmt3_xslice(ue_vals):
    """Formato 3 com as métricas do estilo 4 do NORI que o xSlice reconhece."""
    names = ["DRB.UEThpDl", "DRB.UEThpUl", "DRB.RlcSduDelayDl", "RRU.PrbTotDl"]
    reports = [{"ueID": ue_id(u), "measReport": {
        "measData": [{"measRecord": [("real", thp), ("real", 0.0), ("real", dly), ("integer", prb)]}],
        "measInfoList": meas_info(names), "granulPeriod": 1000}} for u, thp, dly, prb in ue_vals]
    return ("indicationMessage-Format3", {"ueMeasReportList": reports})


def fmt1_node():
    return ("indicationMessage-Format1", {"measData": [{"measRecord": [("integer", 50), ("integer", 106)]}],
                                          "measInfoList": meas_info(["RRU.PrbUsedDl", "RRU.PrbAvailDl"]),
                                          "granulPeriod": 1000})


def fmt3_es(cell: int, ues):
    """Formato 3 com os nomes do agente E2 do ns-O-RAN que o ES Orange procura (SINR servidor e das vizinhas)."""
    reports = []
    for local, sinr, neigh in ues:
        names = [f"L3servingSINR3gpp_cell_{cell}_UEID_{local}", f"L3neighSINRListOf_UEID_{local}_of_Cell_{cell}"]
        neigh_rec = []
        for ncell, nsinr in neigh:
            neigh_rec += [("real", nsinr), ("integer", ncell)]
        reports.append({"ueID": ue_id(local), "measReport": {
            "measData": [{"measRecord": [("real", sinr)]}, {"measRecord": neigh_rec}],
            "measInfoList": meas_info(names), "granulPeriod": 1000}})
    return ("indicationMessage-Format3", {"ueMeasReportList": reports})


# ------------------------------------------------------------------------------------------- RMR do teste
class RmrPeer:
    """E2Term e RDL do teste: envia 12050 com MEID e recebe 30000 (rotas estáticas)."""

    def __init__(self, port: int, seed_rt: str):
        from scripts.closed_loop.ts_driver import Rmr
        self.r = Rmr(str(RMR_LIB), port, seed_rt)
        self.r.lib.rmr_str2meid.argtypes = [ctypes.c_void_p, ctypes.c_char_p]

    def send(self, mtype: int, payload: bytes, meid: str, sub_id: int) -> bool:
        L = self.r.lib
        m = L.rmr_alloc_msg(self.r.ctx, len(payload) + 64)
        m.contents.mtype, m.contents.sub_id = mtype, sub_id
        ctypes.memmove(m.contents.payload, payload, len(payload))
        m.contents.len = len(payload)
        L.rmr_str2meid(ctypes.cast(m, ctypes.c_void_p), meid.encode())
        for _ in range(100):
            m = L.rmr_send_msg(self.r.ctx, m)
            if m and m.contents.state == 0:
                L.rmr_free_msg(m)
                return True
            if not m or m.contents.state != 10:
                break
            time.sleep(0.05)
        if m:
            L.rmr_free_msg(m)
        return False

    def recv_all(self, seconds: float):
        out, t_end = [], time.time() + seconds
        while time.time() < t_end:
            msg = self.r.recv(100)
            if msg:
                out.append(msg)
        return out

    def close(self):
        self.r.close()


# ------------------------------------------------------------------------------------------- xApp no shim
def start_xapp(tmp_path, binary: str, profile: str, ric: FakeRic, http_port: int, shim_port: int, seed: str,
               extra=None):
    env = dict(os.environ, XAPP_NAME=f"test-{profile}", XAPP_HTTP_HOST="127.0.0.1", XAPP_RMR_HOST="127.0.0.1",
               RDL_SHIM_HTTP_PORT=str(http_port), RDL_SHIM_RMR_PORT=str(shim_port), RMR_SEED_RT=seed,
               RMR_RTG_SVC="-1", E2MGR_URL=ric.url, SUBMGR_URL=ric.url, APPMGR_URL=ric.url,
               RDL_SHIM_PROFILE=profile, RDL_SHIM_EVENTS=str(tmp_path / "shim_events.jsonl"),
               LD_LIBRARY_PATH=f"{RMR_LIB.parent}:{os.environ.get('LD_LIBRARY_PATH', '')}", **(extra or {}))
    log = open(tmp_path / "xapp_stdout.log", "w")
    return subprocess.Popen([str(BUILD / binary)], cwd=tmp_path, env=env, stdout=log, stderr=subprocess.STDOUT)


def events(tmp_path):
    p = tmp_path / "shim_events.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []


def wait_for(pred, timeout: float, step: float = 0.1):
    t_end = time.time() + timeout
    while time.time() < t_end:
        if pred():
            return True
        time.sleep(step)
    return False


def seed_table(tmp_path, shim_port: int, peer_port: int) -> str:
    rt = tmp_path / "rt.seed"
    rt.write_text("newrt|start\n"
                  f"rte|12050|127.0.0.1:{shim_port}\n"
                  f"rte|30001|127.0.0.1:{shim_port}\n"
                  f"rte|30000|127.0.0.1:{peer_port}\n"
                  "newrt|end\n")
    return str(rt)


def stop(proc):
    proc.send_signal(signal.SIGTERM)
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


# ------------------------------------------------------------------------------------------- testes
def test_xslice_subscribes_receives_kpm_and_proposes_prb_quota(tmp_path, e2sm):
    trandata = tmp_path / "flexric" / "trandata"
    trandata.mkdir(parents=True)
    # estado inicial do repositório do xSlice (trandata/slice_ctrl.bin no commit 87db3bd): 40, 30, 30 e marca 1
    (trandata / "slice_ctrl.bin").write_bytes(struct.pack("iiii", 40, 30, 30, 1))
    http_port, shim_port, peer_port = _free_port(), _free_port(), _free_port()
    seed = seed_table(tmp_path, shim_port, peer_port)
    ric = FakeRic(http_port)
    peer = RmrPeer(peer_port, seed)
    proc = start_xapp(tmp_path, "xapp_xslice_osc", "xslice", ric, http_port, shim_port, seed,
                      {"RDL_SHIM_DECISION_SOURCE": "TEST_SLICE_CTRL", "RDL_SHIM_PRIORITY": "60"})
    try:
        assert wait_for(lambda: ric.posts("/ric/v1/subscriptions"), 30), (tmp_path / "xapp_stdout.log").read_text()
        assert wait_for(lambda: any(e["event"] == "submgr_notification" for e in events(tmp_path)), 10)
        sub = ric.posts("/ric/v1/subscriptions")[0]
        assert sub["Meid"] == MEID and sub["RANFunctionID"] == KPM_RF
        assert ric.posts("/ric/v1/register")[0]["appName"] == "test-xslice"
        # Event Trigger e Action Definition codificados pelo FlexRIC, decodificados pelo asn1tools
        det = sub["SubscriptionDetails"][0]
        trig = e2sm.kpm_lenient.decode("E2SM-KPM-EventTriggerDefinition", bytes(det["EventTriggers"]))
        assert trig["eventDefinition-formats"][1]["reportingPeriod"] == 10           # period_ms do xSlice
        ad = e2sm.kpm_lenient.decode("E2SM-KPM-ActionDefinition",
                                     bytes(det["ActionToBeSetupList"][0]["ActionDefinition"]))
        assert ad["ric-Style-Type"] == 4 and ad["actionDefinition-formats"][0] == "actionDefinition-Format4"
        names = [m["measType"][1] for m in ad["actionDefinition-formats"][1]["subscriptionInfo"]["measInfoList"]]
        assert "DRB.UEThpDl" in names and "QosFlow.PdcpPduVolumeDL_Filter" in names   # métricas do estilo 4 do NORI

        # Indications: formato 1 (não entregue) e formato 3 (entregue ao callback original)
        assert peer.send(12050, indication(e2sm, 1, fmt1_node()), MEID, E2_INSTANCE)
        assert peer.send(12050, indication(e2sm, 2, fmt3_xslice([(17, 12345.5, 850.25, 9)])), MEID, E2_INSTANCE)
        assert wait_for(lambda: sum(e["event"] == "indication" for e in events(tmp_path)) >= 2, 10)
        inds = [e for e in events(tmp_path) if e["event"] == "indication"]
        assert [(e["kpm_format"], e["delivered"]) for e in inds] == [(1, False), (3, True)]
        assert inds[1]["n_ues"] == 1 and inds[1]["ric_instance_id"] == E2_INSTANCE
        kpm_txt = trandata / "KPM_UE.txt"
        assert wait_for(lambda: kpm_txt.exists() and "12345.50" in kpm_txt.read_text(), 5)
        # o FlexRIC copia os 8 octetos do RANUEID para o uint64 com memcpy (ordem do host, little-endian no x86):
        # o UE 17 (octetos 00..00 11) chega à xApp como 0x1100000000000000
        ran_ue = int.from_bytes((17).to_bytes(8, "big"), "little")
        assert kpm_txt.read_text().split()[:5] == [str(ran_ue), "12345.50", "0.00", "850.25", "9"]

        # o agente de decisão (GNNRL no repositório original; aqui o teste) grava a decisão com marca 0
        (trandata / "slice_ctrl.bin").write_bytes(struct.pack("iiii", 25, 40, 35, 0))
        msgs = peer.recv_all(5)
        props = [json.loads(p) for mt, p in msgs if mt == 30000]
        assert len(props) == 1, msgs
        p = props[0]
        assert (p["xapp_id"], p["parameter"], p["value"], p["node_id"]) == ("xslice", "PRB_QUOTA", 25, MEID)
        assert p["priority"] == 60 and p["decision_source"] == "TEST_SLICE_CTRL" and p["xapp_impl"] == "original"
        rc = p["e2sm_rc"]
        assert (rc["ran_function_id"], rc["style"], rc["action"]) == (RC_RF, 2, 6)
        assert bytes.fromhex(rc["header_hex"]) and bytes.fromhex(rc["message_hex"])
        # os três PRB dedicados (RAN Parameter 12) estão na árvore codificada
        assert [int(t.split("=i:")[1]) for t in rc["leaves"].split() if t.split("=")[0].endswith("/12")] == [25, 40, 35]
        assert (trandata / "slice_ctrl.bin").read_bytes() == struct.pack("iiii", 25, 40, 35, 1)   # marca devolvida
    finally:
        stop(proc)
        peer.close()
        ric.close()
    assert any(m == "DELETE" and p == "/ric/v1/subscriptions/sub-osc-1" for m, p, _ in ric.calls)
    assert ric.posts("/ric/v1/deregister")


def test_es_orange_receives_kpm_but_never_acts_due_to_counter_defect(tmp_path, e2sm):
    http_port, shim_port, peer_port = _free_port(), _free_port(), _free_port()
    seed = seed_table(tmp_path, shim_port, peer_port)
    ric = FakeRic(http_port)
    peer = RmrPeer(peer_port, seed)
    proc = start_xapp(tmp_path, "xapp_es_with_cell_util_osc", "es", ric, http_port, shim_port, seed)
    props = []
    try:
        assert wait_for(lambda: ric.posts("/ric/v1/subscriptions"), 30), (tmp_path / "xapp_stdout.log").read_text()
        ad = e2sm.kpm_lenient.decode("E2SM-KPM-ActionDefinition", bytes(
            ric.posts("/ric/v1/subscriptions")[0]["SubscriptionDetails"][0]["ActionToBeSetupList"][0]["ActionDefinition"]))
        assert ad["ric-Style-Type"] == 4
        # célula 2 com um único UE, que mede a célula 3 melhor que a 1: o caso em que o ES deveria agir.
        # O ES verifica a cada 5 s (tempo real neste backend): 12 s de Indications a cada 0,5 s.
        sn = 0
        t_end = time.time() + 12
        while time.time() < t_end:
            sn += 1
            assert peer.send(12050, indication(e2sm, sn, fmt3_es(2, [(0, 12.0, [(3, 10.0), (1, -8.0)])])), MEID,
                             E2_INSTANCE)
            props += [json.loads(p) for mt, p in peer.recv_all(0.5) if mt == 30000]
    finally:
        stop(proc)
        peer.close()
        ric.close()
    log = (tmp_path / "xapp_stdout.log").read_text(errors="replace")
    assert "Serving Cell 2 - UE 0: 12.00 dB" in log            # a Indication chegou ao código original
    assert "New neighbor cell 3 added for UE 0" in log          # e as vizinhas foram registradas
    assert "marked for shutdown" not in log                     # o contador passou de 1 na 2ª Indication
    assert props == []                                          # sem controle, sem proposta (defeito do contador)
    assert not any(e["event"] == "rc_control" for e in events(tmp_path))
    delivered = [e for e in events(tmp_path) if e["event"] == "indication" and e["delivered"]]
    assert len(delivered) >= 20
