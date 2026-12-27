# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""
Consulta ao grafo de estado antes da decisão (braço B3FG; docs/02 §4.5.3). Desligada por padrão.

Depois dos limites físicos e antes da disputa, cada proposta que muda usuários de célula responde a uma pergunta que
cruza célula, vizinha e UE no grafo da janela (``state_graph.py``):

- ``HANDOVER_INTO_FULL_CELL``: o destino tem folga? Recusa se a carga projetada dele passa de ``max_load_pct`` e fica
  acima da carga atual da origem (mover só trocaria a célula cheia);
- ``NO_NEIGHBOR_CAPACITY``: se a célula for desligada, ou a potência cair abaixo do limiar das regras entre células, as
  vizinhas aguentam os UEs dela? Cada UE vai para a vizinha acordada de maior RSRP. Recusa se alguma passa de
  ``max_load_pct``.

A carga de um UE é a parte dele na carga da célula, pela vazão. É uma estimativa: supõe no destino a mesma eficiência
espectral. As propostas são vistas por prioridade, e cada mudança aceita entra na conta da seguinte. Sem estado da
janela, ou sem uma medida necessária, não há recusa: vale a regra atual, e o motivo fica no registro.
"""

from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Tuple

from src.conflict_types import XAppAction
from src.core.inter_cell import InterCellRules

HANDOVER_INTO_FULL_CELL = "HANDOVER_INTO_FULL_CELL"
NO_NEIGHBOR_CAPACITY = "NO_NEIGHBOR_CAPACITY"
MAX_LOAD_PCT = 90.0


class _View:
    """O grafo de uma janela, indexado para as duas perguntas."""

    def __init__(self, graph: Mapping[str, Any]) -> None:
        nodes = {n["id"]: n for n in graph["nodes"]}
        cell = {i: n["cell"] for i, n in nodes.items() if n["kind"] == "cell_state"}
        self.load: Dict[str, Optional[float]] = {c: nodes[i].get("load_pct") for i, c in cell.items()}
        self.asleep = {c for i, c in cell.items() if nodes[i].get("sleeping")}
        self.neighbors: Dict[str, set] = {}
        self.rsrp: Dict[str, Dict[str, float]] = {}
        self.serving: Dict[str, str] = {}
        thp: Dict[str, float] = {}
        for e in graph["edges"]:
            src, dst = e["src"], e["dst"]
            if e["relation"] == "NEIGHBOR_OF":
                self.neighbors.setdefault(cell[src], set()).add(cell[dst])
            elif e["relation"] == "CONNECTED_TO":
                self.serving[nodes[src]["ue"]] = cell[dst]
                thp[nodes[src]["ue"]] = float(nodes[src].get("thp_mbps") or 0.0)
            elif e["relation"] == "MEASURES" and e.get("rsrp_dbm") is not None:
                self.rsrp.setdefault(nodes[src]["ue"], {})[cell[dst]] = float(e["rsrp_dbm"])
        total: Dict[str, float] = {}
        for ue, c in self.serving.items():
            total[c] = total.get(c, 0.0) + thp[ue]
        self.ue_load: Dict[str, Optional[float]] = {}
        for ue, c in self.serving.items():
            load = self.load.get(c)
            self.ue_load[ue] = None if load is None else (load * thp[ue] / total[c] if total[c] > 0 else 0.0)

    def move(self, ue: str, target: str) -> None:
        amount, source = self.ue_load[ue], self.serving[ue]
        for c, delta in ((source, -(amount or 0.0)), (target, amount or 0.0)):
            load = self.load.get(c)
            if load is not None:
                self.load[c] = load + delta
        self.serving[ue] = target


class StateAdvisor:
    """``source``: devolve o grafo da janela em decisão, ou None quando ele não foi montado."""

    def __init__(self, rules: InterCellRules, source: Optional[Callable[[], Optional[Mapping[str, Any]]]] = None,
                 max_load_pct: Optional[float] = None) -> None:
        self.rules, self.source = rules, source
        self.max_load_pct = float(MAX_LOAD_PCT if max_load_pct is None else max_load_pct)
        self.exempt: set = set()                   # ids de eventos do cenário (falha de célula): não são pedidos de xApp
        self.last: List[Dict[str, Any]] = []       # consultas da última decisão, para o registro da janela

    def review(self, actions: Iterable[XAppAction]) -> List[Tuple[XAppAction, str]]:
        """(proposta recusada, motivo) das propostas de uma janela."""
        self.last = []
        asked = [a for a in actions if a.action_id not in self.exempt
                 and (a.parameter == "HANDOVER" or self.rules.reduces_cell(a))]
        if not asked:
            return []
        graph = self.source() if self.source is not None else None
        view = _View(graph) if graph else None
        refused: List[Tuple[XAppAction, str]] = []
        for act in sorted(asked, key=lambda a: (-a.priority, a.action_id)):
            if view is None:
                entry: Dict[str, Any] = {"result": "no_opinion", "why": "no state for this window"}
            else:
                entry = self._handover(view, act) if act.parameter == "HANDOVER" else self._cell_off(view, act)
            self.last.append({"action_id": act.action_id, **entry})
            if entry["result"] == "refused":
                refused.append((act, f"state graph: {entry['rule']} ({entry['cell']} at {entry['projected_pct']:g}%, "
                                     f"limit {self.max_load_pct:g}%)"))
        return refused

    def _handover(self, view: _View, act: XAppAction) -> Dict[str, Any]:
        target = self.rules.handover_target(act)
        ues = [u for u, c in view.serving.items() if c == act.node_id and act.ue_id in (None, int(u))]
        if target is None or target not in view.load or not ues:
            return {"result": "no_opinion", "why": "target or UE not in the state graph"}
        origin, load = view.load[act.node_id], view.load[target]
        if origin is None or load is None:
            return {"result": "no_opinion", "why": "cell load not measured"}
        projected = load + sum(view.ue_load[u] or 0.0 for u in ues)
        entry = {"cell": target, "ues": len(ues), "load_pct": round(load, 1), "projected_pct": round(projected, 1),
                 "origin_pct": round(origin, 1)}
        if projected > self.max_load_pct and projected > origin:
            return {"result": "refused", "rule": HANDOVER_INTO_FULL_CELL, **entry}
        for u in ues:
            view.move(u, target)
        return {"result": "allowed", **entry}

    def _cell_off(self, view: _View, act: XAppAction) -> Dict[str, Any]:
        cell = act.node_id
        ues = [u for u, c in view.serving.items() if c == cell]
        awake = (view.neighbors.get(cell) or set(view.load)) - view.asleep - {cell}
        if cell not in view.load or not awake:
            return {"result": "no_opinion", "why": "no awake neighbor in the state graph"}
        if not ues:
            return {"result": "allowed", "ues": 0}
        if view.load[cell] is None:
            return {"result": "no_opinion", "why": "cell load not measured"}
        moves, added = {}, dict.fromkeys(awake, 0.0)
        for u in ues:
            heard = {c: p for c, p in view.rsrp.get(u, {}).items() if c in awake}
            if not heard:
                return {"result": "no_opinion", "why": "UE without neighbor RSRP"}
            moves[u] = max(sorted(heard), key=lambda c: heard[c])
            added[moves[u]] += view.ue_load[u] or 0.0
        receivers = sorted(set(moves.values()))
        if any(view.load[c] is None for c in receivers):
            return {"result": "no_opinion", "why": "neighbor load not measured"}
        projected = {c: float(view.load[c] or 0.0) + added[c] for c in receivers}
        worst = max(receivers, key=lambda c: projected[c])
        entry = {"cell": worst, "ues": len(ues), "load_pct": round(float(view.load[worst] or 0.0), 1),
                 "projected_pct": round(projected[worst], 1)}
        if projected[worst] > self.max_load_pct:
            return {"result": "refused", "rule": NO_NEIGHBOR_CAPACITY, **entry}
        if act.parameter == "CELL_STATE":          # com potência baixa o UE pode ficar: a carga não muda de célula na conta
            for u, c in moves.items():
                view.move(u, c)
        return {"result": "allowed", **entry}
