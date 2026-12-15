#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""
AD e QP do Traffic Steering original como pod no RIC (docs/01 §B.5; papéis da decisão D3 do docs/08 §4.3).

O ric-app-ts original (pod ``xapp-ts-original``, sem alteração) precisa de três xApps vizinhas no O-RAN SC: a AD
(anomalia, 30003), a QP (predição, 30002) e o destino do controle (RC xApp por gRPC, ou REST). Este pod faz os três
papéis com o KPM real do nó E2:

- **AD (emulada, regra D3):** a cada relatório de UEs, os UEs com vazão abaixo de ``AD_THP_MBPS`` vão ao TS pelo
  30003, no formato do AD original (``ue-id``, ``measTimeStampRf``, ``Degradation``);
- **QP (emulada):** para cada UE da lista que o TS envia (``TS_UE_LIST``, 30000, pela tabela de rotas própria do
  TS), devolve pelo 30002 a vazão medida na servidora e, nas vizinhas com RSRP no KPM, a medida escalada pela
  capacidade de Shannon (a mesma estimativa do adaptador da malha fechada). Sem vizinhas no KPM, só a servidora;
- **destino do controle (REST, ``ts_control_api: rest`` do descritor original):** recebe o ``HandOff`` do TS e o
  converte em proposta ``HANDOVER`` à RDL pelo RMR 30000. O TS nunca envia RIC Control (só a RDL envia o 12040).

Rotas RMR: o 30000 do TS (``TS_UE_LIST``) vai só para este pod, pela tabela estática do TS (``RMR_SEED_RT``,
``RMR_RTG_SVC=-1``). O 30000 deste pod vai à RDL pela rota do RtMgr (só a RDL declara ``TS_UE_LIST`` como
recebida). O TS é registrado no AppMgr por este pod, sem ``TS_UE_LIST`` nos tipos enviados e com a política 20008:
o RtMgr cria só as rotas 30002/30003 para o TS e o 20010 do A1 Mediator para ele.
"""

import hashlib
import itertools
import json
import math
import os
import queue
import signal
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ENV = os.environ
NAME = ENV.get("XAPP_NAME", "xapp-ts-adqp")
TS_NAME = ENV.get("TS_XAPP_NAME", "xapp-ts-original")
VERSION = ENV.get("XAPP_VERSION", "0.1.0")
HTTP_HOST, RMR_HOST = ENV["XAPP_HTTP_HOST"], ENV["XAPP_RMR_HOST"]
TS_RMR_HOST = ENV["TS_RMR_HOST"]
HTTP_PORT, RMR_PORT, CONTROL_PORT = 8080, 4560, int(ENV.get("TS_CONTROL_PORT", "5000"))
E2MGR, SUBMGR, APPMGR = ENV["E2MGR_URL"], ENV["SUBMGR_URL"], ENV["APPMGR_URL"]
A1_URL = ENV.get("A1MEDIATOR_URL", "")
RAN_FUNCTION_ID = int(ENV.get("KPM_RAN_FUNCTION_ID", "200"))
REPORT_STYLE = int(ENV.get("KPM_REPORT_STYLE", "1"))
REPORTING_PERIOD_MS = int(ENV.get("KPM_REPORTING_PERIOD_MS", "1000"))
GRANULARITY_MS = int(ENV.get("KPM_GRANULARITY_PERIOD_MS", "1000"))
MEAS_BASE = [n for n in ENV.get("KPM_MEAS_NAMES", "").split(",") if n]
MEAS_PERM = int(ENV.get("KPM_MEAS_PERM", "14"))
AD_THP_MBPS = float(ENV.get("AD_THP_MBPS", "0.2"))
TS_PRIORITY = int(ENV.get("TS_PRIORITY", "80"))
ASN_DIR = ENV.get("ASN_DIR", "/data/asn")
EVENTS_FILE = ENV.get("EVENTS_FILE", f"/data/logs/{NAME}_events.jsonl")
APP_DIR = ENV.get("XAPP_RDL_APP_DIR", "/data/app")
SRC_COMMIT = ENV.get("XAPP_RDL_SRC_COMMIT", "")
TS_POLICY_TYPE = json.loads(ENV.get("TS_POLICY_TYPE", "{}"))

TS_UE_LIST, RDL_RESULT, TS_QOE_PREDICTION, TS_ANOMALY_UPDATE, TS_ANOMALY_ACK = 30000, 30001, 30002, 30003, 30004
RX = ["RIC_SUB_RESP", "RIC_SUB_FAILURE", "RIC_SUB_DEL_RESP", "RIC_INDICATION", "TS_QOE_PRED_REQ"]
TX = ["RIC_SUB_REQ", "RIC_SUB_DEL_REQ", "TS_UE_LIST", "TS_ANOMALY_UPDATE", "TS_QOE_PREDICTION"]
# O TS registrado sem TS_UE_LIST: o RtMgr não cria rota 30000 do TS para a RDL (o 30000 dele é da tabela estática)
TS_RX = ["TS_QOE_PREDICTION", "A1_POLICY_REQ", "TS_ANOMALY_UPDATE"]
TS_TX = ["TS_ANOMALY_ACK", "A1_POLICY_RESP"]

sys.path.insert(0, APP_DIR)
from src.e2.v3 import codec  # noqa: E402

STOP, READY = threading.Event(), threading.Event()
OUTBOX: "queue.Queue[tuple]" = queue.Queue()
_lock = threading.Lock()
os.makedirs(os.path.dirname(EVENTS_FILE), exist_ok=True)
_events = open(EVENTS_FILE, "a", encoding="utf-8")
STATS = {"anomaly_updates": 0, "ue_lists": 0, "predictions": 0, "handoffs": 0, "proposals": 0, "anomaly_acks": 0,
         "indications": {}, "results": 0}
UES = {}            # ue -> último estado (meid, cell, thp_mbps, sinr_db, rsrp_dbm)
CELL_OF_MEID = {}   # meid -> identificador numérico de célula para o TS (1, 2, ...)
MEID_OF_CELL = {}


def event(name_, **fields):
    rec = {"t_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
           "event": name_, "xapp": NAME, **fields}
    line = json.dumps(rec, ensure_ascii=False, default=str)
    with _lock:
        _events.write(line + "\n")
        _events.flush()
        print(line, flush=True)


def http(method, url, body=None, timeout=5.0):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"} if data else {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw, status = resp.read().decode("utf-8", "replace"), resp.status
    except urllib.error.HTTPError as exc:
        raw, status = exc.read().decode("utf-8", "replace"), exc.code
    except (urllib.error.URLError, OSError) as exc:
        return None, str(exc)
    try:
        return status, json.loads(raw) if raw.strip() else None
    except ValueError:
        return status, raw


def config(name, rx, tx, policies, rmr_port):
    return {"name": name, "version": VERSION, "containers": [{"name": name}],
            "messaging": {"ports": [
                {"name": "http", "container": name, "port": HTTP_PORT, "description": "http"},
                {"name": "rmr-data", "container": name, "port": rmr_port, "rxMessages": rx, "txMessages": tx,
                 "policies": policies, "description": "rmr data"},
                {"name": "rmr-route", "container": name, "port": 4561, "description": "rmr route"}]},
            "rmr": {"protPort": f"tcp:{rmr_port}", "maxSize": 65536, "numWorkers": 1, "rxMessages": rx, "txMessages": tx,
                    "policies": policies}}


def register(name, http_ep, rmr_ep, cfg):
    body = {"appName": name, "appVersion": VERSION, "configPath": "", "appInstanceName": name,
            "httpEndpoint": http_ep, "rmrEndpoint": rmr_ep, "config": json.dumps(cfg)}
    delay = 2.0
    while not STOP.is_set():
        status, resp = http("POST", f"{APPMGR}/ric/v1/register", body)
        event("appmgr_register", app=name, status=status, response=resp)
        if status and 200 <= status < 300:
            return
        STOP.wait(delay)
        delay = min(delay * 2, 30.0)


def ensure_policy_type():
    """Tipo A1 20008 do TS no A1 Mediator (a definição vem do chart; o A1-PMS o lê do mediador)."""
    if not A1_URL or not TS_POLICY_TYPE:
        return
    url = f"{A1_URL.rstrip('/')}/A1-P/v2/policytypes/{TS_POLICY_TYPE['policy_type_id']}"
    status, resp = http("GET", url)
    if status == 200:
        event("a1_policy_type", policy_type_id=TS_POLICY_TYPE["policy_type_id"], status="já registrado")
        return
    status, resp = http("PUT", url, TS_POLICY_TYPE, timeout=10)
    event("a1_policy_type", policy_type_id=TS_POLICY_TYPE["policy_type_id"], status=status, response=resp)


class Handler(BaseHTTPRequestHandler):
    def _reply(self, code, body=b"{}"):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/ric/v1/health/alive":
            self._reply(200)
        elif self.path == "/ric/v1/health/ready":
            self._reply(200 if READY.is_set() else 503)
        elif self.path == "/status":
            with _lock:
                body = json.dumps({"stats": STATS, "ues": UES, "cells": CELL_OF_MEID}, default=str).encode()
            self._reply(200, body)
        else:
            self._reply(404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length).decode("utf-8", "replace") if length else ""
        try:
            body = json.loads(raw) if raw else None
        except ValueError:
            body = raw
        if self.server.server_address[1] == CONTROL_PORT:
            on_handoff(body)
            self._reply(200, b'{"status": "accepted"}')
            return
        event("submgr_notification", path=self.path, body=body)
        self._reply(200)

    def log_message(self, *args):
        pass


def on_handoff(post):
    """HandOff do TS original (REST) -> proposta HANDOVER do UE à RDL (30000)."""
    with _lock:
        STATS["handoffs"] += 1
    try:
        src, dst, ue = int(post["fromCell"]), int(post["toCell"]), str(post["ue"])
    except (KeyError, ValueError, TypeError):
        event("handoff_invalido", body=post)
        return
    meid = MEID_OF_CELL.get(src)
    if meid is None or dst not in MEID_OF_CELL:
        event("handoff_celula_desconhecida", body=post, cells=CELL_OF_MEID)
        return
    prop = {"xapp_id": "traffic_steering", "xapp_impl": "original", "node_id": meid, "parameter": "HANDOVER",
            "value": float(dst - 1), "priority": TS_PRIORITY, "ue": ue, "target_node": MEID_OF_CELL[dst]}
    event("handoff", body=post, proposal=prop)
    OUTBOX.put((TS_UE_LIST, prop))


def _cap(sinr_db):
    return math.log2(1.0 + 10 ** (sinr_db / 10.0))


def prediction(uid):
    """QP emulada: vazão medida na servidora (primeira célula, regra do TS) e escalada por Shannon nas vizinhas."""
    u = UES[uid]
    serv = str(u["cell"])
    thp_kbps = max(1, int(round(float(u.get("thp_mbps") or 0.0) * 1000)))
    cells = {serv: [thp_kbps, 0]}
    rsrp, sinr = u.get("rsrp_dbm") or {}, u.get("sinr_db")
    if sinr is not None and serv in rsrp:
        base = _cap(float(sinr))
        for c, r in rsrp.items():
            if c != serv and base > 0:
                cells[c] = [max(0, int(round(thp_kbps * _cap(float(sinr) + r - rsrp[serv]) / base))), 0]
    return {uid: cells}


E2SM = None


def on_indication(meid, sub_id, payload, sha):
    with _lock:
        key = f"{meid}|{sub_id}"
        STATS["indications"][key] = STATS["indications"].get(key, 0) + 1
    try:
        pdu = codec.decode_e2ap_pdu(payload)
        kpm = E2SM.kpm_decode_indication(pdu["indication_header"], pdu["indication_message"])
    except Exception as exc:  # noqa: BLE001
        event("kpm_decode_error", meid=meid, sha256=sha, detail=f"{type(exc).__name__}: {exc}")
        return
    if meid not in CELL_OF_MEID:
        CELL_OF_MEID[meid] = len(CELL_OF_MEID) + 1
        MEID_OF_CELL[CELL_OF_MEID[meid]] = meid
    if kpm["format"] != 3:
        return
    anomalous = []
    for ue in kpm.get("ues") or []:
        m = ue.get("measurements") or {}
        uid = str(ue.get("ue_id"))
        thp = m.get("DRB.UEThpDl")
        state = {"meid": meid, "cell": CELL_OF_MEID[meid], "thp_mbps": None if thp is None else float(thp) / 1000.0,
                 "sinr_db": None, "rsrp_dbm": {}}    # o KPM do NORI não traz SINR em dB nem RSRP das vizinhas
        UES[uid] = state
        if state["thp_mbps"] is not None and state["thp_mbps"] < AD_THP_MBPS:
            anomalous.append(uid)
    event("kpm", meid=meid, sub_id=sub_id, sha256=sha, ues=len(kpm.get("ues") or []), anomalous=anomalous)
    if anomalous:
        ad = [{"du-id": 1010, "ue-id": uid, "measTimeStampRf": int(time.time() * 1000), "Degradation": "DRB.UEThpDl"}
              for uid in anomalous]
        OUTBOX.put((TS_ANOMALY_UPDATE, ad))


def _send(rmr, ctx, mtype, body):
    sbuf = rmr.rmr_alloc_msg(ctx, len(body), payload=body, gen_transaction_id=True, mtype=mtype)
    state = None
    for _ in range(10):
        sbuf = rmr.rmr_send_msg(ctx, sbuf)
        state = sbuf.contents.state
        if state != rmr.RMR_ERR_RETRY:
            break
        time.sleep(0.05)
    rmr.rmr_free_msg(sbuf)
    return state


def rmr_loop():
    from ricxappframe.rmr import rmr
    ctx = rmr.rmr_init(str(RMR_PORT).encode(), rmr.RMR_MAX_RCV_BYTES, 0x00)
    for _ in range(60):
        if rmr.rmr_ready(ctx) or STOP.is_set():
            break
        time.sleep(1)
    event("rmr_ready", ready=bool(rmr.rmr_ready(ctx)), port=RMR_PORT)
    READY.set()
    mbuf = rmr.rmr_alloc_msg(ctx, 4096)
    counters = {TS_ANOMALY_UPDATE: "anomaly_updates", TS_QOE_PREDICTION: "predictions", TS_UE_LIST: "proposals"}
    while not STOP.is_set():
        while not OUTBOX.empty():
            mtype, msg = OUTBOX.get_nowait()
            body = json.dumps(msg).encode("utf-8")
            state = _send(rmr, ctx, mtype, body)
            with _lock:
                STATS[counters[mtype]] += 1
            event("rmr_sent", mtype=mtype, rmr_ok=state == rmr.RMR_OK, rmr_state=state,
                  sha256=hashlib.sha256(body).hexdigest(), body=msg)
        mbuf = rmr.rmr_torcv_msg(ctx, mbuf, 100)
        if not mbuf:
            mbuf = rmr.rmr_alloc_msg(ctx, 4096)
            continue
        s = rmr.message_summary(mbuf)
        if s[rmr.RMR_MS_MSG_STATE] != rmr.RMR_OK:
            continue
        payload, mtype, sub_id = s[rmr.RMR_MS_PAYLOAD] or b"", s[rmr.RMR_MS_MSG_TYPE], s[rmr.RMR_MS_SUB_ID]
        meid = s[rmr.RMR_MS_MEID]
        meid = meid.decode("utf-8", "replace") if isinstance(meid, bytes) else meid
        source = s[rmr.RMR_MS_MSG_SOURCE]
        if mtype == 12050 and meid:
            on_indication(meid, sub_id, payload, hashlib.sha256(payload).hexdigest())
        elif mtype == TS_UE_LIST:
            # lista de UEs do TS original (só chega aqui pela tabela estática do TS): QP responde por UE
            with _lock:
                STATS["ue_lists"] += 1
            try:
                ues = json.loads(payload.decode("utf-8")).get("UEPredictionSet", [])
            except (UnicodeDecodeError, ValueError, AttributeError):
                ues = []
            event("ts_ue_list", source=source, ues=ues)
            for uid in ues:
                if str(uid) in UES:
                    OUTBOX.put((TS_QOE_PREDICTION, prediction(str(uid))))
        elif mtype == TS_ANOMALY_ACK:
            with _lock:
                STATS["anomaly_acks"] += 1
            event("ts_anomaly_ack", source=source, body=payload.decode("utf-8", "replace")[:300])
        elif mtype == RDL_RESULT:
            try:
                result = json.loads(payload.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                result = {}
            if result.get("xapp_id") == "traffic_steering":
                with _lock:
                    STATS["results"] += 1
                event("result", **{k: result.get(k) for k in ("action_id", "parameter", "reason")})
        elif mtype in (12041, 12042):
            # rota 12041/12042 com subid -1 do RtMgr 0.9.6 (docs/01 §B.6): é da RDL; repassa os bytes pelo 30000
            sha = hashlib.sha256(payload).hexdigest()
            OUTBOX.put((TS_UE_LIST, {"relay_control_outcome": {"mtype": mtype, "meid": meid, "payload_hex": payload.hex(),
                                                                "sha256": sha, "relayed_by": NAME}}))
            event("control_outcome_misrouted", mtype=mtype, meid=meid, sub_id=sub_id, sha256=sha)
        else:
            event("rmr_message", mtype=mtype, sub_id=sub_id, length=len(payload), meid=meid, source=source)
    rmr.rmr_close(ctx)


def subscribe(meid, trigger, action):
    body = {"SubscriptionId": "", "ClientEndpoint": {"Host": HTTP_HOST, "HTTPPort": HTTP_PORT, "RMRPort": RMR_PORT},
            "Meid": meid, "RANFunctionID": RAN_FUNCTION_ID,
            "SubscriptionDetails": [{"XappEventInstanceId": 1, "EventTriggers": list(trigger),
                                     "ActionToBeSetupList": [{"ActionID": 1, "ActionType": "report",
                                                              "ActionDefinition": list(action),
                                                              "SubsequentAction": {"SubsequentActionType": "continue",
                                                                                   "TimeToWait": "zero"}}]}]}
    status, resp = http("POST", f"{SUBMGR}/ric/v1/subscriptions", body, timeout=10)
    event("subscription_request", meid=meid, status=status, response=resp)
    return resp.get("SubscriptionId") if status and 200 <= status < 300 and isinstance(resp, dict) else None


def main():
    global E2SM
    signal.signal(signal.SIGTERM, lambda *_: STOP.set())
    perms = list(itertools.permutations(MEAS_BASE))
    meas = list(perms[MEAS_PERM])
    event("start", ts=TS_NAME, ts_rmr=TS_RMR_HOST, src_commit=SRC_COMMIT, meas_perm=MEAS_PERM, ad_thp_mbps=AD_THP_MBPS)
    for port in (HTTP_PORT, CONTROL_PORT):
        threading.Thread(target=ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever, daemon=True).start()
    E2SM = codec.E2smCodec(ASN_DIR, download=False)
    trigger = E2SM.kpm_event_trigger(REPORTING_PERIOD_MS)
    action = E2SM.kpm_action_definition(meas, GRANULARITY_MS, REPORT_STYLE)

    def guard():
        try:
            rmr_loop()
        except Exception as exc:  # noqa: BLE001
            event("rmr_error", detail=f"{type(exc).__name__}: {exc}")
            STOP.set()
    threading.Thread(target=guard, daemon=True).start()
    ensure_policy_type()
    register(NAME, f"{HTTP_HOST}:{HTTP_PORT}", f"{RMR_HOST}:{RMR_PORT}", config(NAME, RX, TX, [], RMR_PORT))
    register(TS_NAME, f"{HTTP_HOST}:{HTTP_PORT}", f"{TS_RMR_HOST}:4560",
             config(TS_NAME, TS_RX, TS_TX, [int(TS_POLICY_TYPE.get("policy_type_id", 20008))], 4560))
    subs, seen = {}, {}
    while not STOP.is_set():
        code, nodes = http("GET", f"{E2MGR}/v1/nodeb/states")
        if code == 200 and isinstance(nodes, list):
            for node in nodes:
                meid, state = node.get("inventoryName"), node.get("connectionStatus")
                if not meid:
                    continue
                if seen.get(meid) != state:
                    event("e2_node_status", meid=meid, status=state)
                    seen[meid] = state
                if state == "CONNECTED" and meid not in subs:
                    sub = subscribe(meid, trigger, action)
                    if sub:
                        subs[meid] = sub
                elif state != "CONNECTED" and meid in subs:
                    status, _ = http("DELETE", f"{SUBMGR}/ric/v1/subscriptions/{subs.pop(meid)}", timeout=10)
                    event("subscription_delete", meid=meid, status=status)
                    UES.clear()
        STOP.wait(1)
    for meid, sub in subs.items():
        http("DELETE", f"{SUBMGR}/ric/v1/subscriptions/{sub}", timeout=10)
    for name in (NAME, TS_NAME):
        http("POST", f"{APPMGR}/ric/v1/deregister", {"appName": name, "appInstanceName": name})
    event("stop")
    return 0


if __name__ == "__main__":
    sys.exit(main())
