#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""
Uma xApp proponente por pod no Near-RT RIC (docs/01 §B.5, etapa 5): GreenRAN (RANSlicer e EnergySaver) e as
derivadas de docs/08 (embb_throughput, qSlice, CCO, escalonador por UE, MRO, Load Balancer e as demais), sem
alteração na regra de decisão, lendo o KPM real do nó E2 pelo RIC.

Fluxo:
  1. registra o pod no AppMgr com os tipos de mensagem e as políticas A1 da xApp; o RtMgr cria as rotas
     (RIC_INDICATION da própria subscrição para cá, 30000 daqui para a RDL, 30001 da RDL para cá e, com
     tipo A1, 20010 do A1 Mediator para cá);
  2. a cada nó E2 CONNECTED no E2Mgr, faz uma subscrição KPM própria no SubMgr. A Action Definition usa uma
     permutação própria das métricas (``KPM_MEAS_PERM``): com Action Definitions diferentes, o SubMgr não funde
     as subscrições e cada xApp recebe as Indications pelo próprio ``ricInstanceID`` (subid RMR);
  3. cada Indication (E2AP + E2SM-KPM v3) vira amostra da célula; depois da Indication de UEs, a xApp decide e as
     propostas vão à RDL pelo RMR 30000;
  4. ``RDL_ACTION_RESULT`` (30001) com a recusa volta à xApp (``on_result``);
  5. a política A1 do tipo da xApp (21000 na RANSlicer, 21001 na EnergySaver) chega pelo 20010 e é respondida
     pelo 20011; na partida, o 20012 pede as instâncias já existentes.

No RtMgr 0.9.6, 30000 e 30001 têm os nomes TS_UE_LIST e TS_QOE_PRED_REQ (colisão do docs/08 §4.3): as xApps
declaram esses nomes só para o RtMgr criar as rotas. O TS original não declara o TS_UE_LIST (docs/01 §B.5).
Cada evento vai para stdout e para EVENTS_FILE (JSON Lines).
"""

import hashlib
import importlib
import itertools
import json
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
NAME = ENV["XAPP_NAME"]
KIND = ENV["XAPP_KIND"]
VERSION = ENV.get("XAPP_VERSION", "0.1.0")
HTTP_HOST, RMR_HOST = ENV["XAPP_HTTP_HOST"], ENV["XAPP_RMR_HOST"]
HTTP_PORT, RMR_PORT = 8080, 4560
E2MGR, SUBMGR, APPMGR = ENV["E2MGR_URL"], ENV["SUBMGR_URL"], ENV["APPMGR_URL"]
RAN_FUNCTION_ID = int(ENV.get("KPM_RAN_FUNCTION_ID", "200"))
REPORT_STYLE = int(ENV.get("KPM_REPORT_STYLE", "1"))
REPORTING_PERIOD_MS = int(ENV.get("KPM_REPORTING_PERIOD_MS", "1000"))
GRANULARITY_MS = int(ENV.get("KPM_GRANULARITY_PERIOD_MS", "1000"))
MEAS_BASE = [n for n in ENV.get("KPM_MEAS_NAMES", "").split(",") if n]
MEAS_PERM = int(ENV.get("KPM_MEAS_PERM", "1"))
ASN_DIR = ENV.get("ASN_DIR", "/data/asn")
EVENTS_FILE = ENV.get("EVENTS_FILE", f"/data/logs/{NAME}_events.jsonl")
APP_DIR = ENV.get("XAPP_RDL_APP_DIR", "/data/app")
SRC_COMMIT = ENV.get("XAPP_RDL_SRC_COMMIT", "")
A1_TYPES = [t for t in ENV.get("A1_POLICY_TYPES", "").split(",") if t]
XAPP_ID = ENV.get("XAPP_ID", "")                        # variante: outro id e outros parâmetros para a mesma classe
XAPP_PARAMS = json.loads(ENV.get("XAPP_PARAMS", "") or "{}")
PROPOSAL, RESULT = 30000, 30001
A1_REQ, A1_RESP, A1_QUERY = 20010, 20011, 20012

# xapp_kind -> (módulo, classe); todas com a interface GreenRanXApp (observe_kpm, step, on_result, handle_a1)
CLASSES = {
    "ranslicer": ("src.greenran.ranslicer_greenran", "RanSlicer"),
    "energysaver": ("src.greenran.energysaver_greenran", "EnergySaver"),
    "embb_throughput": ("src.xapps.proprias", "EmbbThroughput"),
    "qslice": ("src.xapps.proprias", "QSlice"),
    "cco": ("src.xapps.proprias", "CoverageCapacityOptimizer"),
    "ue_scheduler": ("src.xapps.proprias", "UeFairnessScheduler"),
    "mro": ("src.xapps.proprias", "MobilityRobustnessOptimizer"),
    "a3_probe": ("src.xapps.proprias", "A3Probe"),
    "load_balancer": ("src.xapps.proprias", "LoadBalancer"),
    "beamformer": ("src.xapps.proprias", "Beamformer"),
    "isac_radar": ("src.xapps.proprias", "IsacRadar"),
    "energy_saving": ("src.xapps.derivadas", "EnergySavingDerivada"),
    "traffic_steering_derivada": ("src.xapps.derivadas", "TrafficSteeringDerivada"),
    "rogue_xapp": ("src.xapps.derivadas", "RogueDerivada"),
}
RX = ["RIC_SUB_RESP", "RIC_SUB_FAILURE", "RIC_SUB_DEL_RESP", "RIC_INDICATION", "TS_QOE_PRED_REQ"] \
    + (["A1_POLICY_REQ"] if A1_TYPES else [])
TX = ["RIC_SUB_REQ", "RIC_SUB_DEL_REQ", "TS_UE_LIST"] + (["A1_POLICY_RESP", "A1_POLICY_QUERY"] if A1_TYPES else [])
POLICIES = [int(t) for t in A1_TYPES]


def meas_names():
    """Permutação ``MEAS_PERM`` das métricas (0 = ordem da RDL). Garante Action Definition própria por xApp."""
    perms = list(itertools.permutations(MEAS_BASE))
    if not 0 < MEAS_PERM < len(perms):
        raise SystemExit(f"KPM_MEAS_PERM={MEAS_PERM} fora de 1..{len(perms) - 1} (0 é a ordem da RDL)")
    return list(perms[MEAS_PERM])


MEAS_NAMES = meas_names()
# Decisão por janela (kpm-probe com rc.decision: window): a xApp decide no tempo simulado do KPM e avisa, depois das
# propostas, que terminou a janela daquele nó; a RDL só decide com o aviso de todas as xApps esperadas.
WINDOW_MARKS = os.environ.get("XAPP_WINDOW_MARKS", "false").lower() == "true"
RAN_NOW = [0.0]
HOUR = os.environ.get("XAPP_HOUR", "")                       # hora do dia fixa (EnergySaver), como na malha nativa
NEIGHBORS = json.loads(os.environ.get("XAPP_NEIGHBORS", "") or "{}")     # {"gnb_0": ["gnb_1"], ...}
UE_GRACE_S = float(os.environ.get("XAPP_UE_GRACE_S", "0.3"))
NODES = set()            # nós com subscrição desta xApp: a janela fecha com o KPM de todos eles
RESET = threading.Event()   # um nó saiu: o laço RMR descarta as janelas em aberto

sys.path.insert(0, APP_DIR)
from src.e2.v3 import codec  # noqa: E402
ASSEMBLER, RAN_REPO = None, None
if WINDOW_MARKS:
    from src.closed_loop.ric_windows import WindowAssembler  # noqa: E402
    from src.closed_loop.ric_xapps import RanState, samples_from_nori  # noqa: E402
    ASSEMBLER = WindowAssembler(UE_GRACE_S)

STOP, READY = threading.Event(), threading.Event()
OUTBOX: "queue.Queue[dict]" = queue.Queue()
_lock = threading.Lock()
os.makedirs(os.path.dirname(EVENTS_FILE), exist_ok=True)
_events = open(EVENTS_FILE, "a", encoding="utf-8")
T0 = time.monotonic()
STATS = {"indications": {}, "proposals_sent": 0, "proposals_failed": 0, "results": 0, "a1_policies": 0,
         "subscriptions": {}}


def event(name_: str, **fields) -> None:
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


APP = None


def status_view():
    with _lock:
        stats = json.loads(json.dumps(STATS, default=str))
    app = APP
    return {"name": NAME, "kind": KIND, "src_commit": SRC_COMMIT, "meas_names": MEAS_NAMES, "a1_types": A1_TYPES,
            "stats": stats, "xapp": app.status() if app is not None else None}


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
        elif self.path.startswith("/ric/v1/config"):
            self._reply(200, json.dumps([xapp_config()]).encode())
        elif self.path == "/status":
            self._reply(200, json.dumps(status_view(), default=str).encode())
        else:
            self._reply(404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length).decode("utf-8", "replace") if length else ""
        try:
            body = json.loads(raw) if raw else None
        except ValueError:
            body = raw
        event("submgr_notification", path=self.path, body=body)
        self._reply(200)

    def log_message(self, *args):
        pass


def xapp_config():
    return {"name": NAME, "version": VERSION, "containers": [{"name": NAME}],
            "messaging": {"ports": [
                {"name": "http", "container": NAME, "port": HTTP_PORT, "description": "http"},
                {"name": "rmr-data", "container": NAME, "port": RMR_PORT, "rxMessages": RX, "txMessages": TX,
                 "policies": POLICIES, "description": "rmr data"},
                {"name": "rmr-route", "container": NAME, "port": 4561, "description": "rmr route"}]},
            "rmr": {"protPort": f"tcp:{RMR_PORT}", "maxSize": 65536, "numWorkers": 1, "rxMessages": RX, "txMessages": TX,
                    "policies": POLICIES}}


def register():
    body = {"appName": NAME, "appVersion": VERSION, "configPath": "", "appInstanceName": NAME,
            "httpEndpoint": f"{HTTP_HOST}:{HTTP_PORT}", "rmrEndpoint": f"{RMR_HOST}:{RMR_PORT}",
            "config": json.dumps(xapp_config())}
    delay = 2.0
    while not STOP.is_set():
        status, resp = http("POST", f"{APPMGR}/ric/v1/register", body)
        event("appmgr_register", status=status, response=resp)
        if status and 200 <= status < 300:
            return
        STOP.wait(delay)
        delay = min(delay * 2, 30.0)


def deregister():
    status, resp = http("POST", f"{APPMGR}/ric/v1/deregister", {"appName": NAME, "appInstanceName": NAME})
    event("appmgr_deregister", status=status, response=resp)


class QueueTransport:
    """Transporte da xApp no pod: a proposta entra na fila e a thread RMR a envia (30000)."""

    def __init__(self, xapp_id):
        self.xapp_id, self.on_result = xapp_id, None

    def send(self, proposal):
        OUTBOX.put(dict(proposal, xapp_id=proposal.get("xapp_id", self.xapp_id)))
        return True

    def start(self):
        return "rmr-pod"

    def stop(self):
        pass

    def stats(self):
        return {"queued": OUTBOX.qsize()}


def build_app():
    """Instância nova da xApp (no início e a cada nova conexão do nó E2: sem estado da execução anterior).
    As políticas A1 já recebidas passam para a instância nova."""
    global APP
    module, cls = CLASSES[KIND]
    klass = getattr(importlib.import_module(module), cls)
    if XAPP_ID:
        errados = sorted(set(XAPP_PARAMS) - set(klass.DEFAULTS))
        if errados:
            raise SystemExit(f"XAPP_PARAMS fora dos parâmetros de {cls}: {errados}")
        klass = type(cls, (klass,), {"XAPP_ID": XAPP_ID, "DEFAULTS": {**klass.DEFAULTS, **XAPP_PARAMS}})
    extra = {}
    if KIND in ("energysaver", "load_balancer") and NEIGHBORS:
        extra["neighbors"] = NEIGHBORS
    if KIND == "energysaver" and HOUR:
        extra["hour_of"] = lambda t: int(HOUR)
    app = klass(**extra, transport=QueueTransport(klass.XAPP_ID), clock=(lambda: RAN_NOW[0]) if WINDOW_MARKS else (lambda: time.monotonic() - T0))
    if APP is not None:
        for key, body in APP.a1.active_policies.items():
            type_id, _, instance_id = key.partition(":")
            app.a1.put_policy(type_id, instance_id, body)
    APP = app
    event("xapp", kind=KIND, cls=cls, xapp_id=app.XAPP_ID, src_commit=SRC_COMMIT, a1_types=A1_TYPES,
          policy=app.policy())


E2SM = None


def kpm_subscription():
    global E2SM
    E2SM = codec.E2smCodec(ASN_DIR, download=False)
    trigger = E2SM.kpm_event_trigger(REPORTING_PERIOD_MS)
    action = E2SM.kpm_action_definition(MEAS_NAMES, GRANULARITY_MS, REPORT_STYLE)
    event("kpm_encoded", meas_names=MEAS_NAMES, meas_perm=MEAS_PERM, action_definition_sha256=hashlib.sha256(action).hexdigest())
    return trigger, action


_instance = [0]


def subscribe(meid, trigger, action):
    _instance[0] += 1
    body = {"SubscriptionId": "", "ClientEndpoint": {"Host": HTTP_HOST, "HTTPPort": HTTP_PORT, "RMRPort": RMR_PORT},
            "Meid": meid, "RANFunctionID": RAN_FUNCTION_ID,
            "SubscriptionDetails": [{"XappEventInstanceId": _instance[0], "EventTriggers": list(trigger),
                                     "ActionToBeSetupList": [{"ActionID": 1, "ActionType": "report",
                                                              "ActionDefinition": list(action),
                                                              "SubsequentAction": {"SubsequentActionType": "continue",
                                                                                   "TimeToWait": "zero"}}]}]}
    status, resp = http("POST", f"{SUBMGR}/ric/v1/subscriptions", body, timeout=10)
    event("subscription_request", meid=meid, status=status, response=resp)
    sub = resp.get("SubscriptionId") if status and 200 <= status < 300 and isinstance(resp, dict) else None
    if sub:
        with _lock:
            STATS["subscriptions"][meid] = sub
    return sub


def unsubscribe(sub_id, meid):
    status, _ = http("DELETE", f"{SUBMGR}/ric/v1/subscriptions/{sub_id}", timeout=10)
    event("subscription_delete", meid=meid, subscription_id=sub_id, status=status)
    with _lock:
        STATS["subscriptions"].pop(meid, None)


def on_indication(meid, sub_id, payload, sha):
    with _lock:
        key = f"{meid}|{sub_id}"
        STATS["indications"][key] = STATS["indications"].get(key, 0) + 1
    try:
        pdu = codec.decode_e2ap_pdu(payload)
        kpm = E2SM.kpm_decode_indication(pdu["indication_header"], pdu["indication_message"])
    except Exception as exc:  # noqa: BLE001
        event("kpm_decode_error", meid=meid, sub_id=sub_id, sha256=sha, detail=f"{type(exc).__name__}: {exc}")
        return
    report = {"node": kpm["node"]} if kpm["format"] == 1 else {"ues": kpm.get("ues") or []}
    event("kpm", meid=meid, sub_id=sub_id, format=kpm["format"], sha256=sha, n_ues=len(report.get("ues", [])) or None)
    if ASSEMBLER is not None:
        kind = "node" if kpm["format"] == 1 else "ues"
        if not ASSEMBLER.add_kpm(meid, kpm["collect_start_raw"], kind, report[kind], sha, time.monotonic()):
            event("kpm_outside_window", meid=meid, t_ms=kpm["collect_start_raw"], last_closed_ms=ASSEMBLER.last_closed)
        return
    app = APP
    sample = app.observe_kpm(meid, report)
    if kpm["format"] != 1:      # depois da Indication de UEs: amostra da célula completa, a xApp decide
        props = app.step(now=time.monotonic() - T0)
        event("decision", meid=meid, load_pct=sample.load_pct, proposals=len(props),
              slices={k: {"ues": v.ues, "thp_mbps": v.thp_mbps, "delay_ms": v.delay_ms} for k, v in sample.slices.items()})


def ran_state():
    """Estado em vigor das células, que a RDL grava no SDL a cada ACK."""
    global RAN_REPO
    if RAN_REPO is None:
        from src.infrastructure.sdl_repository import SdlRepository
        RAN_REPO = SdlRepository(namespace=RanState.NAMESPACE)
    return RAN_REPO.load_ran_state()


def window_tick():
    """Uma decisão por janela, com as amostras de todas as células, como na malha nativa. Depois das propostas, o aviso
    de cada nó (mesma fila: a RDL recebe as propostas antes)."""
    if RESET.is_set():
        RESET.clear()
        ASSEMBLER.reset()
    if not ASSEMBLER.pending:
        return
    t_ms = ASSEMBLER.ready(set(NODES), time.monotonic())
    if t_ms is None:
        return
    closed = ASSEMBLER.close(t_ms)
    app, RAN_NOW[0] = APP, t_ms / 1000.0
    cells = ran_state()
    samples = samples_from_nori(closed["kpm"], RAN_NOW[0], cells)
    for sample in samples.values():
        app.observe(sample)
    props = app.step(now=RAN_NOW[0])
    for meid in sorted(closed["kpm"]):
        OUTBOX.put({"window_done": {"xapp_id": app.XAPP_ID, "meid": meid, "t_ms": t_ms}})
    event("decision", t_ms=t_ms, proposals=len(props), skipped_windows=closed["skipped"], ran_state=cells,
          cells={n: {"load_pct": s.load_pct, "ues": len(s.ues)} for n, s in samples.items()})


def on_result(payload):
    try:
        result = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        event("result_decode_error", length=len(payload))
        return
    app = APP
    mine = result.get("xapp_id") == app.XAPP_ID
    event("result", mine=mine, **{k: result.get(k) for k in ("xapp_id", "action_id", "parameter", "reason")})
    if mine:
        with _lock:
            STATS["results"] += 1
        app.on_result(result)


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
    if A1_TYPES:
        def query_a1():
            STOP.wait(15)        # as rotas do 20012 chegam alguns segundos depois do registro
            for t in A1_TYPES:
                body = json.dumps({"policy_type_id": int(t)}).encode("utf-8")
                OUTBOX.put({"_raw": True, "mtype": A1_QUERY, "body": body.decode()})
        threading.Thread(target=query_a1, daemon=True).start()
    mbuf = rmr.rmr_alloc_msg(ctx, 4096)
    while not STOP.is_set():
        while not OUTBOX.empty():
            p = OUTBOX.get_nowait()
            if p.get("_raw"):
                state = _send(rmr, ctx, p["mtype"], p["body"].encode("utf-8"))
                event("rmr_sent", mtype=p["mtype"], rmr_ok=state == rmr.RMR_OK, rmr_state=state, body=p["body"][:300])
                continue
            body = json.dumps(p).encode("utf-8")
            state = _send(rmr, ctx, PROPOSAL, body)
            if "relay_control_outcome" in p:
                event("control_outcome_relayed", rmr_ok=state == rmr.RMR_OK, rmr_state=state,
                      mtype=p["relay_control_outcome"]["mtype"], sha256=p["relay_control_outcome"]["sha256"])
                continue
            if "window_done" in p:
                event("window_done", rmr_ok=state == rmr.RMR_OK, rmr_state=state, **p["window_done"])
                continue
            with _lock:
                STATS["proposals_sent" if state == rmr.RMR_OK else "proposals_failed"] += 1
            event("proposal", rmr_ok=state == rmr.RMR_OK, rmr_state=state, sha256=hashlib.sha256(body).hexdigest(),
                  **{k: p.get(k) for k in ("xapp_id", "node_id", "parameter", "value", "priority")})
        if ASSEMBLER is not None:
            window_tick()
            if not OUTBOX.empty():
                continue
        mbuf = rmr.rmr_torcv_msg(ctx, mbuf, 10 if ASSEMBLER is not None and ASSEMBLER.pending else 100)
        if not mbuf:
            mbuf = rmr.rmr_alloc_msg(ctx, 4096)
            continue
        s = rmr.message_summary(mbuf)
        if s[rmr.RMR_MS_MSG_STATE] != rmr.RMR_OK:
            continue
        payload, mtype, sub_id = s[rmr.RMR_MS_PAYLOAD] or b"", s[rmr.RMR_MS_MSG_TYPE], s[rmr.RMR_MS_SUB_ID]
        meid = s[rmr.RMR_MS_MEID]
        meid = meid.decode("utf-8", "replace") if isinstance(meid, bytes) else meid
        if mtype == 12050 and meid:
            on_indication(meid, sub_id, payload, hashlib.sha256(payload).hexdigest())
        elif mtype == RESULT:
            on_result(payload)
        elif mtype == A1_REQ and A1_TYPES:
            response = APP.handle_a1(payload)
            body = json.dumps(response).encode("utf-8")
            state = _send(rmr, ctx, A1_RESP, body)
            with _lock:
                STATS["a1_policies"] += 1
            event("a1_policy", status=response.get("status"), policy_type_id=response.get("policy_type_id"),
                  policy_instance_id=response.get("policy_instance_id"), response_rmr_state=state,
                  request=payload.decode("utf-8", "replace")[:500], policy=APP.policy())
        elif mtype in (12041, 12042):
            # O RtMgr 0.9.6 cria rotas 12041/12042 com subid -1 para todas as xApps (docs/01 §B.6): o que cai aqui é da
            # RDL. Repassa os bytes originais pelo 30000 (o sha256 continua casando com o PCAP).
            sha = hashlib.sha256(payload).hexdigest()
            OUTBOX.put({"relay_control_outcome": {"mtype": mtype, "meid": meid, "payload_hex": payload.hex(),
                                                   "sha256": sha, "relayed_by": NAME}})
            event("control_outcome_misrouted", mtype=mtype, meid=meid, sub_id=sub_id, sha256=sha, length=len(payload))
        else:
            event("rmr_message", mtype=mtype, sub_id=sub_id, length=len(payload), meid=meid)
    rmr.rmr_close(ctx)


def main():
    signal.signal(signal.SIGTERM, lambda *_: STOP.set())
    event("start", kind=KIND, src_commit=SRC_COMMIT, ran_function_id=RAN_FUNCTION_ID, rx=RX, tx=TX, policies=POLICIES)
    build_app()
    threading.Thread(target=ThreadingHTTPServer(("0.0.0.0", HTTP_PORT), Handler).serve_forever, daemon=True).start()
    trigger, action = kpm_subscription()

    def guard():
        try:
            rmr_loop()
        except Exception as exc:  # noqa: BLE001
            event("rmr_error", detail=f"{type(exc).__name__}: {exc}")
            STOP.set()
    threading.Thread(target=guard, daemon=True).start()
    register()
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
                        NODES.add(meid)
                elif state != "CONNECTED" and meid in subs:
                    unsubscribe(subs.pop(meid), meid)
                    NODES.discard(meid)
                    RESET.set()
                    build_app()      # nova execução: xApp sem estado da anterior
        STOP.wait(1)
    for meid, sub in subs.items():
        unsubscribe(sub, meid)
    deregister()
    event("stop")
    return 0


if __name__ == "__main__":
    sys.exit(main())
