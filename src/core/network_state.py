"""
Grafo de estado da rede: o retrato de uma janela de decisão, montado só com o KPM que a RAN enviou.

Nós                                   Arestas
- ``cell:<gNB>``: célula (índice 0..)  - ``SERVES``: célula → UE (célula que atende o UE)
- ``ue:<id>``: UE                      - ``HEARS``: UE → célula vizinha cujo RSRP fica a até ``hear_margin_db`` do
- ``slice:<SST>``: fatia                 RSRP da célula que o atende (vizinha forte: interfere e é candidata a handover)
                                      - ``IN_SLICE``: UE → fatia

O grafo de conhecimento (``knowledge_graph.py``) guarda o que a RDL sabe e decidiu; este guarda como a rede estava
quando ela decidiu. Usos:

1. **Auditoria:** ``footprint`` diz quais células e UEs (por fatia) cada conflito atinge, com os indicadores das
   células nesse instante. Vai para o registro de cada resolução (``vizinhanca``) e responde "por que a RDL decidiu
   isso" sem reconstruir a rede depois.
2. **Encaminhamento ao MAPPO pelo alcance** (braço N12A, ``window_decision.py``): conflito que atinge muitas células
   ou muitos UEs vai à RDL-N2 mesmo com complexidade baixa.

O alcance de cada parâmetro segue a física do controle, fixada antes de qualquer resultado:
- ``TX_POWER`` e ``CELL_STATE``: a célula, os UEs que ela atende e os UEs de outras células que a escutam
  (interferência e cobertura); entram as células que atendem esses UEs;
- ``HANDOVER``: o UE movido (todos os da célula, sem UE indicado), a origem e o destino;
- ``A3_OFFSET``: a célula e os UEs dela que escutam alguma vizinha (os que podem trocar de célula), e essas vizinhas;
- demais (``PRB_QUOTA``, ``SCHEDULER_WEIGHT`` ...): a célula e os UEs que ela atende.
"""

import re
from statistics import mean
from typing import Any, Callable, Dict, Iterable, List, Optional, Set

RSRP_KEY = re.compile(r"^RF\.RSRP\.cell\.(\d+)$")
WIDE = {"TX_POWER", "CELL_STATE"}


def _base(parameter: str) -> str:
    return str(parameter).split(":", 1)[0].split("@", 1)[0]


def _gnb_of_node(node_id: str) -> Optional[int]:
    m = re.search(r"(\d+)$", str(node_id))
    return int(m.group(1)) if m else None


class NetworkStateGraph:
    def __init__(self, hear_margin_db: float = 6.0, gnb_of_cell: Callable[[int], int] = lambda c: int(c) - 1):
        self.hear_margin_db = float(hear_margin_db)
        self.gnb_of_cell = gnb_of_cell
        self.t_s: Optional[float] = None
        self.cells: Dict[int, Dict[str, float]] = {}
        self.ues: Dict[int, Dict[str, Any]] = {}

    # ------------------------------------------------------------------ montagem
    def update(self, t_s: float, kpm: Dict[str, Dict[str, Any]], gnb_of_meid: Callable[[str], Optional[int]]) -> None:
        """Troca o retrato pelo KPM da janela que fechou: ``{meid: {"node": {...}, "ues": [...]}}``."""
        cells: Dict[int, Dict[str, float]] = {}
        ues: Dict[int, Dict[str, Any]] = {}
        for meid, data in kpm.items():
            g = gnb_of_meid(meid)
            if g is None:
                continue
            node = data.get("node") or {}
            avail = float(node.get("RRU.PrbAvailDl") or 0)
            served = [u for u in data.get("ues") or [] if u.get("ue_id") is not None]
            cells[g] = {
                "RRU.PrbUsedDl": round(100.0 * float(node.get("RRU.PrbUsedDl") or 0) / avail, 2) if avail else None,
                "DRB.UEThpDl": round(sum(float(u.get("DRB.UEThpDl") or 0) for u in served), 3),
                "ues": len(served),
            }
            for u in served:
                rsrp = {self.gnb_of_cell(int(m.group(1))): float(v) for k, v in u.items()
                        if (m := RSRP_KEY.match(k)) and v is not None}
                own = rsrp.get(g, u.get("RF.serving.RSRP"))
                hears = sorted(c for c, v in rsrp.items()
                               if c != g and own is not None and float(v) >= float(own) - self.hear_margin_db)
                sst = u.get("DRB.NetworkSlicing.SST")
                ues[int(u["ue_id"])] = {"cell": g, "sst": int(sst) if sst else None, "hears": hears,
                                        "sinr": u.get("RF.serving.RSSINR"), "delay": u.get("DRB.RlcSduDelayDl")}
        for g, c in cells.items():
            sinr = [float(u["sinr"]) for u in ues.values() if u["cell"] == g and u["sinr"] is not None]
            delay = [float(u["delay"]) for u in ues.values() if u["cell"] == g and u["delay"] is not None]
            c["L1M.DL-sinr"] = round(mean(sinr), 2) if sinr else None
            c["DRB.RlcSduDelayDl"] = round(mean(delay), 3) if delay else None
        self.t_s, self.cells, self.ues = float(t_s), cells, ues

    # ------------------------------------------------------------------ consultas
    def served_by(self, gnb: int) -> Set[int]:
        return {i for i, u in self.ues.items() if u["cell"] == gnb}

    def hearing(self, gnb: int) -> Set[int]:
        return {i for i, u in self.ues.items() if gnb in u["hears"]}

    def edges(self) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for i, u in sorted(self.ues.items()):
            out.append({"src": f"cell:{u['cell']}", "relation": "SERVES", "dst": f"ue:{i}"})
            out += [{"src": f"ue:{i}", "relation": "HEARS", "dst": f"cell:{c}"} for c in u["hears"]]
            if u["sst"] is not None:
                out.append({"src": f"ue:{i}", "relation": "IN_SLICE", "dst": f"slice:{u['sst']}"})
        return out

    def footprint(self, actions: Iterable[Any]) -> Dict[str, Any]:
        """Células e UEs que as ações de um conflito atingem, pelo retrato da janela."""
        cells: Set[int] = set()
        ues: Set[int] = set()
        for a in actions:
            g = _gnb_of_node(getattr(a, "node_id", ""))
            if g is None:
                continue
            p = _base(getattr(a, "parameter", ""))
            cells.add(g)
            if p in WIDE:
                touched = self.served_by(g) | self.hearing(g)
            elif p == "HANDOVER":
                ue = getattr(a, "ue_id", None)
                touched = {int(ue)} if ue is not None and int(ue) >= 0 else self.served_by(g)
                target = getattr(a, "value", None)   # índice do gNB de destino (inter_cell.default_handover_target)
                if target is not None and float(target) >= 0 and float(target).is_integer():
                    cells.add(int(target))
            elif p == "A3_OFFSET":
                touched = {i for i in self.served_by(g) if self.ues[i]["hears"]}
            else:
                touched = self.served_by(g)
            ues |= touched
            cells |= {self.ues[i]["cell"] for i in touched if i in self.ues}
            if p in WIDE or p == "A3_OFFSET":
                cells |= {c for i in touched if i in self.ues for c in self.ues[i]["hears"]}
        by_slice: Dict[str, int] = {}
        for i in ues:
            s = self.ues.get(i, {}).get("sst")
            by_slice[str(s)] = by_slice.get(str(s), 0) + 1
        return {"t_s": self.t_s, "cells": sorted(cells), "ues": len(ues), "ues_total": len(self.ues),
                "ues_by_slice": dict(sorted(by_slice.items())),
                "cells_kpi": {str(c): self.cells[c] for c in sorted(cells) if c in self.cells}}

    def to_dict(self) -> Dict[str, Any]:
        return {"t_s": self.t_s, "cells": {str(g): c for g, c in sorted(self.cells.items())},
                "ues": {str(i): u for i, u in sorted(self.ues.items())}, "edges": self.edges()}
