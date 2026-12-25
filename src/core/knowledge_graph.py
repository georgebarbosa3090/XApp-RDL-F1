"""
Grafo de conhecimento da RDL (Fases 1 e 2).

Grafo de propriedades em memória, sem dependências externas, que reúne o que a RDL sabe sobre
a rede e sobre as próprias decisões:

Nós (``kind``)                       Arestas (``relation``)
- ``cell``: nó E2 / célula           - ``NEIGHBOR_OF``: cell — cell (simétrica)
- ``parameter``: parâmetro de RC     - ``AFFECTS``: parameter → kpi
- ``kpi``: métrica E2SM-KPM          - ``PROPOSED``: xapp → action
- ``xapp``                           - ``TARGETS``: action → cell (atributo ``parameter``)
- ``action``: proposta               - ``INVOLVES``: conflict → action
- ``conflict``                       - ``RESOLVED_BY``: conflict → decision
- ``decision``                       - ``SELECTED``: decision → action
- ``policy``: política A1            - ``GOVERNS``: policy → decision (política efetiva no momento)
- ``state``: estado da rede na janela - ``OBSERVED``: decision → state (``core/state_graph.py``)

Usos:
- **Fase 1:** fonte da vizinhança entre células e das dependências parâmetro → KPI usadas pela
  Percepção; registro auditável de propostas, conflitos e decisões (exportável em JSON).
- **Fase 2:** contexto para o MAPPO (histórico de conflitos e decisões por alvo, grau de
  vizinhança), via ``context_features``.

Os eventos (ações, conflitos, decisões) têm retenção limitada (``max_events``): os mais antigos
saem com suas arestas, para o grafo não crescer sem limite.

A decisão consulta sempre a memória. Com ``track_changes``, o grafo anota o que mudou, para a ``RDLxApp`` guardar os
eventos no SDL (``take_changes``) e remontá-los depois de uma queda (``restore``). A topologia e as dependências
parâmetro → KPI não vão para o SDL: vêm da configuração a cada partida.

Um índice por alvo (célula e parâmetro) responde quais conflitos passaram por ele sem percorrer as ações do histórico,
e outro, em ordem do instante do roteamento (``t_route``), quais são recentes (docs/01 §C.8, etapa 1).
"""

import json
import threading
import time
from bisect import bisect_left, insort
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from typing import Any, Deque, Dict, Iterable, List, Optional, Set, Tuple

EVENT_KINDS = {"action", "conflict", "decision"}


@dataclass
class Node:
    id: str
    kind: str
    attrs: Dict[str, Any] = field(default_factory=dict)


_QUERIES = ("has_node", "node", "successors", "predecessors", "edge", "nodes", "neighbors", "neighbor_map",
            "affected_kpis", "shared_kpis", "conflicts_on", "routed_conflicts", "context_features")
_WRITES = ("add_node", "add_edge", "add_cell", "add_neighbors", "add_parameter", "record_action", "record_conflict",
           "record_decision")


def _counted(kind: str, fn):
    """Conta a chamada pública (consulta ou escrita); chamadas internas aninhadas não contam de novo."""
    import functools

    @functools.wraps(fn)
    def wrapper(self, *args, **kwargs):
        depth = getattr(self._tls, "depth", 0)
        if depth == 0:
            self.op_counts[kind] = self.op_counts.get(kind, 0) + 1
        self._tls.depth = depth + 1
        try:
            return fn(self, *args, **kwargs)
        finally:
            self._tls.depth = depth
    return wrapper


class KnowledgeGraph:
    def __init__(self, max_events: int = 5000):
        self.op_counts: Dict[str, int] = {"queries": 0, "writes": 0}   # painel de campanha (docs/08 §10.4)
        self._tls = threading.local()
        self.max_events = int(max_events)
        self._nodes: Dict[str, Node] = {}
        # relation -> origem -> {destino: atributos}
        self._out: Dict[str, Dict[str, Dict[str, Dict[str, Any]]]] = {}
        self._in: Dict[str, Dict[str, Dict[str, Dict[str, Any]]]] = {}
        self._events: Deque[str] = deque()
        self._tracking = False
        self._seq: Dict[str, int] = {}              # ordem de criação dos eventos, mantida entre partidas
        self._next_seq = 0
        self._dirty: Set[str] = set()               # eventos criados ou alterados desde o último take_changes
        self._gone: Set[str] = set()                # eventos que saíram pela retenção
        self._lock = threading.RLock()
        # célula -> parâmetro -> conflitos que o envolveram, na ordem em que entraram
        self._by_target: Dict[str, Dict[Any, Dict[str, None]]] = {}
        self._routed: Dict[Tuple[str, Any], List[Tuple[float, str]]] = {}       # alvo -> (t_route, conflito), ordenado
        self._targets: Dict[str, Dict[Tuple[str, Any], int]] = {}               # conflito -> alvo -> nº de ações

    # ------------------------------------------------------------------ básico
    def add_node(self, node_id: str, kind: str, **attrs: Any) -> Node:
        with self._lock:
            node = self._nodes.get(node_id)
            if node is None:
                node = Node(node_id, kind, dict(attrs))
                self._nodes[node_id] = node
                if kind in EVENT_KINDS:
                    self._seq[node_id] = self._next_seq
                    self._next_seq += 1
                    self._events.append(node_id)
                    self._evict()
            else:
                before = node.attrs.get("t_route")
                node.attrs.update(attrs)
                if node.kind == "conflict" and node.attrs.get("t_route") != before:
                    for target in self._targets.get(node_id, ()):
                        self._set_routed(target, node_id, before, node.attrs.get("t_route"))
            if self._tracking and node.kind in EVENT_KINDS:
                self._dirty.add(node_id)
            return node

    def add_edge(self, src: str, relation: str, dst: str, **attrs: Any) -> None:
        with self._lock:
            if src not in self._nodes or dst not in self._nodes:
                raise KeyError(f"aresta {src} -{relation}-> {dst}: nó inexistente")
            targets = self._out.setdefault(relation, {}).setdefault(src, {})
            old = targets.get(dst)
            if old == attrs:                        # a mesma proposta volta em cada conflito de que participa
                return
            if relation in ("TARGETS", "INVOLVES"):
                self._index_edge(src, relation, dst, old, attrs)
            targets[dst] = dict(attrs)
            self._in.setdefault(relation, {}).setdefault(dst, {})[src] = dict(attrs)
            if self._tracking:
                self._dirty.update(n for n in (src, dst) if self._nodes[n].kind in EVENT_KINDS)

    # ------------------------------------------------------------------ índice dos conflitos por alvo
    def _index_edge(self, src: str, relation: str, dst: str, old: Optional[Dict[str, Any]],
                    attrs: Dict[str, Any]) -> None:
        """Antes de gravar a aresta: ``INVOLVES`` (conflito -> ação) ou ``TARGETS`` (ação -> célula). ``old``: os
        atributos que ela já tinha, ou None."""
        if relation == "INVOLVES":
            if old is None:
                for cell, edge in self._out.get("TARGETS", {}).get(dst, {}).items():
                    self._link(src, (cell, edge.get("parameter")))
            return
        if old is not None and old.get("parameter") == attrs.get("parameter"):
            return
        for conflict in self._in.get("INVOLVES", {}).get(src, {}):
            if old is not None:
                self._unlink(conflict, (dst, old.get("parameter")))
            self._link(conflict, (dst, attrs.get("parameter")))

    def _link(self, conflict: str, target: Tuple[str, Any]) -> None:
        count = self._targets.setdefault(conflict, {})
        count[target] = count.get(target, 0) + 1
        if count[target] == 1:
            self._by_target.setdefault(target[0], {}).setdefault(target[1], {})[conflict] = None
            self._set_routed(target, conflict, None, self._nodes[conflict].attrs.get("t_route"))

    def _unlink(self, conflict: str, target: Tuple[str, Any]) -> None:
        count = self._targets.get(conflict, {})
        if target not in count:
            return
        count[target] -= 1
        if count[target] == 0:
            del count[target]
            self._by_target[target[0]][target[1]].pop(conflict, None)
            self._set_routed(target, conflict, self._nodes[conflict].attrs.get("t_route"), None)

    def _set_routed(self, target: Tuple[str, Any], conflict: str, old: Any, new: Any) -> None:
        times = self._routed.setdefault(target, [])
        if old is not None:
            i = bisect_left(times, (old, conflict))
            if i < len(times) and times[i] == (old, conflict):
                del times[i]
        if new is not None:
            insort(times, (new, conflict))

    def _unindex_node(self, node_id: str) -> None:
        """Antes de remover um conflito ou uma ação."""
        for target in list(self._targets.get(node_id, {})):
            self._targets[node_id][target] = 1
            self._unlink(node_id, target)
        self._targets.pop(node_id, None)
        for cell, edge in self._out.get("TARGETS", {}).get(node_id, {}).items():
            for conflict in self._in.get("INVOLVES", {}).get(node_id, {}):
                self._unlink(conflict, (cell, edge.get("parameter")))

    def has_node(self, node_id: str) -> bool:
        return node_id in self._nodes

    def node(self, node_id: str) -> Optional[Node]:
        return self._nodes.get(node_id)

    def successors(self, node_id: str, relation: str) -> List[str]:
        return sorted(self._out.get(relation, {}).get(node_id, {}))

    def predecessors(self, node_id: str, relation: str) -> List[str]:
        return sorted(self._in.get(relation, {}).get(node_id, {}))

    def edge(self, src: str, relation: str, dst: str) -> Optional[Dict[str, Any]]:
        return self._out.get(relation, {}).get(src, {}).get(dst)

    def nodes(self, kind: Optional[str] = None) -> List[Node]:
        return [n for n in self._nodes.values() if kind is None or n.kind == kind]

    def _remove_node(self, node_id: str) -> None:
        self._unindex_node(node_id)
        for index, reverse in ((self._out, self._in), (self._in, self._out)):
            for relation, adjacency in index.items():
                for other in list(adjacency.pop(node_id, {})):
                    reverse.get(relation, {}).get(other, {}).pop(node_id, None)
        node = self._nodes.pop(node_id, None)
        self._seq.pop(node_id, None)
        self._dirty.discard(node_id)
        if self._tracking and node is not None and node.kind in EVENT_KINDS:
            self._gone.add(node_id)

    def _evict(self) -> None:
        while len(self._events) > self.max_events:
            old = self._events.popleft()
            states = list(self._out.get("OBSERVED", {}).get(old, {}))
            self._remove_node(old)
            for state in states:                    # o estado sai com a última decisão que o viu
                if not self._in.get("OBSERVED", {}).get(state):
                    self._remove_node(state)

    # ------------------------------------------------------------------ topologia
    def add_cell(self, cell_id: str, **attrs: Any) -> None:
        self.add_node(cell_id, "cell", **attrs)

    def add_neighbors(self, a: str, b: str) -> None:
        self.add_cell(a)
        self.add_cell(b)
        self.add_edge(a, "NEIGHBOR_OF", b)
        self.add_edge(b, "NEIGHBOR_OF", a)

    def neighbors(self, cell_id: str) -> Set[str]:
        return set(self.successors(cell_id, "NEIGHBOR_OF"))

    def neighbor_map(self) -> Dict[str, Set[str]]:
        return {n.id: self.neighbors(n.id) for n in self.nodes("cell") if self.neighbors(n.id)}

    def add_parameter(self, parameter: str, kpis: Iterable[str]) -> None:
        self.add_node(f"param:{parameter}", "parameter", name=parameter)
        for kpi in kpis:
            self.add_node(f"kpi:{kpi}", "kpi", name=kpi)
            self.add_edge(f"param:{parameter}", "AFFECTS", f"kpi:{kpi}")

    def affected_kpis(self, parameter: str) -> List[str]:
        return [k.split(":", 1)[1] for k in self.successors(f"param:{parameter}", "AFFECTS")]

    def shared_kpis(self, param_a: str, param_b: str) -> Set[str]:
        return set(self.affected_kpis(param_a)) & set(self.affected_kpis(param_b))

    # ------------------------------------------------------------------ eventos
    def record_action(self, action) -> str:
        aid = f"action:{action.action_id}"
        self.add_node(aid, "action", xapp_id=action.xapp_id, parameter=action.parameter,
                      value=float(action.value), priority=int(action.priority), timestamp=float(action.timestamp))
        self.add_node(f"xapp:{action.xapp_id}", "xapp")
        self.add_cell(action.node_id)
        self.add_edge(f"xapp:{action.xapp_id}", "PROPOSED", aid)
        self.add_edge(aid, "TARGETS", action.node_id, parameter=action.parameter)
        return aid

    def record_conflict(self, conflict) -> str:
        cid = f"conflict:{conflict.conflict_id}"
        self.add_node(cid, "conflict", type=conflict.conflict_type.name, severity=conflict.severity.name,
                      description=conflict.description, detected_at=float(conflict.detected_at))
        for action in conflict.involved_xapps:
            self.add_edge(cid, "INVOLVES", self.record_action(action))
        return cid

    def record_decision(self, decision_id: str, strategy: str, selected: Iterable, conflict_ids: Iterable[str] = (),
                        policy: Optional[Dict[str, Any]] = None, source: str = "H_RDL",
                        state: Optional[Dict[str, Any]] = None) -> str:
        """``state``: estado da rede que a RDL via ao decidir (``id`` e onde está no SDL)."""
        did = f"decision:{decision_id}"
        self.add_node(did, "decision", strategy=strategy, source=source, timestamp=time.time())
        for action in selected:
            self.add_edge(did, "SELECTED", self.record_action(action))
        for conflict_id in conflict_ids:
            cid = f"conflict:{conflict_id}"
            if self.has_node(cid):
                self.add_edge(cid, "RESOLVED_BY", did)
        if policy:
            pid = "policy:" + json.dumps(policy, sort_keys=True)
            self.add_node(pid, "policy", **{k: v for k, v in policy.items()})
            self.add_edge(pid, "GOVERNS", did)
        if state:
            self.add_node(state["id"], "state", **{k: v for k, v in state.items() if k != "id"})
            self.add_edge(did, "OBSERVED", state["id"])
        return did

    # ------------------------------------------------------------------ consultas de contexto
    def conflicts_on(self, cell_id: str, parameter: Optional[str] = None, since: float = 0.0) -> List[str]:
        """Conflitos recentes que envolveram ações sobre a célula (e parâmetro)."""
        with self._lock:
            by_parameter = self._by_target.get(cell_id, {})
            chosen = by_parameter.values() if parameter is None else [by_parameter.get(parameter, {})]
            return sorted({cid for conflicts in chosen for cid in conflicts
                           if self._nodes[cid].attrs.get("detected_at", 0.0) >= since})

    def routed_conflicts(self, cell_id: str, parameter: str, since: float, until: float) -> List[str]:
        """Conflitos do alvo roteados entre ``since`` e ``until`` (inclusive), no relógio do roteador da RDL-N2. Custa
        o número de conflitos recentes, não o tamanho do histórico."""
        with self._lock:
            times = self._routed.get((cell_id, parameter), [])
            found = []
            for t, cid in times[bisect_left(times, (since, "")):]:
                if t > until:
                    break
                found.append(cid)
            return found

    def context_features(self, cell_id: str, parameter: str, since: float = 0.0) -> Dict[str, float]:
        """Atributos numéricos para o raciocínio (usados pela RDL-N2 da Fase 2)."""
        with self._lock:
            conflicts = self.conflicts_on(cell_id, parameter, since) if since > 0.0 \
                else self._by_target.get(cell_id, {}).get(parameter, {})          # todos: não precisa ordenar
            inter_cell = sum(1 for c in conflicts if self._nodes[c].attrs.get("type") == "INTER_CELL")
            resolved, proposed = self._out.get("RESOLVED_BY", {}), self._in.get("PROPOSED", {})
            decisions = {d for c in conflicts for d in resolved.get(c, ())}
            authors = [proposed[a] for a in self._in.get("TARGETS", {}).get(cell_id, ()) if proposed.get(a)]
            xapps = {min(x) if len(x) > 1 else next(iter(x)) for x in authors}
        return {
            "neighbor_count": float(len(self.neighbors(cell_id))),
            "recent_conflicts": float(len(conflicts)),
            "recent_inter_cell_conflicts": float(inter_cell),
            "recent_decisions": float(len(decisions)),
            "distinct_xapps_on_cell": float(len(xapps)),
        }

    # ------------------------------------------------------------------ exportação
    def stats(self) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for n in self._nodes.values():
            counts[n.kind] = counts.get(n.kind, 0) + 1
        counts["edges"] = sum(len(d) for adj in self._out.values() for d in adj.values())
        return counts

    def op_totals(self) -> Dict[str, int]:
        """Consultas e escritas públicas acumuladas (o painel usa a diferença por decisão)."""
        return dict(self.op_counts)

    def to_dict(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "schema": "xapp-rdl/knowledge-graph/v1",
                "nodes": [{"id": n.id, "kind": n.kind, **n.attrs} for n in self._nodes.values()],
                "edges": [{"src": s, "relation": r, "dst": d, **a}
                          for r, adj in self._out.items() for s, dsts in adj.items() for d, a in dsts.items()],
            }

    # ------------------------------------------------------------------ persistência (SDL)
    def track_changes(self) -> None:
        """Passa a anotar as mudanças; os eventos que já estão no grafo entram na primeira gravação."""
        with self._lock:
            self._tracking = True
            self._dirty.update(self._events)

    def _event_record(self, node_id: str) -> Dict[str, Any]:
        """Evento com as arestas dele e os nós que não são eventos (xApp, célula, política) a que se liga."""
        node = self._nodes[node_id]
        edges, linked = [], {}
        for relation, adjacency in self._out.items():
            edges += [[node_id, relation, dst, attrs] for dst, attrs in adjacency.get(node_id, {}).items()]
        for relation, adjacency in self._in.items():
            edges += [[src, relation, node_id, attrs] for src, attrs in adjacency.get(node_id, {}).items()]
        for src, _, dst, _ in edges:
            other = self._nodes[dst if src == node_id else src]
            if other.kind not in EVENT_KINDS:
                linked[other.id] = {"kind": other.kind, "attrs": other.attrs}
        return {"id": node_id, "kind": node.kind, "seq": self._seq[node_id], "attrs": node.attrs, "edges": edges,
                "linked": linked}

    def take_changes(self) -> Tuple[Dict[str, Dict[str, Any]], List[str]]:
        """(eventos a gravar, ids a apagar) desde a chamada anterior."""
        with self._lock:
            changed = {n: self._event_record(n) for n in self._dirty}
            gone = sorted(self._gone)
            self._dirty, self._gone = set(), set()
            return changed, gone

    def return_changes(self, changed: Iterable[str], gone: Iterable[str]) -> None:
        """A gravação falhou: as mudanças voltam para a próxima tentativa."""
        with self._lock:
            self._dirty.update(n for n in changed if n in self._nodes)
            self._gone.update(gone)

    def restore(self, records: Iterable[Dict[str, Any]], clock=time.time) -> Dict[str, int]:
        """Remonta os eventos gravados, na ordem original. ``clock``: relógio do roteador da RDL-N2, que recomeça com
        o processo; o instante do roteamento é refeito pela idade real do conflito, para um conflito de antes da
        queda não passar por recente."""
        with self._lock:
            counts = dict(self.op_counts)
            ordered = sorted(records, key=lambda r: int(r["seq"]))
            wall, now = time.time(), float(clock())
            for r in ordered:
                attrs = dict(r["attrs"], restored=True)
                if attrs.get("t_route") is not None:
                    attrs["t_route"] = now - max(0.0, wall - float(attrs.get("detected_at", 0.0)))
                self._next_seq = max(self._next_seq, int(r["seq"]))
                self.add_node(r["id"], r["kind"], **attrs)
                for other, data in r["linked"].items():
                    if other not in self._nodes:
                        self.add_node(other, data["kind"], **data["attrs"])
            for r in ordered:
                for src, relation, dst, attrs in r["edges"]:
                    if src in self._nodes and dst in self._nodes:     # o outro evento pode ter saído pela retenção
                        self.add_edge(src, relation, dst, **attrs)
            self.op_counts = counts                                    # a recarga não conta como uso na decisão
            return {"events": sum(1 for r in ordered if r["id"] in self._nodes)}

    def to_json(self, path: Optional[str] = None) -> str:
        text = json.dumps(self.to_dict(), ensure_ascii=False, indent=1, default=str)
        if path:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        return text


for _name in _QUERIES:
    setattr(KnowledgeGraph, _name, _counted("queries", getattr(KnowledgeGraph, _name)))
for _name in _WRITES:
    setattr(KnowledgeGraph, _name, _counted("writes", getattr(KnowledgeGraph, _name)))
