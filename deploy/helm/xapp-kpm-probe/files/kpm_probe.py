#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""
xApp kpm-probe — assina E2SM-KPM v3.00 e envia RIC Control E2SM-RC v3.01 (Near-RT RIC Release I).

Fluxo:
  1. registra a xApp no AppMgr (o RtMgr passa a conhecer o endpoint RMR);
  2. acompanha os nós E2 no E2Mgr; a cada nó que fica CONNECTED, envia ao SubMgr (REST)
     uma subscrição REPORT com Event Trigger Format 1 e Action Definition Format 1;
  3. recebe por RMR as RIC Indications (12050) e registra tipo, subscription id,
     tamanho e sha256 do payload — o sha256 casa cada Indication recebida com o PCAP;
  4. depois da N-ésima Indication KPM de um nó, envia um RIC Control (12040) com cotas de PRB
     por fatia (E2SM-RC estilo 2, ação 6) e registra o ACK/Failure (12041/12042). As cotas vêm:
     - (fase 4, RC_DECISION=hrdl) do RDL-N1: o KPM_t0 decodificado vira estado, duas políticas de
       referência propõem PRB_QUOTA e o pipeline real da xApp RDL arbitra
       (src/closed_loop/hrdl_slice_loop.py); decision_source=H_RDL;
     - (fase 3, RC_DECISION=fixed) de uma cota fixa do chart; decision_source=FIXED_PROBE.

O código do repositório (src/: codec E2AP/E2SM v3, ponte RDL-N1 e o próprio RDL-N1) chega ao pod
num pacote gerado de um commit (scripts/deploy_kpm_probe.sh); o commit fica registrado no evento
start e em cada decisão.

Cada evento vai para stdout e para EVENTS_FILE (JSON Lines).
"""

import hashlib
import json
import os
import signal
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ENV = os.environ
NAME = ENV.get("XAPP_NAME", "kpm-probe")
VERSION = ENV.get("XAPP_VERSION", "0.1.0")
HTTP_HOST = ENV["XAPP_HTTP_HOST"]
RMR_HOST = ENV["XAPP_RMR_HOST"]
HTTP_PORT, RMR_PORT = 8080, 4560
E2MGR, SUBMGR, APPMGR = ENV["E2MGR_URL"], ENV["SUBMGR_URL"], ENV["APPMGR_URL"]
# No modo window a simulação começa quando a última assinatura chega à gNB. A sonda assina por último, este tempo (s)
# depois da última conexão, para o E2Term já ter carregado as rotas das xApps (docs/07, achado 101)
SUBSCRIBE_DELAY_S = float(ENV.get("SUBSCRIBE_DELAY_S") or 0)
RAN_FUNCTION_ID = int(ENV.get("KPM_RAN_FUNCTION_ID", "200"))
REPORT_STYLE = int(ENV.get("KPM_REPORT_STYLE", "1"))
REPORTING_PERIOD_MS = int(ENV.get("KPM_REPORTING_PERIOD_MS", "1000"))
GRANULARITY_MS = int(ENV.get("KPM_GRANULARITY_PERIOD_MS", "1000"))
MEAS_NAMES = [n for n in ENV.get("KPM_MEAS_NAMES", "").split(",") if n]
ASN_DIR = ENV.get("ASN_DIR", "/data/asn")
EVENTS_FILE = ENV.get("EVENTS_FILE", "/data/logs/kpm_probe_events.jsonl")
RC_ENABLED = ENV.get("RC_CONTROL_ENABLED", "false").lower() == "true"
RC_RAN_FUNCTION_ID = int(ENV.get("RC_RAN_FUNCTION_ID", "300"))
RC_REQUESTOR_ID = int(ENV.get("RC_REQUESTOR_ID", "1003"))
RC_AFTER_INDICATIONS = int(ENV.get("RC_AFTER_INDICATIONS", "4"))
RC_QUOTAS = ENV.get("RC_SLICE_QUOTAS", "1:70:10:5,2:30:10:5")   # sst:max:min:dedicated (%)
RC_DECISION = ENV.get("RC_DECISION", "hrdl").lower()             # hrdl | catalog | fixed | xapps
# Modo xapps (docs/08 §10.2): propostas das xApps reais pelo RMR 30000, uma decisão por Indication KPM completa
# (com propostas na janela), no máximo RC_XAPPS_MAX_CONTROLS controles por execução e por nó
RC_XAPPS_MAX_CONTROLS = int(ENV.get("RC_XAPPS_MAX_CONTROLS", "100"))
RDL_ACTION_PROPOSAL, RDL_ACTION_RESULT = 30000, 30001
# Perfil do backend do testbed (NORI, srsRAN do GERCOM, OAI do LACIS; doc 10 §4). Sem perfil: leiaute do NORI.
BACKEND_PROFILE = ENV.get("RDL_BACKEND_PROFILE", "")
RC_PARAM_IDS = None
DECISION_SOURCE = "FIXED_PROBE" if RC_DECISION == "fixed" or (RC_DECISION == "multicell" and RC_FIXED_ACTIONS) \
    else "H_RDL"
# Modo catalog (porte S0–S8 para o NORI): cenário lido a cada decisão deste arquivo (escrito pelo
# roteiro antes de cada execução), ou de RC_SCENARIO
RC_SCENARIO = ENV.get("RC_SCENARIO", "S8")
RC_SCENARIO_FILE = ENV.get("RC_SCENARIO_FILE", "/data/rdl_scenario")
# Baseline da decisão no modo catalog (campanha do G5): B3 = RDL-N1; B0/B1/B2 = sem coordenação, FIFO e
# prioridade estática (src/closed_loop/catalog_loop.decide_baseline). Lido a cada decisão deste arquivo.
RC_BASELINE_FILE = ENV.get("RC_BASELINE_FILE", "/data/rdl_baseline")
# A decisão só dispara com o par de KPM do período completo (nó + UEs chegados dentro desta janela; achado 48)
RC_PAIR_WINDOW_S = float(ENV.get("RC_PAIR_WINDOW_S", "0.5"))
# Modo multicell (docs/01 §B.4): um nó E2 por gNB; a decisão sai quando RC_EXPECTED_NODES nós têm o par de KPM
# completo, e cada ação vira RIC Control no nó do gNB de destino (src/closed_loop/multicell_loop.py). Com
# RC_FIXED_ACTIONS (JSON), as ações são fixas (validação da cadeia, FIXED_PROBE); sem ele, o RDL-N1 arbitra as
# propostas do cenário do catálogo.
RC_EXPECTED_NODES = int(ENV.get("RC_EXPECTED_NODES", "1"))
# janelas seguidas sem o aviso de alguma xApp até parar a execução, que já não seria válida (docs/07, achado 112); 0 desliga
RC_MAX_MISSING_WINDOWS = int(ENV.get("RC_MAX_MISSING_WINDOWS", "10"))
RC_FIXED_ACTIONS = ENV.get("RC_FIXED_ACTIONS", "")
# Modo window (NORI v3.00, um nó E2 por gNB): uma decisão a cada janela, com a simulação parada até o "fim de decisão"
# de cada nó (src/closed_loop/ric_windows.py). O período do KPM tem de ser igual à janela. Cenário, braço e execução
# são lidos dos arquivos a cada nova execução; as propostas vêm do catálogo ou das xApps reais (RMR 30000).
RC_PROPOSALS = ENV.get("RC_PROPOSALS", "catalog").lower()                        # catalog | xapps
RC_WINDOW_XAPPS = [x for x in ENV.get("RC_WINDOW_XAPPS", "").split(",") if x]    # xapp_id das que avisam o fim da janela
RC_PROPOSAL_WAIT_S = float(ENV.get("RC_PROPOSAL_WAIT_S", "2"))
RC_UE_GRACE_S = float(ENV.get("RC_UE_GRACE_S", "0.3"))
RC_RUN_ID_FILE = ENV.get("RC_RUN_ID_FILE", "/data/rdl_run_id")
REAL_XAPPS = RC_DECISION == "xapps" or (RC_DECISION == "window" and RC_PROPOSALS == "xapps")
APP_DIR = ENV.get("XAPP_RDL_APP_DIR", "/data/app")
SRC_COMMIT = ENV.get("XAPP_RDL_SRC_COMMIT", "")

sys.path.insert(0, APP_DIR)
from src.e2.v3 import codec  # noqa: E402  (src/e2/v3/codec.py do commit SRC_COMMIT)
from src.closed_loop.kpm_pairing import pair_complete, pair_gap_s  # noqa: E402

# Políticas A1 entregues pelo A1 Mediator (RMR 20010) e aplicadas na decisão RDL-N1 (docs/01, Parte A).
# Importação tolerante: commits anteriores a a0cb21eb não têm src/interfaces/a1_rmr.py.
try:
    from src.interfaces.a1_policy_receiver import A1PolicyManager  # noqa: E402
    from src.interfaces.a1_rmr import (A1_POLICY_QUERY, A1_POLICY_REQUEST, A1_POLICY_RESPONSE,  # noqa: E402
                                       handle_policy_request, query_messages)
    A1 = A1PolicyManager()
except ImportError:  # pragma: no cover
    A1 = None

RMR_TYPES = {12010: "RIC_SUB_REQ", 12011: "RIC_SUB_RESP", 12012: "RIC_SUB_FAILURE",
             12020: "RIC_SUB_DEL_REQ", 12021: "RIC_SUB_DEL_RESP", 12050: "RIC_INDICATION",
             12040: "RIC_CONTROL_REQ", 12041: "RIC_CONTROL_ACK", 12042: "RIC_CONTROL_FAILURE",
             20010: "A1_POLICY_REQ", 20011: "A1_POLICY_RESP", 20012: "A1_POLICY_QUERY",
             30000: "RDL_ACTION_PROPOSAL", 30001: "RDL_ACTION_RESULT"}
# RIC_CONTROL_ACK e RIC_CONTROL_FAILURE ficam fora de propósito (docs/01 §B.6.1): os ACKs desta xApp chegam pela
# rota da própria subscrição (o Control usa o ricInstanceID dela), que o RtMgr cria para o dono da subscrição.
# Declarar as duas faria o RtMgr com o patch 0001 dar a esta xApp a rota sem subscrição (subid -1), que é de
# quem manda Control sem subscrição (a ric-app-rc).
RX = ["RIC_SUB_RESP", "RIC_SUB_FAILURE", "RIC_SUB_DEL_RESP", "RIC_INDICATION"] \
    + (["A1_POLICY_REQ"] if A1 is not None else []) \
    + (["TS_UE_LIST"] if REAL_XAPPS else [])
TX = ["RIC_SUB_REQ", "RIC_SUB_DEL_REQ", "RIC_CONTROL_REQ"] + (["A1_POLICY_RESP", "A1_POLICY_QUERY"] if A1 is not None else []) \
    + (["TS_QOE_PRED_REQ"] if REAL_XAPPS else [])
# O RtMgr do Release I conhece 30000 e 30001 pelos nomes do Traffic Steering (TS_UE_LIST, TS_QOE_PRED_REQ): é a
# colisão do docs/08 §4.3. Sem TS no RIC, os nomes servem só para o RtMgr criar as rotas das propostas (30000)
# e dos resultados (30001); a RDL valida o esquema de cada proposta.
POLICIES = [int(t) for t in ("20000", "20001", "20002")] if A1 is not None else []  # tipos da RDL

STOP = threading.Event()
READY = threading.Event()
_lock = threading.Lock()
os.makedirs(os.path.dirname(EVENTS_FILE), exist_ok=True)
_events = open(EVENTS_FILE, "a", encoding="utf-8")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def event(kind: str, **fields) -> None:
    rec = {"t_utc": now(), "event": kind, **fields}
    line = json.dumps(rec, ensure_ascii=False, default=str)
    with _lock:
        _events.write(line + "\n")
        _events.flush()
        print(line, flush=True)


def http(method: str, url: str, body=None, timeout: float = 5.0):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"} if data else {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
            status = resp.status
    except urllib.error.HTTPError as exc:
        raw, status = exc.read().decode("utf-8", "replace"), exc.code
    except (urllib.error.URLError, OSError) as exc:
        return None, str(exc)
    try:
        return status, json.loads(raw) if raw.strip() else None
    except ValueError:
        return status, raw


# ---------------------------------------------------------------------------
# HTTP: saúde e notificações do SubMgr
# ---------------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    def _reply(self, code: int, body=b"{}"):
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
        elif self.path == "/kpi" and ASSEMBLER is not None:
            # KPI da fatia eMBB da execução corrente, para o SLA do rApp RO
            self._reply(200, json.dumps({} if RUN["meter"] is None or previous_run_report() else RUN["meter"].view()).encode())
        elif self.path.split("?")[0] in ("/governance", "/rejections", "/rdl", "/kg", "/state"):
            # Visões da RDL (doc 02, Parte B; lidas pelos rApps no nonrtric e, o /kg, pelo CronJob do kg-neo4j): as mesmas da
            # RDLxApp, do decisor persistente
            import rdl_pod
            from urllib.parse import parse_qs, urlparse
            url = urlparse(self.path)
            if url.path == "/rdl":
                body = rdl_pod.info()
            elif url.path == "/governance":
                body = rdl_pod.governance()
                if ASSEMBLER is not None and (body is None or previous_run_report()):
                    body = {}         # execução nova: os rApps não podem agir pelo relatório da anterior
            elif url.path == "/kg":
                body = rdl_pod.knowledge_graph(parse_qs(url.query))
            elif url.path == "/state":
                body = rdl_pod.state_graph(parse_qs(url.query))
            else:
                body = rdl_pod.rejections(parse_qs(url.query))
            if body is None:
                self._reply(503, b'{"error": "decisor da RDL ainda nao criado"}')
            else:
                self._reply(200, json.dumps(body, default=str).encode())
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

    def log_message(self, *args):  # silencia o log padrão do http.server
        pass


# ---------------------------------------------------------------------------
# Registro no AppMgr
# ---------------------------------------------------------------------------

def xapp_config() -> dict:
    return {
        "name": NAME, "version": VERSION, "containers": [{"name": NAME}],
        "messaging": {"ports": [
            {"name": "http", "container": NAME, "port": HTTP_PORT, "description": "http"},
            {"name": "rmr-data", "container": NAME, "port": RMR_PORT, "rxMessages": RX, "txMessages": TX,
             "policies": POLICIES, "description": "rmr data"},
            {"name": "rmr-route", "container": NAME, "port": 4561, "description": "rmr route"},
        ]},
        "rmr": {"protPort": f"tcp:{RMR_PORT}", "maxSize": 65536, "numWorkers": 1,
                "rxMessages": RX, "txMessages": TX, "policies": POLICIES},
    }


def register() -> None:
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


def deregister() -> None:
    status, resp = http("POST", f"{APPMGR}/ric/v1/deregister", {"appName": NAME, "appInstanceName": NAME})
    event("appmgr_deregister", status=status, response=resp)


# ---------------------------------------------------------------------------
# E2SM-KPM v3.00 (ASN.1 do NORI)
# ---------------------------------------------------------------------------

E2SM = None


def encode_kpm():
    global E2SM
    E2SM = codec.E2smCodec(ASN_DIR, download=False)   # entrypoint já baixou e conferiu o ASN.1
    trigger = E2SM.kpm_event_trigger(REPORTING_PERIOD_MS)
    action = E2SM.kpm_action_definition(MEAS_NAMES, GRANULARITY_MS, REPORT_STYLE)
    event("kpm_encoded", event_trigger_hex=trigger.hex(), action_definition_hex=action.hex(),
          meas_names=MEAS_NAMES, reporting_period_ms=REPORTING_PERIOD_MS, asn1_sha256=E2SM.asn1_sha256,
          codec_sha256=hashlib.sha256(open(codec.__file__, "rb").read()).hexdigest(), src_commit=SRC_COMMIT)
    return trigger, action


def parse_quotas(spec: str):
    quotas = []
    for item in filter(None, (x.strip() for x in spec.split(","))):
        sst, mx, mn, ded = (int(v) for v in item.split(":"))
        quotas.append(codec.SlicePrbQuota(sst, mx, mn, ded))
    return quotas


# ---------------------------------------------------------------------------
# Subscrição REST no SubMgr
# ---------------------------------------------------------------------------

_instance = [1000]


def subscribe(meid: str, trigger: bytes, action: bytes):
    _instance[0] += 1
    body = {
        "SubscriptionId": "",
        "ClientEndpoint": {"Host": HTTP_HOST, "HTTPPort": HTTP_PORT, "RMRPort": RMR_PORT},
        "Meid": meid,
        "RANFunctionID": RAN_FUNCTION_ID,
        "SubscriptionDetails": [{
            "XappEventInstanceId": _instance[0],
            "EventTriggers": list(trigger),
            "ActionToBeSetupList": [{
                "ActionID": 1, "ActionType": "report", "ActionDefinition": list(action),
                "SubsequentAction": {"SubsequentActionType": "continue", "TimeToWait": "zero"},
            }],
        }],
    }
    status, resp = http("POST", f"{SUBMGR}/ric/v1/subscriptions", body, timeout=10)
    event("subscription_request", meid=meid, ran_function_id=RAN_FUNCTION_ID,
          xapp_event_instance_id=_instance[0], status=status, response=resp)
    if status and 200 <= status < 300 and isinstance(resp, dict):
        return resp.get("SubscriptionId")
    return None


class Settling:
    """Espera ``delay_s`` desde a última conexão de nó E2 antes de a sonda assinar."""

    def __init__(self, delay_s: float) -> None:
        self.delay_s = delay_s
        self.connected: set = set()
        self.last = 0.0

    def seen(self, meid: str, connected: bool, now: float) -> None:
        if connected and meid not in self.connected:
            self.connected.add(meid)
            self.last = now
        elif not connected:
            self.connected.discard(meid)

    def ready(self, now: float) -> bool:
        return now - self.last >= self.delay_s


def unsubscribe(sub_id: str, meid: str) -> None:
    status, resp = http("DELETE", f"{SUBMGR}/ric/v1/subscriptions/{sub_id}", timeout=10)
    event("subscription_delete", meid=meid, subscription_id=sub_id, status=status, response=resp)


# ---------------------------------------------------------------------------
# RMR
# ---------------------------------------------------------------------------

COUNTS = {}
PLMN = {}            # meid -> PLMN Identity (bytes) lido do E2Mgr
CONTROL = {}         # meid -> estado do último Control enviado neste ciclo de conexão
PENDING = {}         # meid -> Controls enviados e ainda sem ACK/Failure, na ordem de envio (o B0 envia mais de um)
LAST_KPM = {}        # meid -> {"node": ..., "node_sha256": ..., "ues": ..., "ues_sha256": ...}
# Tempo da RAN em períodos de reporte do KPM: relógio do refinamento da RDL do pod (antes, o relógio de parede
# deixava 23 de 213 intervalos entre Controls com até 1 s de tempo simulado; src/closed_loop/ran_clock.py)
from src.closed_loop.ran_clock import RanClock  # noqa: E402
RAN_CLOCK = RanClock(REPORTING_PERIOD_MS)
# RICrequestID do Control (docs/01 §B.6): o SubMgr do O-RAN SC usa o ricInstanceID como identificador da
# subscrição, e o E2Term devolve o ACK/Failure com o subid RMR igual ao ricInstanceID do pedido. Um
# ricInstanceID que coincida com a subscrição de outra xApp leva o ACK para ela. Por isso o Control usa o
# ricInstanceID da subscrição da própria kpm-probe (subid das Indications que ela recebe). O
# ricRequestorID fica fixo (o NORI escolhe o tipo de controle por ele: 1003 = fatiamento), então o
# RICrequestID se repete entre Controls e a correlação é pela ordem: o nó responde na ordem dos pedidos
# (uma associação SCTP, aplicação sequencial), e cada ACK/Failure fecha o pedido pendente mais antigo.
OWN_SUBID = {}       # meid -> subid RMR das Indications da subscrição desta xApp
_control_seq = [0]
WINDOW = None        # modo xapps: propostas das xApps reais desde a última decisão (src/closed_loop/xapps_loop.py)
XAPPS_CONTROLS = {}  # meid -> controles enviados no modo xapps
if REAL_XAPPS:
    from src.closed_loop.xapps_loop import ProposalWindow  # noqa: E402
    WINDOW = ProposalWindow()


def track_kpm(meid: str, payload: bytes, sha: str) -> None:
    """Decodifica a Indication (E2AP + E2SM-KPM v3) e guarda o último KPM de nó e de UEs."""
    try:
        pdu = codec.decode_e2ap_pdu(payload)
        kpm = E2SM.kpm_decode_indication(pdu["indication_header"], pdu["indication_message"])
    except Exception as exc:  # noqa: BLE001 - registra e segue
        event("kpm_decode_error", meid=meid, sha256=sha, detail=f"{type(exc).__name__}: {exc}")
        return
    entry = LAST_KPM.setdefault(meid, {})
    if ASSEMBLER is not None and kpm["format"] in (1, 3):
        kind = "node" if kpm["format"] == 1 else "ues"
        t_ms = kpm.get("collect_start_raw")
        if t_ms is None or not ASSEMBLER.add_kpm(meid, t_ms, kind, kpm[kind], sha, time.monotonic()):
            event("kpm_outside_window", meid=meid, sha256=sha, t_ms=t_ms, last_closed_ms=ASSEMBLER.last_closed)
    if kpm["format"] == 1:
        # um período de reporte da RAN: avança o relógio do refinamento (trava entre Controls no tempo da RAN)
        entry.update(node=kpm["node"], node_sha256=sha, node_at=time.monotonic(), ran_time_s=RAN_CLOCK.tick(meid))
        # Todas as medidas decodificadas (antes, 6 fixas): as do patch 0005 do NORI (PEE.AvgPower, RRU.PrbTotDl,
        # DRB.BufferSize.Qos) entram no registro e nos painéis (docs/09 §A.5)
        event("kpm", meid=meid, format=1, sha256=sha, node=dict(kpm["node"]), t_raw=kpm.get("collect_start_raw"))
    elif kpm["format"] == 3:
        ues, t_raw = kpm["ues"], kpm.get("collect_start_raw")
        if t_raw is not None and t_raw == entry.get("ues_t_raw"):      # outra parte do mesmo relatório
            ues = entry["ues"] + ues
        entry.update(ues=ues, ues_sha256=sha, ues_at=time.monotonic(), ues_t_raw=t_raw)
        # Todas as medidas por UE (antes, 5 fixas): RSRP por célula, RSRQ, SINR L3, atraso do SDU no RLC, descarte
        # e fila do RLC do patch 0005 passam a ser registrados (docs/09 §A.5)
        event("kpm", meid=meid, format=3, sha256=sha, t_raw=t_raw,
              ues=[{"ue_id": u.get("ue_id"), **(u.get("measurements") or {})} for u in kpm["ues"]])


def current_scenario() -> str:
    try:
        value = open(RC_SCENARIO_FILE, encoding="utf-8").read().strip()
        return value or RC_SCENARIO
    except OSError:
        return RC_SCENARIO


def current_baseline() -> str:
    try:
        value = open(RC_BASELINE_FILE, encoding="utf-8").read().strip().upper()
        return value if value in ("B0", "B1", "B2", "B3") else "B3"
    except OSError:
        return "B3"


def _quota_objs(spec):
    return [codec.SlicePrbQuota(q["sst"], q["max_prb_ratio"], q["min_prb_ratio"], q["dedicated_prb_ratio"]) for q in spec]


RDL_PERSISTENT = ENV.get("RDL_PERSISTENT", "true").lower() == "true"


def rdl_decider():
    """A RDL do pod (rdl_pod.py): decisor persistente, com governança e /governance; None com RDL_PERSISTENT=false
    (cada decisão cria e fecha um RDLxApp, como antes de 27/11). Falha ao montar a N2 vira evento e derruba o pod."""
    if RC_DECISION != "xapps" or not RDL_PERSISTENT:
        return None
    import rdl_pod
    if rdl_pod.decider() is None:
        started = time.monotonic()
        try:
            rdl_pod.build(clock=RAN_CLOCK)
        except Exception as exc:  # noqa: BLE001 - sem a RDL pedida (N1 ou N12) a xApp não serve
            event("rdl_error", level=rdl_pod.LEVEL, detail=f"{type(exc).__name__}: {exc}")
            STOP.set()
            raise
        event("rdl_ready", seconds=round(time.monotonic() - started, 3), **rdl_pod.info())
    return rdl_pod.decider()


def decide(meid: str):
    """Cotas de cada RIC Control a enviar (na ordem) e registro da decisão (RDL-N1 sobre o KPM_t0, baseline
    do G5 ou cota fixa). Só o B0 produz mais de um Control."""
    if RC_DECISION == "fixed":
        return [parse_quotas(RC_QUOTAS)], {"decision_source": DECISION_SOURCE, "quotas_spec": RC_QUOTAS}
    kpm = LAST_KPM.get(meid) or {}
    if RC_DECISION == "xapps":
        from src.closed_loop.xapps_loop import decide_xapps
        policies = dict(A1.active_policies) if A1 is not None else {}
        baseline = current_baseline()
        # B3: a RDL do pod (decisor persistente, N1 ou N1+N2 conforme RDL_LEVEL; rdl_pod.py, docs/01 §B.5)
        decider = rdl_decider() if baseline == "B3" else None
        record = decide_xapps(baseline, meid, kpm.get("node") or {}, kpm.get("ues") or [], WINDOW.drain(),
                              decider=decider, a1_policies=policies or None)
        if decider is not None:
            import rdl_pod
            record["rdl"] = rdl_pod.info()
    elif RC_DECISION == "catalog":
        from src.closed_loop.catalog_loop import decide_baseline, decide_catalog, load_catalog
        catalog = load_catalog(os.path.join(APP_DIR, "simulations", "ns3", "conflicts", "catalog.json"))
        baseline = current_baseline()
        if baseline == "B3":
            policies = dict(A1.active_policies) if A1 is not None else {}
            record = decide_catalog(current_scenario(), meid, kpm.get("node") or {}, kpm.get("ues") or [], catalog,
                                    a1_policies=policies or None)
            record["baseline"] = "B3"
        else:
            record = decide_baseline(current_scenario(), baseline, meid, kpm.get("node") or {}, kpm.get("ues") or [],
                                     catalog)
    else:
        from src.closed_loop.hrdl_slice_loop import decide_slice_quotas
        record = decide_slice_quotas(meid, kpm.get("node") or {}, kpm.get("ues") or [])
    gap = pair_gap_s(kpm)
    record.update(src_commit=SRC_COMMIT, kpm_node_sha256=kpm.get("node_sha256"), kpm_ues_sha256=kpm.get("ues_sha256"),
                  kpm_pair_gap_ms=round(gap * 1000, 3) if gap is not None else None, kpm_pair_window_s=RC_PAIR_WINDOW_S,
                  ran_time_s=kpm.get("ran_time_s"), ran_periods=RAN_CLOCK.periods(meid))
    sequence = record.get("control_sequence") or ([record["quotas"]] if record.get("quotas") else [])
    return [_quota_objs(q) for q in sequence], record


def warm_up_decision() -> None:
    """Carrega o RDL-N1 (numpy, pydantic, pycrate...) e roda uma decisão de aquecimento antes do primeiro
    KPM: importar tudo na hora da decisão atrasava o Control o bastante para chegar outra Indication,
    e a decisão deixava de ser sobre o último KPM antes do Control (KPM_t0)."""
    if RC_DECISION == "fixed":
        return
    started = time.monotonic()
    if RC_DECISION == "window":
        # só carrega os módulos: o decisor é criado a cada execução, com SDL próprio
        try:
            import rdl_pod
            import src.rdl_xapp  # noqa: F401
            if rdl_pod.LEVEL == "N12":
                rdl_pod.hierarchical_factory()
            event("decision_warm_up", ok=True, seconds=round(time.monotonic() - started, 3))
        except Exception as exc:  # noqa: BLE001 - registra; a primeira janela mostra o erro e a execução é inválida
            event("decision_warm_up", ok=False, detail=f"{type(exc).__name__}: {exc}")
        return
    try:
        node = {"RRU.PrbUsedDl": 1, "RRU.PrbAvailDl": 1}
        ues = [{"ue_id": 1, "measurements": {"DRB.NetworkSlicing.SST": 1}},
               {"ue_id": 2, "measurements": {"DRB.NetworkSlicing.SST": 2}}]
        if RC_DECISION == "xapps":
            from src.closed_loop.xapps_loop import decide_xapps
            warm = [{"xapp_id": "warm-up", "parameter": "PRB_QUOTA", "value": 50, "priority": 50, "_seq": 0}]
            # o aquecimento usa um decisor descartável: a proposta fictícia não entra no registro da RDL do pod
            decide_xapps("B3", "warm-up", node, ues, warm)
            rdl_decider()            # cria a RDL do pod (e carrega a N2 com RDL_LEVEL=N12) antes do primeiro KPM
        elif RC_DECISION in ("catalog", "multicell"):
            from src.closed_loop.catalog_loop import decide_catalog, load_catalog
            decide_catalog("S8", "warm-up", node, ues,
                           load_catalog(os.path.join(APP_DIR, "simulations", "ns3", "conflicts", "catalog.json")))
        else:
            from src.closed_loop.hrdl_slice_loop import decide_slice_quotas
            decide_slice_quotas("warm-up", node, ues)
        event("decision_warm_up", ok=True, seconds=round(time.monotonic() - started, 3))
    except Exception as exc:  # noqa: BLE001 - a decisão real ainda pode funcionar; registra
        event("decision_warm_up", ok=False, detail=f"{type(exc).__name__}: {exc}")


def send_control(rmr, ctx, meid: str, trigger_sha: str, trigger_seq: int) -> None:
    """Decide e envia os RIC Control da decisão, na ordem; registra cada pedido (bytes, decisão, KPM)."""
    quota_sets, decision = decide(meid)
    source = decision.get("decision_source", DECISION_SOURCE)
    if RC_DECISION == "xapps":
        notify_refusals(rmr, ctx, decision)
    if not quota_sets:
        CONTROL[meid] = {"skipped": decision.get("reason")}
        event("control_decision", meid=meid, sent=False, decision_source=source, decision=decision,
              trigger_kpm_sha256=trigger_sha, trigger_kpm_seq=trigger_seq)
        return
    for order, quotas in enumerate(quota_sets, start=1):
        _send_one_control(rmr, ctx, meid, quotas, decision, source, trigger_sha, trigger_seq, order, len(quota_sets))


# Resposta direta à proponente (docs/01 §B.6.3): o RtMgr 0.9.6 gera várias linhas para o mesmo tipo e
# remetente (mse|30001,<kpm-probe>|-1|<uma xApp>, uma por proponente, e a linha com todas); a RMR guarda só
# a última, e a ordem muda a cada regeneração. Então o 30001 vai pelo endereço RMR de origem que veio na
# proposta, por wormhole (rmr_wh_open), sem depender da tabela. Sem origem conhecida ou com falha no
# wormhole, cai na tabela de rotas, e o evento registra o caminho usado.
PROPOSER_SRC = {}    # xapp_id -> origem RMR (host:porta) da última proposta dessa xApp
WORMHOLES = {}       # origem RMR -> wormhole aberto


def _send_result(rmr, ctx, body: bytes, xapp_id):
    """Envia um RDL_ACTION_RESULT; devolve (caminho, destino, estado RMR)."""
    target = PROPOSER_SRC.get(xapp_id)
    if target:
        whid = WORMHOLES.get(target)
        if whid is None:
            whid = rmr.rmr_wh_open(ctx, target.encode())
            if whid is not None and whid >= 0:
                WORMHOLES[target] = whid
        if whid is not None and whid >= 0:
            sbuf = rmr.rmr_alloc_msg(ctx, len(body), payload=body, gen_transaction_id=True, mtype=RDL_ACTION_RESULT)
            sbuf = rmr.rmr_wh_send_msg(ctx, whid, sbuf)
            state = rmr.message_summary(sbuf)[rmr.RMR_MS_MSG_STATE]
            rmr.rmr_free_msg(sbuf)
            if state == rmr.RMR_OK:
                return "wormhole", target, state
            rmr.rmr_wh_close(ctx, whid)   # conexão caída: fecha e tenta pela tabela
            WORMHOLES.pop(target, None)
    sbuf = rmr.rmr_alloc_msg(ctx, len(body), payload=body, gen_transaction_id=True, mtype=RDL_ACTION_RESULT)
    sbuf = rmr.rmr_send_msg(ctx, sbuf)
    state = rmr.message_summary(sbuf)[rmr.RMR_MS_MSG_STATE]
    rmr.rmr_free_msg(sbuf)
    return "route_table", target, state


def notify_refusals(rmr, ctx, decision) -> None:
    """Modo xapps: devolve RDL_ACTION_RESULT (30001) às xApps cujas propostas não foram selecionadas."""
    by_id = {p["action_id"]: p for p in decision.get("proposals", [])}
    for aid in decision.get("not_selected", []):
        p = by_id.get(aid, {})
        body = json.dumps({"xapp_id": p.get("xapp_id"), "action_id": aid, "parameter": p.get("parameter"),
                           "node_id": str(p.get("target", "")).split("#")[0], "reason": "NOT_SELECTED"}).encode("utf-8")
        delivery, target, state = _send_result(rmr, ctx, body, p.get("xapp_id"))
        event("action_result", action_id=aid, xapp_id=p.get("xapp_id"), reason="NOT_SELECTED", rmr_state=state,
              delivery=delivery, target=target)


def _send_one_control(rmr, ctx, meid, quotas, decision, source, trigger_sha, trigger_seq, order, total) -> None:
    _control_seq[0] += 1
    requestor = RC_REQUESTOR_ID
    instance = OWN_SUBID.get(meid)
    if instance is None:
        # sem Indication da própria subscrição ainda: não há ricInstanceID seguro (falha fechado)
        event("control_blocked", meid=meid, reason="subid da própria subscrição desconhecido")
        return
    if BACKEND_PROFILE and RC_PARAM_IDS is None:
        # perfil sem IDs de RC confirmados com a equipe do laboratório: falha fechado
        event("control_blocked", meid=meid, reason=f"perfil {BACKEND_PROFILE} sem IDs de RC confirmados")
        return
    header = E2SM.rc_slice_quota_header(PLMN.get(meid, b"\x00\xf1\x10"))
    message = E2SM.rc_slice_quota_message(quotas, param_ids=RC_PARAM_IDS)
    pdu = codec.encode_ric_control_request(requestor, instance, RC_RAN_FUNCTION_ID, header, message,
                                           ack_request=True)
    sbuf = rmr.rmr_alloc_msg(ctx, len(pdu), payload=pdu, gen_transaction_id=True, mtype=12040,
                             meid=meid.encode())
    state = None
    for _ in range(10):
        sbuf = rmr.rmr_send_msg(ctx, sbuf)
        state = sbuf.contents.state
        if state != rmr.RMR_ERR_RETRY:
            break
        time.sleep(0.1)
    rmr.rmr_free_msg(sbuf)
    CONTROL[meid] = {"requestor": requestor, "instance": instance, "ran_function_id": RC_RAN_FUNCTION_ID,
                     "sent_at": time.monotonic(), "outcome": None, "seq": _control_seq[0]}
    PENDING.setdefault(meid, []).append(CONTROL[meid])
    event("control_request", meid=meid, rmr_state=state, rmr_ok=state == rmr.RMR_OK, control_seq=_control_seq[0],
          ric_requestor_id=requestor, ric_instance_id=instance, ran_function_id=RC_RAN_FUNCTION_ID,
          quotas=[q.__dict__ for q in quotas], control_header_hex=header.hex(), control_message_hex=message.hex(),
          length=len(pdu), sha256=hashlib.sha256(pdu).hexdigest(), pdu_hex=pdu.hex(),
          decision_source=source, decision=decision, trigger_kpm_sha256=trigger_sha,
          trigger_kpm_seq=trigger_seq, control_order=order, control_total=total)


# ---------------------------------------------------------------------------
# Modo multicell (docs/01 §B.4): um nó E2 por gNB
# ---------------------------------------------------------------------------

MULTICELL = {"done": False}


def multicell_ready() -> bool:
    """Todos os nós esperados com subscrição própria, Indications suficientes e o par de KPM completo."""
    ready = [m for m, sub in OWN_SUBID.items()
             if COUNTS.get((12050, sub), 0) >= RC_AFTER_INDICATIONS
             and pair_complete(LAST_KPM.get(m, {}), RC_PAIR_WINDOW_S)]
    return len(ready) >= RC_EXPECTED_NODES


def decide_multicell_now():
    from src.closed_loop import multicell_loop as mc
    nodes = mc.nodes_by_gnb(list(OWN_SUBID))
    if RC_FIXED_ACTIONS:
        record = mc.fixed_decision(mc.parse_fixed_actions(RC_FIXED_ACTIONS), nodes, LAST_KPM)
    else:
        from src.closed_loop.catalog_loop import load_catalog
        catalog = load_catalog(os.path.join(APP_DIR, "simulations", "ns3", "conflicts", "catalog.json"))
        policies = dict(A1.active_policies) if A1 is not None else {}
        record = mc.decide_multicell(current_scenario(), nodes, LAST_KPM, catalog, a1_policies=policies or None)
    record.update(src_commit=SRC_COMMIT,
                  kpm_sha256={m: {"node": (LAST_KPM.get(m) or {}).get("node_sha256"),
                                  "ues": (LAST_KPM.get(m) or {}).get("ues_sha256")} for m in nodes.values()})
    return record


def send_multicell(rmr, ctx, trigger_meid: str, trigger_sha: str, trigger_seq: int) -> None:
    """Uma decisão para todos os nós; cada controle vai ao nó E2 do gNB de destino, na ordem."""
    decision = decide_multicell_now()
    controls = decision.get("controls") or []
    source = decision.get("decision_source", DECISION_SOURCE)
    event("control_decision", meid=trigger_meid, sent=bool(controls), decision_source=source, decision=decision,
          trigger_kpm_sha256=trigger_sha, trigger_kpm_seq=trigger_seq, controls=len(controls))
    for order, ctl in enumerate(controls, start=1):
        if ctl["parameter"] == "PRB_QUOTA":
            from src.closed_loop.hrdl_slice_loop import quotas_for
            _send_one_control(rmr, ctx, ctl["meid"], quotas_for(ctl["value"]), decision, source, trigger_sha,
                              trigger_seq, order, len(controls))
        else:
            _send_rdl_control(rmr, ctx, ctl, decision, source, trigger_sha, trigger_seq, order, len(controls))


def _send_rdl_control(rmr, ctx, ctl, decision, source, trigger_sha, trigger_seq, order, total) -> None:
    """RIC Control de HANDOVER, A3_OFFSET, SCHEDULER_WEIGHT (E2SM-RC) ou TX_POWER, CELL_STATE (E2SM-CCC)."""
    _control_seq[0] += 1
    meid = ctl["meid"]
    instance = OWN_SUBID.get(meid)
    if instance is None:
        event("control_blocked", meid=meid, reason="subid da própria subscrição desconhecido", control=ctl)
        return
    built = codec.build_rdl_control(E2SM, ctl["parameter"], ctl["value"], PLMN.get(meid, b"\x00\xf1\x10"),
                                    ctl["cell_id"], ue_id=ctl.get("ue_id"), target_cell_id=ctl.get("target_cell_id"))
    pdu = codec.encode_ric_control_request(built["requestor"], instance, built["ran_function_id"], built["header"],
                                           built["message"], ack_request=True)
    sbuf = rmr.rmr_alloc_msg(ctx, len(pdu), payload=pdu, gen_transaction_id=True, mtype=12040, meid=meid.encode())
    state = None
    for _ in range(10):
        sbuf = rmr.rmr_send_msg(ctx, sbuf)
        state = sbuf.contents.state
        if state != rmr.RMR_ERR_RETRY:
            break
        time.sleep(0.1)
    rmr.rmr_free_msg(sbuf)
    entry = {"requestor": built["requestor"], "instance": instance, "ran_function_id": built["ran_function_id"],
             "sent_at": time.monotonic(), "outcome": None, "seq": _control_seq[0], "parameter": ctl["parameter"]}
    CONTROL[meid] = entry
    PENDING.setdefault(meid, []).append(entry)
    event("control_request", meid=meid, rmr_state=state, rmr_ok=state == rmr.RMR_OK, control_seq=_control_seq[0],
          parameter=ctl["parameter"], value=ctl["value"], ue_id=ctl.get("ue_id"),
          target_cell_id=ctl.get("target_cell_id"), cell_id=ctl["cell_id"], action_id=ctl.get("action_id"),
          xapp_id=ctl.get("xapp_id"), service_model=built["service_model"], ric_style_type=built["style"],
          ric_control_action_id=built["action"], ric_requestor_id=built["requestor"], ric_instance_id=instance,
          ran_function_id=built["ran_function_id"], control_header_hex=built["header"].hex(),
          control_message_hex=built["message"].hex(), length=len(pdu), sha256=hashlib.sha256(pdu).hexdigest(),
          pdu_hex=pdu.hex(), decision_source=source, trigger_kpm_sha256=trigger_sha, trigger_kpm_seq=trigger_seq,
          control_order=order, control_total=total)


def _relayed_outcome(payload: bytes):
    """ACK/Failure repassado pelas proponentes no 30000 (``{"relay_control_outcome": {...}}``), ou None."""
    try:
        body = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    relay = body.get("relay_control_outcome") if isinstance(body, dict) else None
    if isinstance(relay, dict) and relay.get("mtype") in (12041, 12042) and relay.get("payload_hex"):
        return relay
    return None


# ---------------------------------------------------------------------------
# Modo window: uma decisão por janela, com a simulação à espera (NORI v3.00, patch 0007)
# ---------------------------------------------------------------------------

ASSEMBLER = None
ACTIVE_NODES = set()         # nós com subscrição desta xApp: a janela fecha com o KPM de todos eles
RUN = {"windows": None, "reset": False, "failed": False, "state": None, "meter": None, "native": None}
if RC_DECISION == "window":
    from src.closed_loop.ric_windows import RicWindows, WindowAssembler, expected_gnbs  # noqa: E402
    from src.closed_loop.ric_xapps import NativeKpm, RanState, SlaMeter  # noqa: E402
    from src.closed_loop.window_decision import DEFAULT_ARM  # noqa: E402
    ASSEMBLER = WindowAssembler(RC_UE_GRACE_S, RC_PROPOSAL_WAIT_S, RC_WINDOW_XAPPS, wait_proposals=RC_PROPOSALS == "xapps")


def _read_file(path: str, default: str) -> str:
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read().strip() or default
    except OSError:
        return default


def _app_json(*parts) -> dict:
    with open(os.path.join(APP_DIR, "simulations", *parts), encoding="utf-8") as fh:
        return json.load(fh)


def nori_scenario(name: str) -> dict:
    """Arquivo de cenário do NORI (simulations/nori/cenarios): quantos gNBs há e se a célula divide os PRBs."""
    return _app_json("nori", "cenarios", f"{name}.json")


def previous_run_report() -> bool:
    """As visões ainda mostram a execução anterior, mas a próxima já foi anunciada em ``RC_RUN_ID_FILE``?"""
    import rdl_pod
    info = rdl_pod.info()
    return bool(info.get("finished")) and info["run_id"].rsplit("-", 1)[0] != _read_file(RC_RUN_ID_FILE, "exec")


def ran_state_repo():
    from src.infrastructure.sdl_repository import SdlRepository
    return SdlRepository(namespace=RanState.NAMESPACE)


def start_window_run(scenario: dict):
    """Decisor novo para a execução que começou. Configuração errada levanta exceção (a janela não é liberada)."""
    import rdl_pod
    if int(round(float(scenario["janelaDecisao"]) * 1000)) != REPORTING_PERIOD_MS:
        raise ValueError(f"período do KPM ({REPORTING_PERIOD_MS} ms) diferente da janela do cenário "
                         f"({scenario['janelaDecisao']} s): ajuste kpm.reportingPeriodMs")
    run_id = _read_file(RC_RUN_ID_FILE, "exec") + datetime.now(timezone.utc).strftime("-%Y%m%dT%H%M%S%fZ")
    state = RanState(scenario, ran_state_repo())
    run = RicWindows(current_scenario(), _read_file(RC_BASELINE_FILE, DEFAULT_ARM).upper(),
                     _app_json("ns3", "conflicts", "catalog.json"), run_id,
                     closed_loop=_app_json("ns3", "conflicts", "closed_loop.json"), proposals=RC_PROPOSALS,
                     window_s=REPORTING_PERIOD_MS / 1000.0, factory=rdl_pod.hierarchical_factory,
                     topology=(scenario.get("_xapps") or {}).get("topology"),
                     initial_power_dbm={g: cell["tx_power_dbm"] for g, cell in state.cells.items()})
    RUN.update(state=state, meter=SlaMeter(scenario), native=NativeKpm(scenario))
    rdl_pod.publish(run, run.info())
    event("window_run_start", ran_state=RUN["state"].cells, embb_offered_mbps=RUN["meter"].offered, src_commit=SRC_COMMIT, nodes=sorted(ACTIVE_NODES), **run.info())
    return run


def end_window_run() -> None:
    import rdl_pod
    run, RUN["windows"] = RUN["windows"], None
    failed = RUN["failed"]
    RUN.update(reset=False, failed=False)
    if RUN["state"] is not None:          # a próxima execução não pode ler o estado desta
        RUN["state"].repo.clear()
        RUN["state"].repo.close()
        RUN["state"] = None
    ASSEMBLER.reset()
    if run is not None:
        # as visões (/governance, /rejections, /kg) seguem mostrando esta execução até a próxima começar: a cópia do
        # grafo para o Neo4j é feita por minuto e perderia o fim da execução
        rdl_pod.publish(run, {**run.info(), "finished": True})
        event("window_run_end", run_id=run.run_id, windows=run.windows, failed=failed,
              implicit=run.implicit.summary() if run.implicit is not None else None)
        run.close()


def window_tick(rmr, ctx) -> None:
    """Chamado a cada volta do laço RMR: encerra a execução que acabou e decide a janela que ficou completa."""
    if RUN["reset"]:
        end_window_run()
    if RUN["failed"] or not RC_ENABLED or not ASSEMBLER.pending:
        return
    nodes = set(ACTIVE_NODES)
    if not nodes and RUN["windows"] is None:
        # entre execuções: KPM atrasado da que morreu no meio. Se ficasse, seria a primeira janela da próxima, que
        # perderia todas as janelas até esse instante (docs/07, achado 106)
        event("kpm_late", t_ms=sorted(ASSEMBLER.pending))
        ASSEMBLER.reset()
        return
    try:
        scenario = nori_scenario(current_scenario())
        if len(nodes) < max(RC_EXPECTED_NODES, expected_gnbs(scenario)):
            return                                # ainda há gNB sem subscrição: a simulação também espera por ele
        t_ms = ASSEMBLER.ready(nodes, time.monotonic())
        if t_ms is None:
            return
        started = time.monotonic()
        closed = ASSEMBLER.close(t_ms)
        if 0 < RC_MAX_MISSING_WINDOWS <= ASSEMBLER.missing_streak:
            silent = ", ".join(f"{x} em {m}" for x, m in closed["missing_marks"])
            raise RuntimeError(f"{ASSEMBLER.missing_streak} janelas seguidas sem o aviso de {silent}: "
                               "a xApp pode estar sem a rota do KPM dessa célula")
        kpm = closed["kpm"]
        if RUN["windows"] is None:
            RUN["windows"] = start_window_run(scenario)
        run = RUN["windows"]
        RUN["meter"].add(t_ms / 1000.0, kpm)
        sliced = bool(scenario.get("fatiamento"))
        native = RUN["native"].convert(kpm, t_ms / 1000.0, RUN["state"].cells)
        run.observe_state(t_ms, kpm, RUN["state"].cells)
        decision = run.decide(t_ms, kpm, WINDOW.drain() if WINDOW is not None else (),
                              dict(A1.active_policies) if A1 is not None else None, native, RUN["native"].offered())
        decision_ms = round((time.monotonic() - started) * 1000, 3)
        built, refused = encode_window_controls(decision["controls"], sliced)
        decision["controls"] = [ctl for ctl, _ in built]
        decision["not_actuated"] = [*decision["not_actuated"], *refused]
        # o registro vem antes do envio: a simulação anda assim que recebe o último fim de decisão
        event("window_decision", src_commit=SRC_COMMIT, run_id=run.run_id,
              decision_ms=decision_ms, missing_marks=closed["missing_marks"],
              skipped_windows=closed["skipped"], prb_by_slice=sliced,
              kpm_sha256={m: {"node": e.get("node_sha256"), "ues": e.get("ues_sha256")} for m, e in kpm.items()},
              **decision)
        if WINDOW is not None:
            notify_window_refusals(rmr, ctx, decision)
        controls = decision["controls"]
        for order, (ctl, message) in enumerate(built, start=1):
            _send_window_control(rmr, ctx, t_ms, ctl, sliced, order, len(controls), message)
        for meid in sorted(nodes):
            _send_window_control(rmr, ctx, t_ms, {"meid": meid, "parameter": "DECISION_END", "value": t_ms}, sliced, 0,
                                 len(controls))
        saved = run.save_window()                 # depois do fim de decisão: não atrasa o controle
        if saved is not None:
            event("state_graph", run_id=run.run_id, t_ms=t_ms, **saved)
        for finding in run.watch_implicit(t_ms, kpm, RUN["state"].cells, sliced):   # só registro
            event("implicit_conflict", run_id=run.run_id, t_ms=t_ms, **finding)
    except Exception as exc:  # noqa: BLE001 - sem fim de decisão, a simulação encerra com erro: execução inválida
        RUN["failed"] = True
        event("window_error", detail=f"{type(exc).__name__}: {exc}", last_closed_ms=ASSEMBLER.last_closed)


def notify_window_refusals(rmr, ctx, decision) -> None:
    """RDL_ACTION_RESULT (30001) às xApps cujas propostas não foram selecionadas nesta janela, com o motivo que a RDL
    registrou (docs/07, achado 111). ``B1`` e ``B2`` não registram motivo: vai ``NOT_SELECTED``."""
    chosen = set(decision["decision"].get("selected") or [])
    reasons = {r["action_id"]: r["reason"] for r in decision["decision"].get("rejections") or []}
    for p in decision["proposals"]:
        if p["id"] in chosen or p.get("scenario_event"):      # evento do cenário: não há xApp a avisar
            continue
        reason = reasons.get(p["id"], "NOT_SELECTED")
        body = json.dumps({"xapp_id": p["xapp_id"], "action_id": p["id"], "parameter": p["parameter"],
                           "node_id": p["node_id"], "reason": reason}).encode("utf-8")
        delivery, target, state = _send_result(rmr, ctx, body, p["xapp_id"])
        event("action_result", action_id=p["id"], xapp_id=p["xapp_id"], reason=reason, rmr_state=state,
              delivery=delivery, target=target)


def build_window_control(ctl, plmn: bytes, sliced: bool):
    """Cabeçalho e mensagem E2SM de um controle da janela, no formato do NORI v3.00."""
    if ctl["parameter"] == "DECISION_END":
        return codec.build_decision_end(E2SM, ctl["value"], plmn)
    if ctl["parameter"] != "PRB_QUOTA":
        return codec.build_rdl_control(E2SM, ctl["parameter"], ctl["value"], plmn, ctl["cell_id"],
                                       ue_id=ctl.get("ue_id"), target_cell_id=ctl.get("target_cell_id"))
    from src.closed_loop.hrdl_slice_loop import quotas_for
    # sem fatias, o teto vale para a célula inteira, como na simulação nativa (patch 0006)
    quotas = quotas_for(ctl["value"]) if sliced else [codec.SlicePrbQuota(1, int(round(ctl["value"])), 0, 0)]
    spec = codec.RDL_CONTROLS["PRB_QUOTA"]
    return {"parameter": "PRB_QUOTA", "requestor": spec["requestor"], "ran_function_id": spec["ran_function_id"],
            "service_model": spec["service_model"], "style": spec["style"], "action": spec["action"],
            "header": E2SM.rc_slice_quota_header(plmn), "message": E2SM.rc_slice_quota_message_v3(quotas, plmn)}


def encode_window_controls(controls, sliced: bool):
    """(controle, mensagem) de cada um, e à parte os que o modelo de serviço não representa (cota de 150 %, por
    exemplo): não há mensagem E2 para eles, então ficam em ``not_actuated`` e a simulação segue. A regra é a mesma em
    todos os braços. Qualquer outro erro continua invalidando a execução, no envio."""
    built, refused = [], []
    for ctl in controls:
        try:
            built.append((ctl, build_window_control(ctl, PLMN[ctl["meid"]], sliced) if ctl["meid"] in PLMN else None))
        except codec.ValueNotEncodable as exc:
            refused.append({**ctl, "code": "NOT_ENCODABLE", "reason": f"sem mensagem E2 para o valor: {exc}"})
        except codec.CodecError:
            built.append((ctl, None))             # levanta de novo no envio, com a decisão já registrada
    return built, refused


def _send_window_control(rmr, ctx, t_ms: int, ctl, sliced: bool, order: int, total: int, built=None) -> None:
    meid = ctl["meid"]
    instance = OWN_SUBID.get(meid)
    if instance is None or meid not in PLMN:
        raise RuntimeError(f"nó {meid} sem subscrição própria ou sem PLMN conhecido")
    built = built or build_window_control(ctl, PLMN[meid], sliced)
    pdu = codec.encode_ric_control_request(built["requestor"], instance, built["ran_function_id"], built["header"],
                                           built["message"], ack_request=True)
    _control_seq[0] += 1
    entry = {"requestor": built["requestor"], "instance": instance, "ran_function_id": built["ran_function_id"],
             "sent_at": time.monotonic(), "outcome": None, "seq": _control_seq[0], "parameter": ctl["parameter"],
             "t_ms": t_ms, "gnb": ctl.get("gnb"), "value": ctl["value"]}
    PENDING.setdefault(meid, []).append(entry)
    sbuf = rmr.rmr_alloc_msg(ctx, len(pdu), payload=pdu, gen_transaction_id=True, mtype=12040, meid=meid.encode())
    state = None
    for _ in range(10):
        sbuf = rmr.rmr_send_msg(ctx, sbuf)
        state = sbuf.contents.state
        if state != rmr.RMR_ERR_RETRY:
            break
        time.sleep(0.1)
    rmr.rmr_free_msg(sbuf)
    event("decision_end" if ctl["parameter"] == "DECISION_END" else "control_request", meid=meid, t_ms=t_ms,
          rmr_state=state, rmr_ok=state == rmr.RMR_OK, control_seq=entry["seq"], parameter=ctl["parameter"],
          value=ctl["value"], ue_id=ctl.get("ue_id"), target_cell_id=ctl.get("target_cell_id"),
          cell_id=ctl.get("cell_id"), action_id=ctl.get("action_id"), xapp_id=ctl.get("xapp_id"),
          service_model=built["service_model"], ric_style_type=built["style"], ric_control_action_id=built["action"],
          ric_requestor_id=built["requestor"], ric_instance_id=instance, ran_function_id=built["ran_function_id"],
          length=len(pdu), sha256=hashlib.sha256(pdu).hexdigest(), pdu_hex=pdu.hex(), control_order=order,
          control_total=total)
    if state != rmr.RMR_OK:
        raise RuntimeError(f"RIC Control {ctl['parameter']} para {meid} não enviado (RMR {state})")


def _window_mark(payload: bytes) -> bool:
    """Aviso de uma xApp de que terminou a janela: ``{"window_done": {"xapp_id", "meid", "t_ms"}}`` no 30000."""
    if b'"window_done"' not in payload:
        return False
    try:
        mark = json.loads(payload.decode("utf-8"))["window_done"]
        ASSEMBLER.add_mark(str(mark["xapp_id"]), str(mark["meid"]), int(mark["t_ms"]))
    except (UnicodeDecodeError, ValueError, KeyError, TypeError) as exc:
        event("window_mark_error", detail=f"{type(exc).__name__}: {exc}")
    return True


def handle_control_outcome(meid: str, mtype: int, payload: bytes, relayed_by=None, rmr_sub_id=None) -> None:
    """Fecha o Control pendente mais antigo do nó com o mesmo RICrequestID e RAN Function (docs/01 §B.6.1).

    Um ACK/Failure sem pendente correspondente é de Control de outra xApp (por exemplo a ric-app-rc, que
    numera o ricInstanceID com um contador e pode coincidir com a subscrição desta xApp): vira o evento
    ``control_outcome_foreign`` e não consome a fila. ``sub_id_matches_own`` diz se o subid RMR com que o
    E2Term entregou a mensagem é o da subscrição desta xApp (alarme da certificação).
    """
    sha = hashlib.sha256(payload).hexdigest()
    own = OWN_SUBID.get(meid)
    sub_match = None if rmr_sub_id is None else rmr_sub_id == own
    try:
        out = codec.parse_ric_control_outcome(payload)
    except codec.CodecError as exc:
        event("control_outcome", meid=meid, mtype=mtype, decode_error=str(exc), sha256=sha,
              rmr_sub_id=rmr_sub_id, own_sub_id=own, sub_id_matches_own=sub_match)
        return
    key = (out.get("ric_requestor_id"), out.get("ric_instance_id"), out.get("ran_function_id"))
    queue = PENDING.get(meid) if meid else None
    if not queue and (relayed_by or not meid):
        # repasse sem nó confiável: procura em todos os nós
        queue = next((q for q in PENDING.values()
                      if any((p["requestor"], p["instance"], p["ran_function_id"]) == key for p in q)), None)
    queue = queue or []
    idx = next((i for i, p in enumerate(queue) if (p["requestor"], p["instance"], p["ran_function_id"]) == key), None)
    if idx is None:
        event("control_outcome_foreign", meid=meid, mtype=mtype, outcome=out["outcome"],
              ric_requestor_id=key[0], ric_instance_id=key[1], ran_function_id=key[2], pending=len(queue),
              rmr_sub_id=rmr_sub_id, own_sub_id=own, sub_id_matches_own=sub_match, length=len(payload),
              sha256=sha, cause_raw=out.get("cause_raw"), relayed_by=relayed_by)
        return
    pending = queue.pop(idx)
    latency = round((time.monotonic() - pending["sent_at"]) * 1000, 3)
    pending["outcome"] = out["outcome"]
    if RUN["state"] is not None and out["outcome"] == "ACK" and pending.get("gnb") is not None \
            and RUN["state"].acknowledged(pending["gnb"], pending["parameter"], pending["value"]):
        event("ran_state", t_ms=pending["t_ms"], cells=RUN["state"].cells)
    event("decision_end_outcome" if pending.get("parameter") == "DECISION_END" else "control_outcome",
          meid=meid, mtype=mtype, outcome=out["outcome"], t_ms=pending.get("t_ms"),
          control_seq=pending.get("seq"), parameter=pending.get("parameter"),
          ric_requestor_id=key[0], ric_instance_id=key[1], ran_function_id=key[2],
          correlated_with_request=True, fifo_position=idx, latency_ms=latency,
          rmr_sub_id=rmr_sub_id, own_sub_id=own, sub_id_matches_own=sub_match,
          length=len(payload), sha256=sha, cause_raw=out.get("cause_raw"), relayed_by=relayed_by)


def rmr_loop() -> None:
    from ricxappframe.rmr import rmr
    ctx = rmr.rmr_init(str(RMR_PORT).encode(), rmr.RMR_MAX_RCV_BYTES, 0x00)
    if not ctx:
        event("rmr_error", detail="rmr_init falhou")
        STOP.set()
        return
    for _ in range(60):
        if rmr.rmr_ready(ctx) or STOP.is_set():
            break
        time.sleep(1)
    event("rmr_ready", ready=bool(rmr.rmr_ready(ctx)), port=RMR_PORT)
    READY.set()
    if A1 is not None:
        # Instâncias já existentes no A1 Mediator (chegam como 20010); as rotas podem levar alguns segundos
        def query_a1():
            STOP.wait(15)
            for body in query_messages([str(t) for t in POLICIES]):
                qbuf = rmr.rmr_alloc_msg(ctx, len(body), payload=body, gen_transaction_id=True, mtype=A1_POLICY_QUERY)
                qbuf = rmr.rmr_send_msg(ctx, qbuf)
                event("a1_query", body=body.decode(), rmr_state=rmr.message_summary(qbuf)[rmr.RMR_MS_MSG_STATE])
                rmr.rmr_free_msg(qbuf)
        threading.Thread(target=query_a1, daemon=True).start()
    # rmr_torcv_msg precisa de um buffer alocado (com None devolve ponteiro nulo); o mesmo
    # buffer é reaproveitado a cada recepção, como no laço do ricxappframe.
    mbuf = rmr.rmr_alloc_msg(ctx, 4096)
    while not STOP.is_set():
        if ASSEMBLER is not None:
            window_tick(rmr, ctx)
        # com uma janela em aberto, volta logo: os prazos (célula sem UE, avisos das xApps) são de décimos de segundo
        mbuf = rmr.rmr_torcv_msg(ctx, mbuf, 10 if ASSEMBLER is not None and ASSEMBLER.pending else 1000)
        if not mbuf:
            event("rmr_error", detail="rmr_torcv_msg devolveu buffer nulo; realocando")
            mbuf = rmr.rmr_alloc_msg(ctx, 4096)
            continue
        s = rmr.message_summary(mbuf)
        if s[rmr.RMR_MS_MSG_STATE] != rmr.RMR_OK:
            continue
        payload = s[rmr.RMR_MS_PAYLOAD] or b""
        mtype, sub_id = s[rmr.RMR_MS_MSG_TYPE], s[rmr.RMR_MS_SUB_ID]
        COUNTS[(mtype, sub_id)] = COUNTS.get((mtype, sub_id), 0) + 1
        meid = s[rmr.RMR_MS_MEID]
        meid = meid.decode("utf-8", "replace") if isinstance(meid, bytes) else meid
        sha = hashlib.sha256(payload).hexdigest()
        event("rmr_message", mtype=mtype, mtype_name=RMR_TYPES.get(mtype, "?"), sub_id=sub_id, meid=meid,
              length=len(payload), sha256=sha, seq=COUNTS[(mtype, sub_id)], source=s[rmr.RMR_MS_MSG_SOURCE])
        if mtype == 20010 and A1 is not None:
            response, ok = handle_policy_request(A1, payload, NAME)
            body = json.dumps(response).encode("utf-8")
            sbuf = rmr.rmr_alloc_msg(ctx, len(body), payload=body, gen_transaction_id=True, mtype=A1_POLICY_RESPONSE)
            sbuf = rmr.rmr_send_msg(ctx, sbuf)
            sent_state = rmr.message_summary(sbuf)[rmr.RMR_MS_MSG_STATE]
            rmr.rmr_free_msg(sbuf)
            event("a1_policy", status=response.get("status"), policy_type_id=response.get("policy_type_id"),
                  policy_instance_id=response.get("policy_instance_id"), applied=ok, response_rmr_state=sent_state,
                  effective=A1.effective_policy())
            continue
        if mtype == RDL_ACTION_PROPOSAL and ASSEMBLER is not None and _window_mark(payload):
            continue
        if mtype == RDL_ACTION_PROPOSAL and WINDOW is not None:
            relay = _relayed_outcome(payload)
            if relay is not None:
                # ACK/Failure que o E2Term entregou às proponentes (rotas 12041/12042 duplicadas no RtMgr)
                r_payload = bytes.fromhex(relay["payload_hex"])
                r_sha = hashlib.sha256(r_payload).hexdigest()
                r_meid = relay.get("meid") or meid
                event("rmr_message", mtype=relay["mtype"], mtype_name=RMR_TYPES.get(relay["mtype"], "?"), sub_id=None,
                      meid=r_meid, length=len(r_payload), sha256=r_sha, seq=None, source=s[rmr.RMR_MS_MSG_SOURCE],
                      relayed_by=relay.get("relayed_by"))
                handle_control_outcome(r_meid, relay["mtype"], r_payload, relayed_by=relay.get("relayed_by"))
                continue
            item = WINDOW.add(payload, time.monotonic(), meid)
            if item and item.get("xapp_id") and s[rmr.RMR_MS_MSG_SOURCE]:
                PROPOSER_SRC[item["xapp_id"]] = s[rmr.RMR_MS_MSG_SOURCE]   # destino do 30001 (resposta direta)
            event("proposal", accepted=item is not None, xapp_id=(item or {}).get("xapp_id"),
                  parameter=(item or {}).get("parameter"), value=(item or {}).get("value"),
                  priority=(item or {}).get("priority"), node_id=(item or {}).get("node_id"), sha256=sha)
            continue
        if mtype == 12050 and meid:
            if sub_id is not None and sub_id >= 0 and OWN_SUBID.get(meid) != sub_id:
                OWN_SUBID[meid] = sub_id
                event("own_subscription", meid=meid, sub_id=sub_id)
            track_kpm(meid, payload, sha)
        if mtype in (12041, 12042):
            handle_control_outcome(meid, mtype, payload, rmr_sub_id=sub_id)
        elif (mtype == 12050 and RC_ENABLED and RC_DECISION == "xapps" and meid
              and COUNTS[(mtype, sub_id)] >= RC_AFTER_INDICATIONS
              and XAPPS_CONTROLS.get(meid, 0) < RC_XAPPS_MAX_CONTROLS
              and pair_complete(LAST_KPM.get(meid, {}), RC_PAIR_WINDOW_S)):
            # malha fechada com xApps reais: uma decisão por Indication completa (KPM_t0), com o que chegou
            try:
                XAPPS_CONTROLS[meid] = XAPPS_CONTROLS.get(meid, 0) + 1
                send_control(rmr, ctx, meid, sha, COUNTS[(mtype, sub_id)])
            except Exception as exc:  # noqa: BLE001 - registra e segue recebendo KPM
                event("control_error", meid=meid, detail=f"{type(exc).__name__}: {exc}")
        elif (mtype == 12050 and RC_ENABLED and RC_DECISION == "multicell" and meid and not MULTICELL["done"]
              and multicell_ready()):
            MULTICELL["done"] = True
            try:
                send_multicell(rmr, ctx, meid, sha, COUNTS[(mtype, sub_id)])
            except Exception as exc:  # noqa: BLE001 - registra e segue recebendo KPM
                event("control_error", meid=meid, detail=f"{type(exc).__name__}: {exc}")
        elif (mtype == 12050 and RC_ENABLED and RC_DECISION not in ("xapps", "multicell", "window") and meid and meid not in CONTROL
              and COUNTS[(mtype, sub_id)] >= RC_AFTER_INDICATIONS
              and pair_complete(LAST_KPM.get(meid, {}), RC_PAIR_WINDOW_S)):
            try:
                send_control(rmr, ctx, meid, sha, COUNTS[(mtype, sub_id)])
            except Exception as exc:  # noqa: BLE001 - registra e segue recebendo KPM
                CONTROL[meid] = {"error": str(exc)}
                event("control_error", meid=meid, detail=f"{type(exc).__name__}: {exc}")
    rmr.rmr_free_msg(mbuf)
    rmr.rmr_close(ctx)


# ---------------------------------------------------------------------------
# Laço principal: nós E2 no E2Mgr
# ---------------------------------------------------------------------------

def load_backend_profile() -> None:
    global RC_PARAM_IDS
    if not BACKEND_PROFILE:
        return
    from src.e2.backends.testbed_profiles import load_profile, rc_slice_param_ids, summary
    profile = load_profile(BACKEND_PROFILE)
    RC_PARAM_IDS = rc_slice_param_ids(profile)
    event("backend_profile", **summary(profile))


def main() -> int:
    load_backend_profile()
    signal.signal(signal.SIGTERM, lambda *_: STOP.set())
    signal.signal(signal.SIGINT, lambda *_: STOP.set())
    event("start", name=NAME, version=VERSION, http_host=HTTP_HOST, rmr_host=RMR_HOST,
          e2mgr=E2MGR, submgr=SUBMGR, appmgr=APPMGR, ran_function_id=RAN_FUNCTION_ID,
          rc_control_enabled=RC_ENABLED, rc_ran_function_id=RC_RAN_FUNCTION_ID, rc_requestor_id=RC_REQUESTOR_ID,
          rc_after_indications=RC_AFTER_INDICATIONS, rc_slice_quotas=RC_QUOTAS, rc_decision=RC_DECISION,
          rc_scenario_file=RC_SCENARIO_FILE, rc_baseline_file=RC_BASELINE_FILE, rc_pair_window_s=RC_PAIR_WINDOW_S,
          decision_source=DECISION_SOURCE, src_commit=SRC_COMMIT)
    server = ThreadingHTTPServer(("0.0.0.0", HTTP_PORT), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    def rmr_guard():
        try:
            rmr_loop()
        except Exception as exc:  # noqa: BLE001 - sem RMR a sonda não serve: encerra e o k8s reinicia
            event("rmr_error", detail=f"{type(exc).__name__}: {exc}")
            STOP.set()

    trigger, action = encode_kpm()
    warm_up_decision()
    threading.Thread(target=rmr_guard, daemon=True).start()
    register()

    subs = {}      # meid -> subscription id
    attempts = {}  # meid -> tentativas na conexão atual
    status_seen = {}
    settling = Settling(SUBSCRIBE_DELAY_S)
    while not STOP.is_set():
        code, nodes = http("GET", f"{E2MGR}/v1/nodeb/states")
        if code != 200 or not isinstance(nodes, list):
            STOP.wait(2)
            continue
        for node in nodes:
            if node.get("inventoryName"):
                settling.seen(node["inventoryName"], node.get("connectionStatus") == "CONNECTED", time.monotonic())
        for node in nodes:
            meid, state = node.get("inventoryName"), node.get("connectionStatus")
            if not meid:
                continue
            if status_seen.get(meid) != state:
                event("e2_node_status", meid=meid, status=state, global_nb_id=node.get("globalNbId"))
                status_seen[meid] = state
            plmn = (node.get("globalNbId") or {}).get("plmnId")
            if plmn and len(plmn) == 6:
                PLMN[meid] = bytes.fromhex(plmn)
            if state == "CONNECTED" and meid not in subs and not settling.ready(time.monotonic()):
                continue
            if state == "CONNECTED" and meid not in subs and attempts.get(meid, 0) < 5:
                attempts[meid] = attempts.get(meid, 0) + 1
                sub_id = subscribe(meid, trigger, action)
                if sub_id:
                    subs[meid] = sub_id
                    ACTIVE_NODES.add(meid)
            elif state != "CONNECTED":
                attempts.pop(meid, None)
                CONTROL.pop(meid, None)   # próxima conexão (nova execução) recebe novo Control
                XAPPS_CONTROLS.pop(meid, None)
                if WINDOW is not None and meid in ACTIVE_NODES:
                    # propostas da execução anterior não decidem a próxima. Só na desconexão: um nó de outro cenário
                    # fica DISCONNECTED no E2Mgr, e esvaziar a cada volta perdia propostas da execução em andamento
                    WINDOW.drain()
                LAST_KPM.pop(meid, None)
                if meid in ACTIVE_NODES:
                    ACTIVE_NODES.discard(meid)
                    if ASSEMBLER is not None:
                        OWN_SUBID.pop(meid, None)
                        PENDING.pop(meid, None)
                        RUN["reset"] = RUN["reset"] or not ACTIVE_NODES   # fim da execução: o laço RMR fecha o decisor
                RAN_CLOCK.reset(meid)     # a próxima execução continua o relógio, sem voltar no tempo
                if meid in subs:
                    indications = {str(k[1]): v for k, v in COUNTS.items() if k[0] == 12050}
                    event("e2_node_disconnected", meid=meid, subscription_id=subs[meid],
                          indications_by_sub_id=indications)
                    unsubscribe(subs.pop(meid), meid)
        STOP.wait(1)

    for meid, sub_id in subs.items():
        unsubscribe(sub_id, meid)
    deregister()
    server.shutdown()
    event("stop")
    return 0


if __name__ == "__main__":
    sys.exit(main())
