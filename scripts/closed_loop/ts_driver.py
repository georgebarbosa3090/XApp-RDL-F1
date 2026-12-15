#!/usr/bin/env python3
# Autor: George Barbosa
"""
Driver do Traffic Steering original (o-ran-sc/ric-app-ts, sem alteração) na malha fechada (docs/08 §4.3, E3).

O TS roda como processo, compilado contra o RMR e o xapp-frame-cpp do O-RAN SC (xapps-originais/ts/build.sh),
com o descritor original (controle por REST, ``ts_control_api: rest``) apontando para este adaptador. O adaptador
faz os papéis que, no RIC, são de outras xApps (decisão D3 do docs/08):

- **AD (anomalia, RMR 30003):** UEs conectados com vazão abaixo de ``anomaly_thp_mbps`` na janela;
- **QP (predição, RMR 30002):** para cada UE da lista que o TS envia (``TS_UE_LIST``, 30000), a vazão
  prevista por célula: na servidora, a vazão medida; nas vizinhas, a medida escalada pela capacidade de
  Shannon, com o SINR da vizinha estimado por SINR servidor + (RSRP vizinha − RSRP servidora);
- **destino do controle:** servidor HTTP que recebe o ``HandOff`` do TS e o converte em proposta HANDOVER
  do UE para a RDL;
- **A1 20008:** a política de limiar (``threshold``) é enviada ao TS no início (RMR 20010).

Rotas RMR separadas por processo (``RMR_SEED_RT``): o 30000 do TS vai só para o adaptador; a RDL da malha
fechada não usa RMR, então não há colisão com o 30000 dela (RDL_ACTION_PROPOSAL).
"""

from __future__ import annotations

import ctypes
import json
import math
import os
import queue
import socket
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional

from scripts.closed_loop.drivers import XAppDriver
from scripts.closed_loop.qp_ue import qp_context

TS_PORT = 4560    # fixa no ts_xapp; cada execução usa outra, trocada no bind() por librdl_porta.so
TS_ANOMALY_UPDATE, TS_QOE_PREDICTION, A1_POLICY_REQ, TS_UE_LIST, TS_ANOMALY_ACK = 30003, 30002, 20010, 30000, 30004


class _Mbuf(ctypes.Structure):
    _fields_ = [("state", ctypes.c_int), ("mtype", ctypes.c_int), ("len", ctypes.c_int),
                ("payload", ctypes.POINTER(ctypes.c_ubyte)), ("xaction", ctypes.POINTER(ctypes.c_ubyte)),
                ("sub_id", ctypes.c_int), ("tp_state", ctypes.c_int), ("tp_buf", ctypes.c_void_p),
                ("header", ctypes.c_void_p), ("id", ctypes.POINTER(ctypes.c_ubyte)), ("flags", ctypes.c_int),
                ("alloc_len", ctypes.c_int), ("ring", ctypes.c_void_p), ("rts_fd", ctypes.c_int),
                ("cookie", ctypes.c_int)]


class Rmr:
    """RMR do O-RAN SC (librmr_si) por ctypes: envio e recepção com tabela de rotas estática."""

    def __init__(self, lib: str, port: int, seed_rt: str):
        os.environ["RMR_SEED_RT"] = seed_rt
        os.environ["RMR_RTG_SVC"] = "-1"
        self.lib = ctypes.CDLL(lib)
        L = self.lib
        L.rmr_init.restype = ctypes.c_void_p
        L.rmr_init.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
        L.rmr_ready.argtypes = [ctypes.c_void_p]
        L.rmr_alloc_msg.restype = ctypes.POINTER(_Mbuf)
        L.rmr_alloc_msg.argtypes = [ctypes.c_void_p, ctypes.c_int]
        L.rmr_send_msg.restype = ctypes.POINTER(_Mbuf)
        L.rmr_send_msg.argtypes = [ctypes.c_void_p, ctypes.POINTER(_Mbuf)]
        L.rmr_torcv_msg.restype = ctypes.POINTER(_Mbuf)
        L.rmr_torcv_msg.argtypes = [ctypes.c_void_p, ctypes.POINTER(_Mbuf), ctypes.c_int]
        L.rmr_free_msg.argtypes = [ctypes.POINTER(_Mbuf)]
        L.rmr_close.argtypes = [ctypes.c_void_p]
        self.ctx = L.rmr_init(f"{port}".encode(), 4096, 0)
        if not self.ctx:
            raise RuntimeError("rmr_init falhou")
        t0 = time.time()
        while not L.rmr_ready(self.ctx):
            if time.time() - t0 > 20:
                raise RuntimeError("RMR não ficou pronto (tabela de rotas)")
            time.sleep(0.1)

    def send(self, mtype: int, payload: bytes, retries: int = 50) -> bool:
        L = self.lib
        m = L.rmr_alloc_msg(self.ctx, max(len(payload), 64) + 16)
        m.contents.mtype, m.contents.sub_id = mtype, -1
        ctypes.memmove(m.contents.payload, payload, len(payload))
        m.contents.len = len(payload)
        for _ in range(retries):
            m = L.rmr_send_msg(self.ctx, m)
            if m and m.contents.state == 0:
                L.rmr_free_msg(m)
                return True
            if not m or m.contents.state != 10:    # 10 = RMR_ERR_RETRY
                break
            time.sleep(0.02)
        if m:
            L.rmr_free_msg(m)
        return False

    def recv(self, timeout_ms: int):
        m = self.lib.rmr_torcv_msg(self.ctx, None, timeout_ms)
        if not m:
            return None
        out = None
        if m.contents.state == 0:
            out = (m.contents.mtype, bytes(ctypes.string_at(m.contents.payload, m.contents.len)))
        self.lib.rmr_free_msg(m)
        return out

    def close(self) -> None:
        self.lib.rmr_close(self.ctx)


def portas_em_escuta(porta: int, tabelas=("/proc/net/tcp", "/proc/net/tcp6")) -> int:
    """Quantos sockets TCP escutam na porta nesta rede (com SO_REUSEPORT pode haver mais de um)."""
    n = 0
    for tab in tabelas:
        try:
            linhas = Path(tab).read_text(encoding="ascii").splitlines()[1:]
        except OSError:
            continue
        for campos in (x.split() for x in linhas):
            n += campos[3] == "0A" and int(campos[1].rsplit(":", 1)[1], 16) == porta
    return n


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class TsOriginalDriver(XAppDriver):
    """O ric-app-ts original no laço, com o adaptador fazendo AD, QP e o destino REST do controle."""

    name = "original:traffic_steering"

    def __init__(self, workdir: str, prefix: Optional[str] = None, threshold_pct: int = 5,
                 anomaly_thp_mbps: float = 0.2, priority: int = 80, wait_s: float = 0.25,
                 min_observation_s: float = 1.0, anomaly_mode: str = "absoluto", anomaly_drop: float = 0.5,
                 anomaly_alpha: float = 0.2, anomaly_frac: float = 0.5, anomaly_window_s: float = 1.0,
                 ue_offered_mbps: Optional[Dict[int, float]] = None, qp_mode: str = "emulado",
                 ad_qp_models: Optional[str] = None, qp_ue_model: Optional[str] = None,
                 ad_derivado_model: Optional[str] = None, qp_margem: str = "nenhuma"):
        base = Path(os.environ.get("XAPPS_ORIGINAIS", os.path.expanduser("~/xapps-originais")))
        self.prefix = Path(prefix or base / "install")
        self.binary = base / "build-ts" / "src" / "ts_xapp" / "ts_xapp"
        self.workdir = Path(workdir)
        self.threshold_pct, self.anomaly_thp, self.priority, self.wait_s = threshold_pct, anomaly_thp_mbps, priority, wait_s
        self.min_observation_s = min_observation_s   # antes disso não há tráfego: todo UE pareceria anômalo
        # AD emulado (D3). "oferta" (pré-registro 11): a vazão entregue ao UE na janela deslizante de
        # anomaly_window_s fica abaixo de anomaly_frac × a taxa oferecida pela aplicação do cenário
        # (--ueGroups/--packetSize). "absoluto": vazão < anomaly_thp_mbps. "relativo": vazão < anomaly_drop ×
        # média móvel da própria vazão do UE.
        # "ad_original" (docs/08 §10.18): o AD original do O-RAN SC (ric-app-ad), com o modelo treinado nas execuções
        # de aquecimento, decide as anomalias; qp_mode "original": o QP original (ric-app-qp) faz as predições. Os
        # dois rodam no processo auxiliar ad_qp_server.py (venv do Python 3.11, versões da época dos originais).
        # "ad_derivado" (docs/08 §A.7): AD derivado do autor, com contexto temporal e rótulo real; não é o original
        if anomaly_mode not in ("oferta", "absoluto", "relativo", "ad_original", "ad_derivado"):
            raise ValueError(f"anomaly_mode {anomaly_mode!r}: use oferta | absoluto | relativo | ad_original")
        # qp_mode "ue" (docs/08 §A.6): QP por UE, melhoria sugerida pelo autor — regressão da vazão que o UE teria em
        # cada célula (RSRP, RSRQ, carga, UEs, oferta), no lugar da previsão do tráfego da célula do QP original
        if qp_mode not in ("emulado", "original", "ue"):
            raise ValueError(f"qp_mode {qp_mode!r}: use emulado | original | ue")
        self.qp_mode = qp_mode
        # qp_margem "conformal" (alternativa 1 do relatório "TS, AD e QP"; melhoria sugerida pelo autor): o QP por UE
        # entrega ao TS, nas vizinhas, o limite inferior conformal da vazão; exige qp_mode "ue" e modelo calibrado
        # (qp_ue.py calibrar). O TS continua o original
        if qp_margem not in ("nenhuma", "conformal"):
            raise ValueError(f"qp_margem {qp_margem!r}: use nenhuma | conformal")
        if qp_margem == "conformal" and qp_mode != "ue":
            raise ValueError("qp_margem conformal exige qp_mode ue")
        self.qp_margem = qp_margem
        self.last_qp: Dict[str, Any] = {}     # última previsão entregue ao TS por UE (vai à proposta: alternativa 2)
        root = Path(__file__).resolve().parents[2]
        self.ad_qp_models = Path(ad_qp_models) if ad_qp_models else root / "experiments" / "training" / "ad_qp"
        if not self.ad_qp_models.is_absolute():
            self.ad_qp_models = root / self.ad_qp_models
        self.ad_derivado_model = (Path(ad_derivado_model) if ad_derivado_model
                                  else root / "experiments" / "training" / "ad_derivado")
        if not self.ad_derivado_model.is_absolute():
            self.ad_derivado_model = root / self.ad_derivado_model
        self.qp_ue_model = Path(qp_ue_model) if qp_ue_model else root / "experiments" / "training" / "qp_ue"
        if not self.qp_ue_model.is_absolute():
            self.qp_ue_model = root / self.qp_ue_model
        self.ad_qp: Optional[subprocess.Popen] = None
        # A taxa oferecida vem do HELLO do ns-3 (ue_offered_mbps, soma dos UdpClient por UE); a calculada pelo
        # catálogo (--ueGroups) fica como reserva. Sem nenhuma das duas, on_hello recusa o modo "oferta".
        self.offered_source = "catalogo" if ue_offered_mbps else ""
        self.anomaly_mode, self.anomaly_drop, self.anomaly_alpha = anomaly_mode, anomaly_drop, anomaly_alpha
        self.anomaly_frac, self.anomaly_window_s = anomaly_frac, anomaly_window_s
        self.offered = {str(k): float(v) for k, v in (ue_offered_mbps or {}).items()}
        self.thp_ema: Dict[str, float] = {}
        self.thp_hist: Dict[str, List[float]] = {}
        self.posts: "queue.Queue[Dict[str, Any]]" = queue.Queue()
        self.log: List[Dict[str, Any]] = []
        self.proc = None
        self.rmr: Optional[Rmr] = None
        self.http: Optional[HTTPServer] = None
        self.gnb_of_cell: Dict[int, int] = {}
        self._seq = 0

    # ------------------------------------------------------------------ ciclo de vida
    def _set_offered(self, hello: Dict[str, Any]) -> None:
        """Taxa oferecida por UE: a do HELLO do ns-3 tem precedência sobre a calculada pelo catálogo."""
        if hello.get("ue_offered_mbps"):
            self.offered = {str(k): float(v) for k, v in hello["ue_offered_mbps"].items()}
            self.offered_source = "ns3_hello"
        if self.anomaly_mode == "oferta" and not self.offered:
            raise ValueError("anomaly_mode oferta exige a taxa oferecida por UE (HELLO do ns-3 ou --ueGroups)")

    def on_hello(self, hello: Dict[str, Any]) -> None:
        self.workdir.mkdir(parents=True, exist_ok=True)
        self.gnb_of_cell = {int(g["cell_id"]): int(g["gnb"]) for g in hello["gnbs"]}
        self._set_offered(hello)
        print(f"[ts-original] taxa oferecida: {len(self.offered)} UEs, fonte {self.offered_source or 'nenhuma'}",
              flush=True)
        posts = self.posts

        class H(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                try:
                    posts.put(json.loads(body))
                except ValueError:
                    pass
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"status": "accepted"}')

            def log_message(self, *a):
                pass

        http_port, rmr_port, ts_port = _free_port(), _free_port(), _free_port()
        self.http = HTTPServer(("127.0.0.1", http_port), H)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        # descritor original com o destino do controle REST apontando para o adaptador
        desc = json.loads((Path(__file__).resolve().parents[2] / "third_party" / "xapps" / "ric-app-ts" /
                           "xapp-descriptor" / "config-file.json").read_text(encoding="utf-8"))
        desc["controls"] = {"ts_control_api": "rest", "ts_control_ep": f"http://127.0.0.1:{http_port}/handoff"}
        (self.workdir / "config-file.json").write_text(json.dumps(desc, indent=2), encoding="utf-8")
        ts_rt = self.workdir / "ts_routes.rt"
        ts_rt.write_text(f"newrt|start\nrte|{TS_UE_LIST}|127.0.0.1:{rmr_port}\nnewrt|end\n", encoding="utf-8")
        ad_rt = self.workdir / "adapter_routes.rt"
        ad_rt.write_text("newrt|start\n" + "".join(f"rte|{m}|127.0.0.1:{ts_port}\n" for m in
                                                   (TS_ANOMALY_UPDATE, TS_QOE_PREDICTION, A1_POLICY_REQ)) +
                         "newrt|end\n", encoding="utf-8")
        env = dict(os.environ, RMR_SEED_RT=str(ts_rt), RMR_RTG_SVC="-1", XAPP_DESCRIPTOR_PATH=str(self.workdir),
                   LD_LIBRARY_PATH=f"{self.prefix / 'lib'}:{os.environ.get('LD_LIBRARY_PATH', '')}")
        so_porta = self.prefix / "lib" / "librdl_porta.so"
        if not so_porta.exists():
            raise FileNotFoundError(f"{so_porta} não encontrada (rode SO_PORTA=1 bash xapps-originais/ts/build.sh): sem ela, "
                                    "execuções simultâneas misturam as mensagens do TS")
        env.update(LD_PRELOAD=str(so_porta), RDL_PORTA_DE=str(TS_PORT), RDL_PORTA_PARA=str(ts_port))
        self.proc = subprocess.Popen([str(self.binary)], cwd=self.workdir, env=env,
                                     stdout=open(self.workdir / "ts_stdout.log", "w"), stderr=subprocess.STDOUT)
        lib = next((p for p in (self.prefix / "lib" / "librmr_si.so", self.binary.parents[3] / "build-rmr" / "librmr_si.so")
                    if p.exists()), None)
        if lib is None:
            raise FileNotFoundError("librmr_si.so não encontrada (rode xapps-originais/ts/build.sh)")
        self.rmr = Rmr(str(lib), rmr_port, str(ad_rt))
        prazo = time.time() + 15.0  # o TS sobe o listener RMR
        while not portas_em_escuta(ts_port) and time.time() < prazo and self.proc.poll() is None:
            time.sleep(0.1)
        time.sleep(1.0)
        for nome, porta in (("TS", ts_port), ("adaptador", rmr_port)):
            if portas_em_escuta(porta) != 1:
                raise RuntimeError(f"porta RMR {porta} ({nome}) com {portas_em_escuta(porta)} processos em escuta; esperado 1")
        policy = {"operation": "CREATE", "policy_type_id": 20008, "policy_instance_id": "ts-limiar",
                  "payload": {"threshold": self.threshold_pct}}
        self.rmr.send(A1_POLICY_REQ, json.dumps(policy).encode())
        if self.anomaly_mode in ("ad_original", "ad_derivado") or self.qp_mode in ("original", "ue"):
            if not (self.ad_qp_models / "manifest.json").exists():
                raise FileNotFoundError(f"modelos do AD/QP não treinados em {self.ad_qp_models} (docs/08 §10.18)")
            py = os.environ.get("AD_QP_PYTHON", os.path.expanduser("~/.venvs/oransc-aiml/bin/python"))
            server = Path(__file__).resolve().parent / "ad_qp_server.py"
            cmd = [py, str(server), "--models", str(self.ad_qp_models)]
            if self.anomaly_mode == "ad_derivado":
                if not (self.ad_derivado_model / "manifest.json").exists():
                    raise FileNotFoundError(f"AD derivado não treinado em {self.ad_derivado_model} (docs/08 §A.7)")
                cmd += ["--ad-derivado", str(self.ad_derivado_model / "ad_derivado.joblib")]
            if self.qp_mode == "ue":
                if not (self.qp_ue_model / "manifest.json").exists():
                    raise FileNotFoundError(f"QP por UE não treinado em {self.qp_ue_model} (qp_ue.py, docs/08 §A.6)")
                if self.qp_margem == "conformal" and not json.loads(
                        (self.qp_ue_model / "manifest.json").read_text(encoding="utf-8")).get("conformal"):
                    raise ValueError(f"qp_margem conformal: modelo em {self.qp_ue_model} sem calibração (qp_ue.py calibrar)")
                cmd += ["--qp-ue", str(self.qp_ue_model / "qp_ue.joblib")]
            self.ad_qp = subprocess.Popen(cmd,
                                          stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                          stderr=open(self.workdir / "ad_qp_stderr.log", "w"), text=True, bufsize=1)
            self._ad_qp_call({"op": "hello", "hello": hello})
            # proveniência no cabeçalho do log da execução: qual treino (manifest.json) e qual modelo do AD
            import hashlib
            man_path = self.ad_qp_models / "manifest.json"
            man = json.loads(man_path.read_text(encoding="utf-8"))
            self.provenance = {"anomaly_mode": self.anomaly_mode, "qp_mode": self.qp_mode,
                               "manifest_sha256": hashlib.sha256(man_path.read_bytes()).hexdigest(),
                               "ad_model_sha256": man.get("ad", {}).get("files", {}).get("model"),
                               "ad_valid_f1_macro": man.get("ad", {}).get("valid_f1_macro"),
                               "qp_models": {c: v.get("model") for c, v in man.get("qp", {}).get("cells", {}).items()}}
            if self.qp_mode == "ue":
                ue_man = json.loads((self.qp_ue_model / "manifest.json").read_text(encoding="utf-8"))
                self.provenance["qp_ue"] = {"melhoria": "sugerida pelo autor (docs/08 §A.6 e §7)",
                                            "schema": ue_man.get("schema"),
                                            "model_sha256": ue_man.get("model_sha256"),
                                            "valid_mae_mbps": ue_man.get("valid_mae_mbps"),
                                            "qp_margem": self.qp_margem, "conformal": ue_man.get("conformal")}
            if self.anomaly_mode == "ad_derivado":
                d_man = json.loads((self.ad_derivado_model / "manifest.json").read_text(encoding="utf-8"))
                self.provenance["ad_derivado"] = {"melhoria": "sugerida pelo autor (docs/08 §A.7)",
                                                  "model_sha256": d_man.get("model_sha256"),
                                                  "valid_f1": d_man.get("valid_f1"), "threshold": d_man.get("threshold")}

    def _ad_qp_call(self, msg: Dict[str, Any]) -> Dict[str, Any]:
        """Uma pergunta ao processo do AD/QP originais (uma linha JSON de ida, uma de volta)."""
        self.ad_qp.stdin.write(json.dumps(msg) + "\n")
        self.ad_qp.stdin.flush()
        line = self.ad_qp.stdout.readline()
        if not line:
            raise RuntimeError(f"ad_qp_server terminou (ver {self.workdir / 'ad_qp_stderr.log'})")
        return json.loads(line)

    def _qp_original(self, uid: str) -> Dict[str, Any]:
        """Predição do QP original para o TS. O QP responde [UL, DL] por célula (ordem de thptparam no qp_config.ini) e o
        TS lê o primeiro valor como descida (PredictionHandler::Uint): o adaptador entrega [DL, UL], com as células com o
        identificador numérico do ns-3 e valores inteiros não negativos (o TS só aceita Uint)."""
        pred = self._ad_qp_call({"op": "predict", "ues": [uid]})["pred"].get(uid, {})
        cells = {}
        for cid, vals in pred.items():
            ul, dl = (vals + [None, None])[:2]
            cells[cid.lstrip("c").split("/")[0]] = [max(0, int(dl or 0)), max(0, int(ul or 0))]   # "c1/S13" -> "1"
        return {uid: cells}

    @property
    def stdout_log(self) -> Path:
        """Log do processo do TS (o orquestrador o copia para logs/ da execução)."""
        return self.workdir / "ts_stdout.log"

    def close(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        if self.http:
            self.http.shutdown()
        if self.rmr:
            self.rmr.close()
        if self.ad_qp and self.ad_qp.poll() is None:
            self.ad_qp.stdin.close()
            try:
                self.ad_qp.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.ad_qp.kill()

    # ------------------------------------------------------------------ janela
    @staticmethod
    def _cap(sinr_db: float) -> float:
        return math.log2(1.0 + 10 ** (sinr_db / 10.0))

    def _prediction(self, u: Dict[str, Any]) -> Dict[str, Any]:
        serv = str(u["cell_id"])
        rsrp = {str(c): float(v) for c, v in (u.get("rsrp_dbm") or {}).items() if v is not None}
        thp_kbps = max(1, int(round(float(u.get("thp_mbps") or 0.0) * 1000)))
        cells = {serv: [thp_kbps, 0]}                     # a primeira célula é a servidora (regra do TS)
        sinr = u.get("sinr_db")
        if sinr is not None and serv in rsrp:
            base = self._cap(float(sinr))
            for c, r in rsrp.items():
                if c != serv and base > 0:
                    cells[c] = [max(0, int(round(thp_kbps * self._cap(float(sinr) + r - rsrp[serv]) / base))), 0]
        return {str(u["ue"]): cells}

    def _anomalous(self, ues: Dict[str, Dict[str, Any]], window_s: float = 0.2) -> List[str]:
        out = []
        n_hist = max(1, int(round(self.anomaly_window_s / window_s)))
        for uid, u in ues.items():
            if u.get("thp_mbps") is None:
                continue
            thp = float(u["thp_mbps"])
            if self.anomaly_mode == "oferta":
                hist = self.thp_hist.setdefault(uid, [])
                hist.append(thp)
                del hist[:-n_hist]
                offered = self.offered.get(uid)
                if offered and len(hist) == n_hist and sum(hist) / n_hist < self.anomaly_frac * offered:
                    out.append(uid)
                continue
            if self.anomaly_mode == "absoluto":
                if thp < self.anomaly_thp:
                    out.append(uid)
                continue
            ema = self.thp_ema.get(uid)
            if ema is not None and ema > 0 and thp < self.anomaly_drop * ema:
                out.append(uid)
            self.thp_ema[uid] = thp if ema is None else (1 - self.anomaly_alpha) * ema + self.anomaly_alpha * thp
        return out

    def on_kpm(self, kpm: Dict[str, Any]) -> List[Dict[str, Any]]:
        t = float(kpm["t"])
        props: List[Dict[str, Any]] = []
        if self.proc is None or self.proc.poll() is not None:
            raise RuntimeError(f"ts_xapp não está rodando (ver {self.workdir / 'ts_stdout.log'})")
        # o AD/QP originais guardam todo relatório, desde a primeira janela (o histórico do CAUSE e do VAR)
        ad_out = self._ad_qp_call({"op": "window", "kpm": kpm}) if self.ad_qp else None
        if t < self.min_observation_s:
            return props
        ues = {str(u["ue"]): u for u in kpm.get("ues", []) if u.get("connected")}
        if self.anomaly_mode == "ad_derivado":
            ad = [a for a in ad_out.get("anomalies_derivado", []) if str(a.get("ue-id")) in ues]
            if not ad:
                return props
        elif self.anomaly_mode == "ad_original":
            # mensagem 30003 como o main.py do AD a envia: [ue-id, time, Degradation] das linhas com Anomaly == 1
            ad = [a for a in ad_out.get("anomalies", []) if str(a.get("ue-id")) in ues]
            if not ad:
                return props
        else:
            anomalous = self._anomalous(ues, float(kpm.get("window") or 0.2))
            if not anomalous:
                return props
            ad = [{"du-id": 1010, "ue-id": uid, "measTimeStampRf": int(t * 1000), "Degradation": "RSRP RSSINR"}
                  for uid in anomalous]
        self.rmr.send(TS_ANOMALY_UPDATE, json.dumps(ad).encode())
        # degradação que o AD apontou para cada UE (docs/08 §A.5): vai na proposta de handover como contexto, para a
        # observação das famílias da RDL-N2 com HANDOVER; não muda a decisão do TS
        ad_by_ue = {str(a.get("ue-id")): str(a.get("Degradation") or "") for a in ad}
        deadline = time.time() + 2.0
        answered = False
        while time.time() < deadline:
            got = self.rmr.recv(100)
            if got is None:
                if answered:
                    break
                continue
            mtype, payload = got
            if mtype == TS_UE_LIST:
                for uid in json.loads(payload.decode()).get("UEPredictionSet", []):
                    if uid in ues:
                        if self.qp_mode == "original":
                            pred = self._qp_original(uid)
                            self.last_qp[uid] = (pred.get(uid, {}), None)
                        elif self.qp_mode == "ue":
                            got_ue = self._ad_qp_call({"op": "predict_ue", "ues": [uid],
                                                       "conservador": self.qp_margem == "conformal"})
                            pred = {uid: got_ue.get("pred", {}).get(uid, {})}
                            cells = ((got_ue.get("detalhe") or {}).get(uid) or {}).get("cells") or {}
                            # o contexto da RDL-N2 leva a previsão pontual e o limite inferior, não o valor rebaixado
                            # entregue ao TS
                            self.last_qp[uid] = ({c: [v["mbps"] * 1000.0, 0] for c, v in cells.items()},
                                                 {c: (None if v.get("low_mbps") is None else v["low_mbps"] * 1000.0)
                                                  for c, v in cells.items()})
                        else:
                            pred = self._prediction(ues[uid])
                            self.last_qp[uid] = (pred.get(uid, {}), None)
                        self.rmr.send(TS_QOE_PREDICTION, json.dumps(pred).encode())
                answered = True
                deadline = time.time() + self.wait_s       # tempo para o TS decidir e chamar o REST
        while True:
            try:
                post = self.posts.get(timeout=self.wait_s if answered else 0.0)
            except queue.Empty:
                break
            prop = self._to_proposal(post, t)
            if prop is not None and str(prop["ue"]) in self.last_qp:
                # previsão que o TS usou (alternativa 2): contexto da proposta para a observação da RDL-N2
                cells_kbps, lows = self.last_qp[str(prop["ue"])]
                qp = qp_context(cells_kbps, str(post.get("fromCell")), str(post.get("toCell")),
                                self.offered.get(str(prop["ue"])), lows,
                                fonte=self.qp_mode + ("+conformal" if self.qp_margem == "conformal" else ""))
                if qp is not None:
                    prop["qp"] = qp
            if prop is not None and str(prop["ue"]) in ad_by_ue:
                prop["ad"] = {"degradation": ad_by_ue[str(prop["ue"])],
                              "source": "ad_original" if self.anomaly_mode == "ad_original" else self.anomaly_mode}
            self.log.append({"t": t, "ctrl": post, "proposal": prop})
            if prop:
                props.append(prop)
        return props

    def _to_proposal(self, post: Dict[str, Any], t: float) -> Optional[Dict[str, Any]]:
        try:
            src, dst, ue = int(post["fromCell"]), int(post["toCell"]), int(post["ue"])
        except (KeyError, ValueError, TypeError):
            return None
        if src not in self.gnb_of_cell or dst not in self.gnb_of_cell:
            return None
        self._seq += 1
        return {"t": t, "xapp_id": "traffic_steering", "gnb": self.gnb_of_cell[src], "parameter": "HANDOVER",
                "value": float(self.gnb_of_cell[dst]), "priority": self.priority, "ue": ue,
                "id": f"traffic_steering-g{self.gnb_of_cell[src]}-HANDOVER-{t:.3f}-{self._seq}", "xapp_impl": "original"}
