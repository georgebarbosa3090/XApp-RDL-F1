# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""
O que as xApps e o rApp RO precisam no Near-RT RIC real com o NORI v3.00 (decisão por janela), e que na malha nativa
vinha pronto no KPM do orquestrador:

- ``samples_from_nori``: KPM E2SM v3 de todos os nós de uma janela -> amostras por célula (``gnb_<índice>``), nas
  unidades das xApps;
- ``RanState``: estado em vigor de cada célula (margem do A3, potência, célula dormindo). O KPM não o traz: parte do
  arquivo do cenário e muda só com o ACK do RIC Control. A RDL o grava no SDL e as xApps o leem;
- ``SlaMeter``: vazão, atraso e oferta da fatia eMBB, o KPI que o rApp RO usa no SLA.
"""

from __future__ import annotations

from collections import deque
from typing import Any, Deque, Dict, List, Optional, Tuple

from src.closed_loop.multicell_loop import cell_of_meid, gnb_index_of_cell
from src.greenran.common import CellSample, SliceKpi, UeKpi

RSRP_PREFIX = "RF.RSRP.cell."
MRO_ALGORITHM = "ns3::NoriRdlMroHandoverAlgorithm"
DEFAULT_A3_DB = 3.0        # OffsetDb padrão do NoriRdlMroHandoverAlgorithm (patch 0002)
DEFAULT_TX_DBM = 4.0       # TxPower padrão do NrGnbPhy (5G-LENA), impresso pelo nori-nli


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
                            a3_offset_db=_num(state.get("a3_offset_db")))
        for ue in kpm[meid].get("ues") or []:
            meas = ue.get("measurements") or {}
            rsrp = {}
            for key, value in meas.items():
                cell = key[len(RSRP_PREFIX):] if key.startswith(RSRP_PREFIX) else ""
                if cell.isdigit() and int(cell) in by_cell and _num(value) is not None:
                    rsrp[by_cell[int(cell)]] = float(value)
            thp = (_num(meas.get("DRB.UEThpDl")) or 0.0) / 1000.0
            sst = int(_num(meas.get("DRB.NetworkSlicing.SST")) or 1)
            sample.ues.append(UeKpi(str(ue["ue_id"]), name, _num(meas.get("RF.serving.RSSINR")), rsrp, thp, sst))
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
    FIELDS = {"A3_OFFSET": "a3_offset_db", "TX_POWER": "tx_power_dbm"}

    def __init__(self, scenario: Dict[str, Any], repo: Any = None) -> None:
        handover = scenario.get("handover") or {}
        # sem o algoritmo de margem ajustável não há o que a MRO mudar
        a3 = float((handover.get("atributos") or {}).get("OffsetDb", DEFAULT_A3_DB)) \
            if handover.get("tipo") == MRO_ALGORITHM else None
        power = (scenario.get("radio") or {}).get("potenciaDbm", DEFAULT_TX_DBM)
        self.cells: Dict[str, Dict[str, Any]] = {
            f"gnb_{i}": {"a3_offset_db": a3, "tx_power_dbm": float(g.get("potenciaDbm", power)), "sleeping": False}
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
        if parameter == "A3_OFFSET" and cell[key] is None or cell[key] == new:
            return False
        cell[key] = new
        self.save()
        return True

    def save(self) -> None:
        if self.repo is not None:
            self.repo.save_ran_state(self.cells)


def offered_mbps(scenario: Dict[str, Any], sst: int = 1) -> float:
    """Oferta (Mb/s) dos UEs da fatia, do arquivo do cenário: perfis com ``quantidade`` em blocos; sem, em ciclo."""
    total = 0.0
    for group in scenario["ues"]:
        profiles, n = group["perfis"], int(group["quantidade"])
        sized = all("quantidade" in p for p in profiles)
        for i, p in enumerate(profiles):
            count = int(p["quantidade"]) if sized else n // len(profiles) + (i < n % len(profiles))
            if int(p.get("sst", 1)) == sst:
                total += count * sum(8.0 * f["bytes"] / float(f["intervaloUs"]) for f in p["trafego"])
    return total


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
