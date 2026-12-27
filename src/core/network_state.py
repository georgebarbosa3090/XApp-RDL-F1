# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""
Alcance dos conflitos na rede: quantas células e quantos UEs as ações de um conflito atingem, pelo KPM da janela.

Uso: o braço N12A (``src/closed_loop/window_decision.py``) leva à RDL-N2 o conflito que atinge muitas células ou muitos
UEs, mesmo com complexidade baixa. O registro do estado da rede para auditoria é outro (``state_graph.py``).

O alcance de cada parâmetro segue a física do controle, fixada antes de qualquer resultado. Um UE escuta uma vizinha
quando o RSRP dela fica a até ``hear_margin_db`` do RSRP da célula que o atende.
- ``TX_POWER`` e ``CELL_STATE``: a célula, os UEs que ela atende e os UEs de outras células que a escutam
  (interferência e cobertura); entram as células que atendem esses UEs e as que eles escutam;
- ``HANDOVER``: o UE movido (todos os da célula, sem UE indicado), a origem e o destino;
- ``A3_OFFSET``: a célula e os UEs dela que escutam alguma vizinha (os que podem trocar de célula), e essas vizinhas;
- demais (``PRB_QUOTA``, ``SCHEDULER_WEIGHT`` ...): a célula e os UEs que ela atende.
"""

import re
from typing import Any, Dict, Iterable, Optional, Set

WIDE = {"TX_POWER", "CELL_STATE"}


def _gnb_of_node(node_id: str) -> Optional[int]:
    m = re.search(r"(\d+)$", str(node_id))
    return int(m.group(1)) if m else None


class NetworkStateGraph:
    def __init__(self, hear_margin_db: float = 6.0):
        self.hear_margin_db = float(hear_margin_db)
        self.t_s: Optional[float] = None
        self.ues: Dict[int, Dict[str, Any]] = {}       # UE -> célula que o atende e vizinhas que ele escuta

    def update(self, t_s: float, kpm: Dict[str, Any]) -> None:
        """Troca o retrato pelo KPM da janela que fechou, no formato de ``ric_xapps.NativeKpm``, o mesmo do registro."""
        gnb_of_cell = {int(c["cell_id"]): int(c["gnb"]) for c in kpm["cells"]}
        ues: Dict[int, Dict[str, Any]] = {}
        for u in kpm["ues"]:
            if not u.get("connected", True) or u.get("gnb") is None:
                continue
            g = int(u["gnb"])
            rsrp = {gnb_of_cell[int(c)]: float(v) for c, v in (u.get("rsrp_dbm") or {}).items()
                    if v is not None and int(c) in gnb_of_cell}
            hears = {c for c, v in rsrp.items() if c != g and g in rsrp and v >= rsrp[g] - self.hear_margin_db}
            ues[int(u["ue"])] = {"cell": g, "hears": hears}
        self.t_s, self.ues = float(t_s), ues

    def footprint(self, actions: Iterable[Any]) -> Dict[str, Any]:
        """Células e UEs que as ações de um conflito atingem, pelo retrato da janela."""
        cells: Set[int] = set()
        ues: Set[int] = set()
        for a in actions:
            g = _gnb_of_node(getattr(a, "node_id", ""))
            if g is None:
                continue
            p = re.split("[:@]", str(getattr(a, "parameter", "")), maxsplit=1)[0]
            cells.add(g)
            touched = {i for i, u in self.ues.items() if u["cell"] == g}
            if p in WIDE:
                touched |= {i for i, u in self.ues.items() if g in u["hears"]}
            elif p == "HANDOVER":
                ue, target = getattr(a, "ue_id", None), getattr(a, "value", None)
                if ue is not None and int(ue) >= 0:
                    touched = {int(ue)}
                if target is not None and float(target) >= 0 and float(target).is_integer():
                    cells.add(int(target))             # índice do gNB de destino (inter_cell.default_handover_target)
            elif p == "A3_OFFSET":
                touched = {i for i in touched if self.ues[i]["hears"]}
            ues |= touched
            known = [self.ues[i] for i in touched if i in self.ues]
            cells |= {u["cell"] for u in known}
            if p in WIDE or p == "A3_OFFSET":
                cells |= {c for u in known for c in u["hears"]}
        return {"cells": sorted(cells), "ues": len(ues), "ues_total": len(self.ues)}
