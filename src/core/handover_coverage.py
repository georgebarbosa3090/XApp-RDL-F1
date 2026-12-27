# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""
Cobertura do destino no HANDOVER (braço B3FS; achado 120, docs/07 §4.2). Desligada por padrão.

Antes da disputa, cada UE que a proposta moveria é conferido no KPM da janela. A troca dele é recusada se o destino,
ao mesmo tempo:

- não o cobre: RSRP abaixo de ``MIN_TARGET_RSRP_DBM`` (−110 dBm, o piso da EnergySaver derivada); e
- é pior que a célula atual por ``MAX_LOSS_DB`` ou mais (3 dB, a margem do A3 e do Traffic Steering derivado).

As duas juntas deixam passar a evacuação e o balanceamento de carga, que levam o UE a uma célula mais fraca, mas que o
cobre. Numa proposta para a célula inteira, só os UEs sem cobertura ficam; se todos ficariam, a proposta é recusada com o
motivo ``COVERAGE``. Sem a medida do destino ou da origem, não há recusa. Eventos do cenário não são conferidos.
"""

from typing import Any, Dict, Iterable, List, Mapping, Tuple

from src.conflict_types import XAppAction
from src.core.inter_cell import InterCellRules

MIN_TARGET_RSRP_DBM = -110.0
MAX_LOSS_DB = 3.0


class HandoverCoverage:
    def __init__(self, rules: InterCellRules, min_target_rsrp_dbm: float = MIN_TARGET_RSRP_DBM,
                 max_loss_db: float = MAX_LOSS_DB) -> None:
        self.rules = rules
        self.min_target_rsrp_dbm, self.max_loss_db = float(min_target_rsrp_dbm), float(max_loss_db)
        self.exempt: set = set()                            # ids de eventos do cenário (falha de célula)
        self.blocked: Dict[str, List[Dict[str, Any]]] = {}  # proposta -> UEs que ela não pode mover, na última decisão
        self._ues: Dict[str, List[Tuple[int, Dict[str, float]]]] = {}

    def observe(self, kpm: Mapping[str, Any]) -> None:
        """KPM da janela no formato de ``ric_xapps.NativeKpm``; troca o da janela anterior por inteiro."""
        name = {str(c["cell_id"]): f"gnb_{c['gnb']}" for c in kpm.get("cells") or [] if c.get("cell_id") is not None}
        self._ues = {}
        for u in kpm.get("ues") or []:
            if u.get("connected"):
                heard = {name[c]: float(v) for c, v in (u.get("rsrp_dbm") or {}).items() if c in name}
                self._ues.setdefault(f"gnb_{u['gnb']}", []).append((int(u["ue"]), heard))

    def review(self, actions: Iterable[XAppAction]) -> List[Tuple[XAppAction, str]]:
        """(proposta recusada, motivo). As aceitas em parte ficam em ``blocked``, com os UEs que não podem ir."""
        self.blocked = {}
        refused: List[Tuple[XAppAction, str]] = []
        for act in actions:
            if act.parameter != "HANDOVER" or act.action_id in self.exempt:
                continue
            target = self.rules.handover_target(act)
            asked = [(ue, r) for ue, r in self._ues.get(act.node_id, []) if act.ue_id in (None, ue)]
            bad = [{"ue": ue, "origin_dbm": round(r[act.node_id], 1), "target_dbm": round(r[target], 1)}
                   for ue, r in asked if target in r and act.node_id in r and r[target] < self.min_target_rsrp_dbm
                   and r[act.node_id] - r[target] >= self.max_loss_db]
            if not bad:
                continue
            self.blocked[act.action_id] = bad
            if len(bad) == len(asked):
                refused.append((act, f"{target} does not cover any of the {len(bad)} UE(s): below "
                                     f"{self.min_target_rsrp_dbm:g} dBm and {self.max_loss_db:g} dB or more under {act.node_id}"))
        return refused
