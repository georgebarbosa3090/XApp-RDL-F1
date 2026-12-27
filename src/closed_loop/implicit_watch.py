# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Conflito implícito no modo por janela, só registrado (docs/02 §B.4).

A regra é a da RDL autônoma (``src/core/implicit_conflict.py``): o KPM contradiz um controle que a RAN confirmou. Aqui o
relógio é o da simulação e o valor confirmado vem do ``RanState``, que só muda com o ACK do E2.

O achado vai só para o registro da execução. Fica fora do grafo de conhecimento e do ``GET /governance``: os rApps RO e
GO agem sobre o relatório de governança, e a RDL-N2 lê o histórico do grafo, então publicá-lo ali mudaria decisões.
"""

import os
from collections import Counter
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.closed_loop.multicell_loop import cell_of_meid, gnb_index_of_cell
from src.core.implicit_conflict import ImplicitConflictDetector

FIELDS = {"CELL_STATE": "sleeping", "PRB_QUOTA": "prb_quota"}
SUSPECT_S = 30.0


def _num(value: Any) -> Optional[float]:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def cell_metrics(entry: Dict[str, Any], sliced: bool) -> Dict[str, Optional[float]]:
    """KPM de um nó na janela. A parte dos PRBs é a da eMBB com fatias (o teto é dela) e a da célula sem fatias."""
    node, ues = entry.get("node") or {}, [u.get("measurements") or {} for u in entry.get("ues") or []]
    out = {"drb_thp_dl": sum(_num(m.get("DRB.UEThpDl")) or 0.0 for m in ues) / 1000.0,
           "prb_used_dl": _num(node.get("RRU.PrbUsedDl"))}
    if not sliced:
        return {**out, "cell_prb_share_pct": _num(node.get("RRU.PrbTotDl"))}
    total = _num(node.get("RRU.PrbAvailDl"))                 # na v3.00, o total de PRBs da célula
    embb = [_num(m.get("RRU.PrbUsedDl")) for m in ues if int(_num(m.get("DRB.NetworkSlicing.SST")) or 1) == 1]
    known = [v for v in embb if v is not None]
    return {**out, "sst1_prb_share_pct": 100.0 * sum(known) / total if total and len(known) == len(embb) else None}


class ImplicitWatch:
    def __init__(self, grace_s: Optional[float] = None, persistence: Optional[int] = None) -> None:
        self._now = 0.0
        self._confirmed: Dict[Tuple[str, str], SimpleNamespace] = {}
        self._owner: Dict[Tuple[str, str, float], str] = {}
        self._proposed: Dict[str, Dict[str, float]] = {}
        self.detector = ImplicitConflictDetector(
            lambda node, parameter: self._confirmed.get((node, parameter)),
            grace_s=float(os.getenv("RDL_IMPLICIT_GRACE_S", "2.0")) if grace_s is None else grace_s,
            persistence=int(os.getenv("RDL_IMPLICIT_PERSISTENCE", "3")) if persistence is None else persistence,
            clock=lambda: self._now)
        self.counts: Counter = Counter()
        self.last_error: Optional[str] = None

    def decided(self, proposals: Sequence[Dict[str, Any]], actions: Sequence[Dict[str, Any]], t_s: float) -> None:
        """Quem propôs em cada célula e quem é dono do valor enviado."""
        for p in proposals:
            self._proposed.setdefault(f"gnb_{p['gnb']}", {})[p["xapp_id"]] = t_s
        for a in actions:
            if a["parameter"] in FIELDS:
                self._owner[f"gnb_{a['gnb']}", a["parameter"], float(a["value"])] = a["xapp_id"]

    def _confirm(self, name: str, cell: Dict[str, Any], t_s: float) -> None:
        """Valor em vigor segundo o ACK. O prazo de graça conta da primeira janela em que ele aparece."""
        for parameter, field in FIELDS.items():
            raw = cell.get(field)
            value = None if raw is None else (0.0 if raw else 1.0) if parameter == "CELL_STATE" else float(raw)
            before = self._confirmed.get((name, parameter))
            if value is None:
                self._confirmed.pop((name, parameter), None)
            elif before is None or before.value != value:
                owner = self._owner.get((name, parameter, value))
                self._confirmed[name, parameter] = SimpleNamespace(value=value, t_ack=t_s, xapp_id=owner or "cenario")

    def observe(self, t_ms: int, kpm: Dict[str, Dict[str, Any]], cells: Dict[str, Dict[str, Any]],
                sliced: bool) -> List[Dict[str, Any]]:
        """Achados novos na janela. Um erro aqui é contado e nunca invalida a execução."""
        self._now, out = t_ms / 1000.0, []
        try:
            for meid, entry in sorted(kpm.items()):
                cell = cell_of_meid(meid)
                if cell is None or cell < 1:
                    continue
                name = f"gnb_{gnb_index_of_cell(cell)}"
                self._confirm(name, cells.get(name) or {}, self._now)
                self.counts["checks"] += 1
                for finding, committed in self.detector.observe(name, cell_metrics(entry, sliced), self._now):
                    recent = {x for x, t in self._proposed.get(name, {}).items() if t >= self._now - SUSPECT_S}
                    finding.t, finding.suspects = self._now, sorted(recent - {committed.xapp_id}) or ["out-of-band"]
                    out.append(finding.to_dict())
            self.counts["findings"] += len(out)
        except Exception as exc:  # noqa: BLE001 - só registro
            self.counts["errors"] += 1
            self.last_error = f"{type(exc).__name__}: {exc}"
        return out

    def summary(self) -> Dict[str, Any]:
        return {**{k: self.counts[k] for k in ("checks", "findings", "errors")},
                **({"last_error": self.last_error} if self.last_error else {})}
