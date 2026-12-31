# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""
Base comum das xApps do GreenRAN: amostra KPM normalizada por célula e fatia, perfil sazonal de carga,
política A1 da própria xApp e envio das propostas à RDL.

Entrada de KPM:
- ``normalize_kpm``: converte uma Indication KPM v3 decodificada (formato do ``src/e2/v3/codec.py``:
  ``{"node": {...}}`` ou ``{"ues": [...]}``) numa ``CellSample``. Os nomes das métricas vêm do perfil do
  backend (NORI, srsRAN ou OAI; ``src/e2/backends/testbed_profiles.py``).
- ``RicKpmSource``: subscrição E2SM-KPM pelo SubMgr do O-RAN SC e decodificação das Indications que
  chegam pelo RMR (12050). Escrito para o testbed; **não verificado** com RAN real.
"""

import json
import os
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from src.interfaces.a1_policy_receiver import A1PolicyManager
from src.interfaces.a1_rmr import A1_POLICY_REQUEST, A1_POLICY_RESPONSE, handle_policy_request

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT / "reference-xapps" / "common") not in sys.path:
    sys.path.insert(0, str(_ROOT / "reference-xapps" / "common"))
from rdl_transport import RdlTransport  # noqa: E402  RMR 30000 / 30001

RIC_INDICATION = 12050

# Nomes das métricas KPM no NORI (ns-3 + 5G-LENA); srsRAN e OAI sobrepõem pelo perfil do backend
DEFAULT_METRICS = {
    "prb_used": "RRU.PrbUsedDl", "prb_avail": "RRU.PrbAvailDl", "ue_thp_kbps": "DRB.UEThpDl",
    "ue_delay_ms": "DRB.RlcSduDelayDl", "ue_sst": "DRB.NetworkSlicing.SST", "ue_prb": "RRU.PrbUsedDl",
}


@dataclass
class SliceKpi:
    thp_mbps: float = 0.0
    delay_ms: Optional[float] = None
    prb_used: float = 0.0
    ues: int = 0


@dataclass
class UeKpi:
    """Medidas por UE: SINR da célula servidora e RSRP por célula medida (servidora e vizinhas)."""
    ue_id: str
    serving_cell: str
    sinr_db: Optional[float] = None
    rsrp_dbm: Dict[str, float] = field(default_factory=dict)
    thp_mbps: float = 0.0
    sst: Optional[int] = None     # fatia do UE, quando o KPM a traz (DRB.NetworkSlicing.SST)
    # grade de feixes (radio.gradeFeixes; docs/08 §4.4): feixe em uso e potência recebida em cada feixe medido
    beam_index: Optional[int] = None
    beam_rsrp_dbm: Dict[int, float] = field(default_factory=dict)


@dataclass
class CellSample:
    cell_id: str
    t: float
    load_pct: Optional[float] = None          # PRBs em uso / disponíveis, em %
    slices: Dict[int, SliceKpi] = field(default_factory=dict)
    ues: List[UeKpi] = field(default_factory=list)
    # potência de transmissão em vigor (dBm), quando o KPM a traz (malha fechada do ns-3: tx_power_dbm da célula);
    # None numa célula dormindo (CELL_STATE = 0) ou sem a medida
    tx_power_dbm: Optional[float] = None
    # margem do A3 em vigor (dB), com handover automático ajustável (RdlMroHandoverAlgorithm; docs/08 §10.17)
    a3_offset_db: Optional[float] = None
    # colunas ligadas da antena e o total dela, com feixe ajustável no cenário (BEAM_COLUMNS; docs/08 §4.4)
    beam_columns: Optional[float] = None
    beam_columns_max: Optional[float] = None

    @property
    def total_ues(self) -> int:
        if self.slices:
            return sum(s.ues for s in self.slices.values())
        return len(self.ues)

    @property
    def has_ue_signal(self) -> bool:
        """Há RSRP de vizinhas por UE (necessário para escolher destino pela cobertura)."""
        return any(len(u.rsrp_dbm) > 1 for u in self.ues)


def ue_slice(ue: Dict[str, Any], ue_sst: Optional[Dict[int, int]] = None) -> Optional[int]:
    """SST de um UE do KPM da malha fechada: o campo ``sst`` do KPM; sem ele, o mapa ``ue_sst`` (registros
    anteriores a 2026-11-21); sem os dois, None (fatias não separadas)."""
    sst = ue.get("sst")
    if isinstance(sst, (int, float)) and not isinstance(sst, bool):
        return int(sst)
    if ue_sst is not None:
        return int(ue_sst.get(int(ue["ue"]), 1))
    return None


def samples_from_closed_loop(kpm: Dict[str, Any], ue_sst: Optional[Dict[int, int]] = None) -> Dict[str, CellSample]:
    """
    Amostras por célula a partir do KPM da malha fechada (ns-3, ``rdl-nr-common.h``; docs/08 §3.1).
    As células são nomeadas ``gnb_<índice>``, como nos ``node_id`` das propostas.

    A fatia de cada UE vem do próprio KPM (campo ``sst`` por UE, como a medida DRB.NetworkSlicing.SST; o ns-3 a
    reporta desde 2026-11-21, ``RdlActuation::SetUeSst``). ``ue_sst`` (índice do UE -> SST, do closed_loop.json)
    só vale para registros antigos, sem o campo. O ns-3 não mede PRB por UE: a parcela de PRB
    de cada fatia (``SliceKpi.prb_used``) é aproximada pela vazão da fatia, ou seja, supõe a mesma
    eficiência espectral entre as fatias da célula (docs/08).
    """
    t = float(kpm["t"])
    gnb_of_cell = {int(c["cell_id"]): int(c["gnb"]) for c in kpm.get("cells", [])}
    out: Dict[str, CellSample] = {}
    for c in kpm.get("cells", []):
        util = c.get("prb_util")
        tx = c.get("tx_power_dbm")
        out[f"gnb_{c['gnb']}"] = CellSample(f"gnb_{c['gnb']}", t,
                                            load_pct=None if util is None else round(100.0 * float(util), 2),
                                            tx_power_dbm=None if tx is None or c.get("sleeping") else float(tx),
                                            a3_offset_db=None if c.get("a3_offset_db") is None else float(c["a3_offset_db"]))
    for u in kpm.get("ues", []):
        g = u.get("gnb")
        if not u.get("connected") or g is None or g < 0 or f"gnb_{g}" not in out:
            continue
        rsrp = {f"gnb_{gnb_of_cell[int(c)]}": float(v) for c, v in (u.get("rsrp_dbm") or {}).items()
                if int(c) in gnb_of_cell and v is not None}
        thp = float(u.get("thp_mbps") or 0.0)
        sst = ue_slice(u, ue_sst)
        out[f"gnb_{g}"].ues.append(UeKpi(str(u["ue"]), f"gnb_{g}", u.get("sinr_db"), rsrp, thp, sst))
        if sst is not None:
            s = out[f"gnb_{g}"].slices.setdefault(sst, SliceKpi())
            s.ues += 1
            s.thp_mbps += thp
            s.prb_used += thp                                  # parcela de PRB proporcional à vazão
            d = u.get("delay_ms")
            if isinstance(d, (int, float)):
                s.delay_ms = max(s.delay_ms or 0.0, float(d))
    return out


def normalize_kpm(cell_id: str, kpm: Dict[str, Any], t: Optional[float] = None,
                  metrics: Optional[Dict[str, str]] = None, previous: Optional[CellSample] = None) -> CellSample:
    """Funde uma Indication (formato 1 de nó ou 3 de UEs) na amostra da célula."""
    m = {**DEFAULT_METRICS, **(metrics or {})}
    sample = CellSample(cell_id, t if t is not None else time.time(),
                        load_pct=previous.load_pct if previous else None,
                        slices=dict(previous.slices) if previous else {})
    node = kpm.get("node")
    if node:
        used, avail = node.get(m["prb_used"]), node.get(m["prb_avail"])
        if isinstance(used, (int, float)) and isinstance(avail, (int, float)) and avail > 0:
            # PrbAvail no NORI é o número de PRBs livres; uso = usados / (usados + livres)
            sample.load_pct = round(100.0 * used / (used + avail), 2)
    ues = kpm.get("ues")
    if ues is not None:
        slices: Dict[int, SliceKpi] = {}
        sample.ues = []
        # Sinal por UE (opcional): só quando o perfil do backend dá os nomes. "ue_rsrp_prefix" é o prefixo
        # de uma medida por célula (por exemplo "RSRP.cell."), seguido do identificador da célula.
        sinr_key, rsrp_prefix = m.get("ue_sinr_db"), m.get("ue_rsrp_prefix")
        for ue in ues:
            meas = ue.get("measurements") or {}
            if sinr_key or rsrp_prefix:
                rsrp = {k[len(rsrp_prefix):]: float(v) for k, v in meas.items()
                        if rsrp_prefix and k.startswith(rsrp_prefix) and isinstance(v, (int, float))}
                sinr = meas.get(sinr_key) if sinr_key else None
                sample.ues.append(UeKpi(str(ue.get("ue_id")), cell_id,
                                        float(sinr) if isinstance(sinr, (int, float)) else None, rsrp,
                                        float(meas.get(m["ue_thp_kbps"]) or 0.0) / 1000.0))
            sst = int(meas.get(m["ue_sst"]) or 1)
            s = slices.setdefault(sst, SliceKpi())
            s.ues += 1
            s.thp_mbps += float(meas.get(m["ue_thp_kbps"]) or 0.0) / 1000.0
            s.prb_used += float(meas.get(m["ue_prb"]) or 0.0)
            d = meas.get(m["ue_delay_ms"])
            if isinstance(d, (int, float)):
                s.delay_ms = max(s.delay_ms or 0.0, float(d))
        sample.slices = slices
    return sample


class SeasonalProfile:
    """Carga esperada por hora do dia (24 faixas), média móvel exponencial por chave (célula)."""

    def __init__(self, alpha: float = 0.2):
        self.alpha = alpha
        self.bins: Dict[str, List[Optional[float]]] = {}

    def update(self, key: str, hour: int, value: float) -> None:
        b = self.bins.setdefault(key, [None] * 24)
        old = b[hour % 24]
        b[hour % 24] = value if old is None else (1 - self.alpha) * old + self.alpha * value

    def expected(self, key: str, hour: int, default: Optional[float] = None) -> Optional[float]:
        b = self.bins.get(key)
        return default if b is None or b[hour % 24] is None else b[hour % 24]

    def to_dict(self) -> Dict[str, List[Optional[float]]]:
        return {k: list(v) for k, v in self.bins.items()}


class GreenRanXApp:
    """Ciclo comum: observar KPM, ler a política A1 do próprio tipo, propor à RDL a cada período."""

    XAPP_ID = "greenran"
    A1_TYPE = ""
    DEFAULTS: Dict[str, Any] = {}

    def __init__(self, transport: Optional[RdlTransport] = None, period_s: float = 1.0,
                 clock: Callable[[], float] = time.time, rmr_port: int = 4560):
        self.transport = transport or RdlTransport(self.XAPP_ID, rmr_port=rmr_port)
        self.transport.on_result = self.on_result
        self.a1 = A1PolicyManager()
        self.period_s = period_s
        self.clock = clock
        self.samples: Dict[str, CellSample] = {}
        self.sent: List[Dict[str, Any]] = []
        self.results: List[Dict[str, Any]] = []
        self.running = False
        self._thread: Optional[threading.Thread] = None

    # ------------------------------------------------------------------ política A1 do próprio tipo
    def policy(self) -> Dict[str, Any]:
        merged = dict(self.DEFAULTS)
        for key, body in self.a1.active_policies.items():
            if key.startswith(f"{self.A1_TYPE}:"):
                merged.update(body)
        return merged

    def handle_a1(self, payload: bytes) -> Dict[str, Any]:
        response, _ = handle_policy_request(self.a1, payload, handler_id=self.XAPP_ID)
        return response

    # ------------------------------------------------------------------ entrada e saída
    def observe(self, sample: CellSample) -> None:
        self.samples[sample.cell_id] = sample

    def observe_kpm(self, cell_id: str, kpm: Dict[str, Any], metrics: Optional[Dict[str, str]] = None) -> CellSample:
        sample = normalize_kpm(cell_id, kpm, self.clock(), metrics, self.samples.get(cell_id))
        self.observe(sample)
        return sample

    def decide(self, now: float) -> List[Dict[str, Any]]:
        raise NotImplementedError

    def on_result(self, result: Dict[str, Any]) -> None:
        self.results.append(result)

    def step(self, now: Optional[float] = None) -> List[Dict[str, Any]]:
        proposals = self.decide(self.clock() if now is None else now)
        for p in proposals:
            self.transport.send(p)
            self.sent.append(p)
        return proposals

    # ------------------------------------------------------------------ execução
    def start(self) -> None:
        mode = self.transport.start()
        rmr = getattr(self.transport, "_rmr", None)
        if mode == "rmr" and rmr is not None:
            def a1_handler(rmr_xapp, summary, sbuf):
                try:
                    body = json.dumps(self.handle_a1(summary.get("payload") or b"")).encode()
                    rmr_xapp.rmr_send(body, A1_POLICY_RESPONSE)
                finally:
                    rmr_xapp.rmr_free(sbuf)
            rmr.register_callback(a1_handler, A1_POLICY_REQUEST)
        self.running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while self.running:
            self.step()
            time.sleep(self.period_s)

    def stop(self) -> None:
        self.running = False
        self.transport.stop()

    def status(self) -> Dict[str, Any]:
        return {"xapp_id": self.XAPP_ID, "policy": self.policy(), "cells": sorted(self.samples),
                "sent": len(self.sent), "rejections": len(self.results), "transport": self.transport.stats()}


class RicKpmSource:
    """Subscrição E2SM-KPM pelo SubMgr e decodificação das Indications que chegam à xApp (12050).

    Não verificado com RAN real: segue o mesmo caminho da kpm-probe (SubMgr REST + codec v3)."""

    def __init__(self, xapp: GreenRanXApp, submgr_url: str, nodes: List[str], ran_function_id: int,
                 period_ms: int = 1000, metrics: Optional[Dict[str, str]] = None):
        from src.infrastructure.subscription_manager import SubscriptionManager
        from src.e2.v3 import codec as v3
        self.xapp, self.nodes, self.ran_function_id, self.period_ms = xapp, nodes, ran_function_id, period_ms
        self.metrics = metrics
        self.submgr = SubscriptionManager(submgr_url=submgr_url)
        self.v3 = v3
        self.codec = v3.E2smCodec(download=os.getenv("XAPP_RDL_ASN1_DOWNLOAD", "false").lower() == "true")

    def subscribe(self) -> int:
        ok = 0
        for node in self.nodes:
            if self.submgr.request_kpm_subscription(meid=node, ran_function_id=self.ran_function_id,
                                                    period_ms=self.period_ms):
                ok += 1
        return ok

    def on_indication(self, rmr_xapp, summary, sbuf) -> None:
        try:
            meid = summary.get("meid") or "unknown"
            meid = meid.decode() if isinstance(meid, bytes) else meid
            pdu = self.v3.decode_e2ap_pdu(summary.get("payload") or b"")
            kpm = self.codec.kpm_decode_indication(pdu["indication_header"], pdu["indication_message"])
            self.xapp.observe_kpm(meid, kpm, self.metrics)
        except Exception:
            pass
        finally:
            rmr_xapp.rmr_free(sbuf)

    def attach(self) -> bool:
        rmr = getattr(self.xapp.transport, "_rmr", None)
        if rmr is None:
            return False
        rmr.register_callback(self.on_indication, RIC_INDICATION)
        return True


def load_neighbors(path: Optional[str] = None) -> Dict[str, List[str]]:
    """Vizinhança das células (mesmo formato de ``RDL_TOPOLOGY_FILE``)."""
    path = path or os.getenv("RDL_TOPOLOGY_FILE", "")
    if not path:
        return {}
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    out: Dict[str, List[str]] = {}
    for a, bs in (data.get("neighbors") or {}).items():
        for b in bs:
            out.setdefault(a, []).append(b)
            out.setdefault(b, []).append(a)
    return {k: sorted(set(v)) for k, v in out.items()}
