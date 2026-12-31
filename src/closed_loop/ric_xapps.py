# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""
O que as xApps e o rApp RO precisam no Near-RT RIC real com o NORI v3.00 (decisão por janela), e que na malha nativa
vinha pronto no KPM do orquestrador:

- ``samples_from_nori``: KPM E2SM v3 de todos os nós de uma janela -> amostras por célula (``gnb_<índice>``), nas
  unidades das xApps;
- ``RanState``: estado em vigor de cada célula (margem do A3, potência, célula dormindo). O KPM não o traz: parte do
  arquivo do cenário e muda só com o ACK do RIC Control. A RDL o grava no SDL e as xApps o leem;
- ``SlaMeter``: vazão, atraso e oferta da fatia eMBB, o KPI que o rApp RO usa no SLA;
- ``NativeKpm``: o mesmo KPM no formato da malha nativa, que as políticas das famílias da RDL-N2 observam.
"""

from __future__ import annotations

from collections import deque
from typing import Any, Deque, Dict, List, Optional, Set, Tuple

from src.closed_loop.multicell_loop import cell_of_meid, gnb_index_of_cell
from src.greenran.common import CellSample, SliceKpi, UeKpi

RSRP_PREFIX = "RF.RSRP.cell."
BEAM_PREFIX = "RF.L1RSRP.beam."      # potência recebida nos melhores feixes da grade e no em uso (patch 0013)
MRO_ALGORITHM = "ns3::NoriRdlMroHandoverAlgorithm"
DEFAULT_A3_DB = 3.0        # OffsetDb padrão do NoriRdlMroHandoverAlgorithm (patch 0002)
DEFAULT_TX_DBM = 4.0       # TxPower padrão do NrGnbPhy (5G-LENA), impresso pelo nori-nli
HEADER_BYTES = 30          # IPv4, UDP e PDCP (20 + 8 + 2): DRB.UEThpDl conta, a vazão da aplicação não


def _num(value: Any) -> Optional[float]:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def ue_delay_ms(meas: Dict[str, Any]) -> Optional[float]:
    """DRB.RlcSduDelayDl vem em 0,1 ms (3GPP TS 28.552)."""
    d = _num(meas.get("DRB.RlcSduDelayDl"))
    return None if d is None else d / 10.0


def samples_from_nori(kpm: Dict[str, Dict[str, Any]], t_s: float,
                      cells: Optional[Dict[str, Dict[str, Any]]] = None) -> Dict[str, CellSample]:
    """``kpm``: nome do nó no E2Mgr -> ``{"node": {...}, "ues": [...]}``; ``cells``: ``RanState.cells``.

    A carga vem de RRU.PrbTotDl (%): na v3.00, RRU.PrbAvailDl é o total de PRBs da célula, não os livres."""
    names = {}
    for meid in kpm:
        cell = cell_of_meid(meid)
        if cell is not None and cell >= 1:
            names[meid] = (cell, f"gnb_{gnb_index_of_cell(cell)}")
    by_cell = {cell: name for cell, name in names.values()}
    out: Dict[str, CellSample] = {}
    for meid, (_, name) in sorted(names.items(), key=lambda x: x[1][0]):
        state = (cells or {}).get(name) or {}
        sample = CellSample(name, t_s, load_pct=_num((kpm[meid].get("node") or {}).get("RRU.PrbTotDl")),
                            tx_power_dbm=None if state.get("sleeping") else _num(state.get("tx_power_dbm")),
                            a3_offset_db=_num(state.get("a3_offset_db")),
                            beam_columns=None if state.get("sleeping") else _num(state.get("beam_columns")),
                            beam_columns_max=_num(state.get("beam_columns_max")))
        for ue in kpm[meid].get("ues") or []:
            meas = ue.get("measurements") or {}
            rsrp = {}
            for key, value in meas.items():
                cell = key[len(RSRP_PREFIX):] if key.startswith(RSRP_PREFIX) else ""
                if cell.isdigit() and int(cell) in by_cell and _num(value) is not None:
                    rsrp[by_cell[int(cell)]] = float(value)
            beam = _num(meas.get("RF.serving.BeamIndex"))
            beams = {int(k[len(BEAM_PREFIX):]): float(v) for k, v in meas.items()
                     if k.startswith(BEAM_PREFIX) and k[len(BEAM_PREFIX):].isdigit() and _num(v) is not None}
            thp = (_num(meas.get("DRB.UEThpDl")) or 0.0) / 1000.0
            sst = int(_num(meas.get("DRB.NetworkSlicing.SST")) or 1)
            sample.ues.append(UeKpi(str(ue["ue_id"]), name, _num(meas.get("RF.serving.RSSINR")), rsrp, thp, sst,
                                    None if beam is None else int(beam), beams))
            s = sample.slices.setdefault(sst, SliceKpi())
            s.ues += 1
            s.thp_mbps += thp
            s.prb_used += _num(meas.get("RRU.PrbUsedDl")) or 0.0
            delay = ue_delay_ms(meas)
            if delay is not None:
                s.delay_ms = max(s.delay_ms or 0.0, delay)
        out[name] = sample
    return out


class RanState:
    """Estado das células. ``repo``: ``SdlRepository`` no namespace ``NAMESPACE``; um por RIC."""

    NAMESPACE = "rdl-ran-state"
    FIELDS = {"A3_OFFSET": "a3_offset_db", "TX_POWER": "tx_power_dbm", "PRB_QUOTA": "prb_quota",
              "SCHEDULER_WEIGHT": "scheduler_weight", "BEAM_COLUMNS": "beam_columns"}

    def __init__(self, scenario: Dict[str, Any], repo: Any = None) -> None:
        handover = scenario.get("handover") or {}
        # sem o algoritmo de margem ajustável não há o que a MRO mudar
        a3 = float((handover.get("atributos") or {}).get("OffsetDb", DEFAULT_A3_DB)) \
            if handover.get("tipo") == MRO_ALGORITHM else None
        radio = scenario.get("radio") or {}
        power = radio.get("potenciaDbm", DEFAULT_TX_DBM)
        # sem radio.colunasAtivas a antena não tem feixe ajustável (patch 0012), e a Beamformer não propõe
        beam = {"beam_columns": float(radio["colunasAtivas"]), "beam_columns_max": float(radio["antenaGnb"][1])} \
            if radio.get("colunasAtivas") else {}
        self.cells: Dict[str, Dict[str, Any]] = {
            f"gnb_{i}": {"a3_offset_db": a3, "tx_power_dbm": float(g.get("potenciaDbm", power)), "sleeping": False,
                         "prb_quota": 100.0, "scheduler_weight": None, **beam}      # sem teto e sem peso até o primeiro controle
            for i, g in enumerate(scenario["gnbs"])}
        self.repo = repo
        self.save()

    def acknowledged(self, gnb: int, parameter: str, value: float) -> bool:
        """Controle confirmado pela RAN. Devolve se o estado mudou."""
        cell = self.cells.get(f"gnb_{gnb}")
        if cell is None or parameter not in (*self.FIELDS, "CELL_STATE"):
            return False
        key, new = ("sleeping", float(value) == 0.0) if parameter == "CELL_STATE" \
            else (self.FIELDS[parameter], float(value))
        if parameter in ("A3_OFFSET", "BEAM_COLUMNS") and cell.get(key) is None or cell.get(key) == new:
            return False
        cell[key] = new
        self.save()
        return True

    def save(self) -> None:
        if self.repo is not None:
            self.repo.save_ran_state(self.cells)


def ue_profiles(scenario: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Perfil de cada UE, na ordem em que o nori-nli os cria: perfis com ``quantidade`` em blocos; sem, em ciclo."""
    out: List[Dict[str, Any]] = []
    for group in scenario["ues"]:
        profiles, n = group["perfis"], int(group["quantidade"])
        if all("quantidade" in p for p in profiles):
            out += [p for p in profiles for _ in range(int(p["quantidade"]))]
        else:
            out += [profiles[i % len(profiles)] for i in range(n)]
    return out


def profile_mbps(profile: Dict[str, Any], header_bytes: int = 0) -> float:
    """Oferta de um UE com este perfil (Mb/s)."""
    return sum(8.0 * (f["bytes"] + header_bytes) / float(f["intervaloUs"]) for f in profile.get("trafego") or [])


def offered_mbps(scenario: Dict[str, Any], sst: int = 1) -> float:
    """Oferta (Mb/s) dos UEs da fatia, do arquivo do cenário."""
    return sum(profile_mbps(p) for p in ue_profiles(scenario) if int(p.get("sst", 1)) == sst)


class NativeKpm:
    """KPM da E2 no formato da malha nativa (``cells`` e ``ues`` do ``closed_loop_log.jsonl``), que as políticas das
    famílias da RDL-N2 observam (``observe_kpm``) e o extrator de treino da Fase 2 lê.

    O UE é o IMSI, como nas propostas e nos controles. O arquivo do cenário não traz o IMSI: o k-ésimo menor IMSI é o
    k-ésimo UE do cenário, o que só se sabe depois de todos aparecerem no KPM. Diferenças para a malha nativa:

    - a vazão é a da E2 sem os cabeçalhos (``HEADER_BYTES``), para ser comparável à oferta da aplicação;
    - o atraso é o do RLC (DRB.RlcSduDelayDl), menor que o fim a fim (docs/07, achado 91);
    - o UE que já apareceu e não está em nenhuma célula sai como desconectado."""

    def __init__(self, scenario: Dict[str, Any]) -> None:
        self.profiles = ue_profiles(scenario)
        self.imsis: Set[int] = set()
        self.prb_by_slice = bool(scenario.get("fatiamento"))    # PRB_QUOTA é o teto da eMBB, e não o da célula

    def by_imsi(self) -> Dict[int, Dict[str, Any]]:
        """IMSI -> perfil; vazio enquanto faltar algum UE do cenário."""
        return dict(zip(sorted(self.imsis), self.profiles)) if len(self.imsis) == len(self.profiles) else {}

    def offered(self) -> Dict[int, float]:
        return {imsi: profile_mbps(p) for imsi, p in self.by_imsi().items()}

    def convert(self, kpm: Dict[str, Dict[str, Any]], t_s: float,
                state: Optional[Dict[str, Dict[str, Any]]] = None) -> Dict[str, Any]:
        """``kpm`` como em ``samples_from_nori``; ``state``: ``RanState.cells`` no fim da janela."""
        nodes = sorted((cell, meid) for meid in kpm for cell in [cell_of_meid(meid)] if cell is not None and cell >= 1)
        self.imsis |= {int(u["ue_id"]) for _, meid in nodes for u in kpm[meid].get("ues") or []}
        profiles, known = self.by_imsi(), {cell for cell, _ in nodes}
        cells: List[Dict[str, Any]] = []
        ues: Dict[int, Dict[str, Any]] = {}
        for cell, meid in nodes:
            gnb, here = gnb_index_of_cell(cell), []
            for ue in kpm[meid].get("ues") or []:
                meas, imsi = ue.get("measurements") or {}, int(ue["ue_id"])
                wire = profile_mbps(profiles.get(imsi, {}), HEADER_BYTES)
                scale = profile_mbps(profiles[imsi]) / wire if wire else 1.0
                rsrp = {k[len(RSRP_PREFIX):]: float(v) for k, v in meas.items()
                        if k.startswith(RSRP_PREFIX) and k[len(RSRP_PREFIX):].isdigit()
                        and int(k[len(RSRP_PREFIX):]) in known and _num(v) is not None}
                here.append({"ue": imsi, "gnb": gnb, "cell_id": cell, "connected": True,
                             "sst": int(_num(meas.get("DRB.NetworkSlicing.SST")) or 1),
                             "thp_mbps": (_num(meas.get("DRB.UEThpDl")) or 0.0) / 1000.0 * scale,
                             "delay_ms": ue_delay_ms(meas), "sinr_db": _num(meas.get("RF.serving.RSSINR")),
                             "rsrp_dbm": rsrp,
                             **({"beam_index": int(meas["RF.serving.BeamIndex"])}
                                if _num(meas.get("RF.serving.BeamIndex")) is not None else {})})
            ues.update({u["ue"]: u for u in here})
            load = _num((kpm[meid].get("node") or {}).get("RRU.PrbTotDl"))
            timed = [(u["delay_ms"], u["thp_mbps"]) for u in here if u["delay_ms"] is not None and u["thp_mbps"] > 0]
            weight = sum(w for _, w in timed)
            cells.append({"gnb": gnb, "cell_id": cell, "n_ues": len(here),
                          "prb_util": None if load is None else load / 100.0,
                          "thp_mbps": sum(u["thp_mbps"] for u in here),
                          "delay_ms": sum(d * w for d, w in timed) / weight if weight else None,
                          **((state or {}).get(f"gnb_{gnb}") or {})})
        for imsi in self.imsis - set(ues):
            ues[imsi] = {"ue": imsi, "gnb": -1, "cell_id": None, "connected": False, "thp_mbps": 0.0,
                         "delay_ms": None, "sinr_db": None, "rsrp_dbm": {}}
        return {"t": t_s, "prb_by_slice": self.prb_by_slice, "cells": cells, "ues": [ues[i] for i in sorted(ues)]}


class SlaMeter:
    """KPI da fatia eMBB nos últimos ``span_s`` simulados, sem a subida do tráfego (``min_observation_s``)."""

    def __init__(self, scenario: Dict[str, Any], span_s: float = 10.0, min_observation_s: float = 1.0) -> None:
        self.offered, self.span_s, self.min_observation_s = offered_mbps(scenario), span_s, min_observation_s
        self.points: Deque[Tuple[float, float, float, float]] = deque()   # t, vazão, soma atraso×peso, peso

    def add(self, t_s: float, kpm: Dict[str, Dict[str, Any]]) -> None:
        if t_s <= self.min_observation_s + 1e-9:
            return
        meas: List[Dict[str, Any]] = [u.get("measurements") or {} for e in kpm.values() for u in e.get("ues") or []]
        meas = [m for m in meas if int(_num(m.get("DRB.NetworkSlicing.SST")) or 1) == 1]
        if not meas:
            return
        thp = [(_num(m.get("DRB.UEThpDl")) or 0.0) / 1000.0 for m in meas]
        pairs = [(d, w) for d, w in ((ue_delay_ms(m), v) for m, v in zip(meas, thp)) if d is not None]
        self.points.append((t_s, sum(thp), sum(d * w for d, w in pairs), sum(w for _, w in pairs)))
        while self.points and self.points[0][0] <= t_s - self.span_s + 1e-9:
            self.points.popleft()

    def view(self) -> Dict[str, Any]:
        pts = list(self.points)
        weight = sum(p[3] for p in pts)
        return {"t_s": pts[-1][0] if pts else None, "windows": len(pts),
                "embb_thp_mbps": sum(p[1] for p in pts) / len(pts) if pts else None,
                "embb_delay_ms": sum(p[2] for p in pts) / weight if weight > 0 else None,
                "embb_offered_mbps": self.offered or None}
