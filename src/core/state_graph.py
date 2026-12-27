# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""
Grafo de estado da rede: como a RAN estava no fim de cada janela (docs/02 §4.5.1).

O grafo de conhecimento (``knowledge_graph.py``) guarda o que a RDL decidiu; este guarda o que ela via ao decidir.
Fica na memória da RDL, no Near-RT RIC. Depois dos controles, vai para o SDL (Redis). Só o braço B3FG o
consulta para decidir (``state_advisor.py``); nos demais, só registra.

Nós (``kind``)                                Arestas (``relation``)
- ``state``: a janela (execução e instante)   - ``HAS_CELL``: state -> cell_state
- ``cell_state``: carga, UEs e ajustes        - ``STATE_OF``: cell_state -> cell (a do grafo de conhecimento)
- ``slice_state``: medidas da fatia           - ``NEIGHBOR_OF``: cell_state - cell_state (simétrica)
- ``ue_state``: medidas do UE                 - ``HAS_SLICE``: cell_state -> slice_state
- ``cell``: só o identificador                - ``CONNECTED_TO``: ue_state -> cell_state (a servidora)
                                              - ``IN_SLICE``: ue_state -> slice_state
                                              - ``MEASURES``: ue_state -> cell_state (atributo ``rsrp_dbm``)

O id dos nós de estado leva a janela: um UE que troca de célula não fica ligado às duas quando várias janelas vão para o
mesmo banco (Neo4j, por ``MERGE``). O estado de toda janela é o atual; só o das janelas com decisão é guardado.
"""

import threading
from collections import OrderedDict
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

SCHEMA = "xapp-rdl/state-graph/v1"
CELL_SETTINGS = ("tx_power_dbm", "a3_offset_db", "sleeping", "prb_quota", "scheduler_weight")


def _attrs(**values: Any) -> Dict[str, Any]:
    """Medida que o KPM não trouxe fica fora: ausente não é zero."""
    return {k: round(v, 3) if isinstance(v, float) else v for k, v in values.items() if v is not None}


class StateGraph:
    def __init__(self, run_id: str, max_snapshots: int = 500):
        self.run_id = run_id
        self.max_snapshots = int(max_snapshots)
        self._current: Optional[Dict[str, Any]] = None
        self._kept: "OrderedDict[int, Dict[str, Any]]" = OrderedDict()     # janelas com decisão
        self._dirty: List[int] = []
        self._gone: List[int] = []
        self._lock = threading.RLock()

    def state_id(self, t_ms: int) -> str:
        return f"state:{self.run_id}:{int(t_ms)}"

    def observe(self, t_ms: int, samples: Mapping[str, Any], cells: Optional[Mapping[str, Mapping[str, Any]]] = None,
                neighbors: Optional[Mapping[str, Iterable[str]]] = None,
                ue_delay_ms: Optional[Mapping[str, float]] = None) -> str:
        """Estado da janela que terminou em ``t_ms``. ``samples``: célula -> ``CellSample``; ``cells``: ajustes em
        vigor (``RanState.cells``); ``neighbors``: vizinhança da configuração. Devolve o id do estado."""
        sid = self.state_id(t_ms)
        names = sorted(set(samples) | set(cells or {}))
        nodes: List[Dict[str, Any]] = [{"id": sid, "kind": "state", "run_id": self.run_id, "t_ms": int(t_ms),
                                        "cells": len(names), "ues": sum(len(s.ues) for s in samples.values())}]
        edges: List[Dict[str, Any]] = []

        def edge(src: str, relation: str, dst: str, **attrs: Any) -> None:
            edges.append({"src": src, "relation": relation, "dst": dst, **attrs})

        for name in names:
            sample, settings = samples.get(name), (cells or {}).get(name) or {}
            cid = f"{sid}/{name}"
            nodes.append({"id": name, "kind": "cell"})
            nodes.append({"id": cid, "kind": "cell_state", "cell": name,
                          **_attrs(load_pct=getattr(sample, "load_pct", None),
                                   ues=len(sample.ues) if sample is not None else None,
                                   **{k: settings.get(k) for k in CELL_SETTINGS})})
            edge(sid, "HAS_CELL", cid)
            edge(cid, "STATE_OF", name)
            for other in sorted((neighbors or {}).get(name, ())):
                if other in names:
                    edge(cid, "NEIGHBOR_OF", f"{sid}/{other}")
            if sample is None:
                continue
            for sst, s in sorted(sample.slices.items()):
                fid = f"{cid}/sst{sst}"
                nodes.append({"id": fid, "kind": "slice_state", "cell": name, "sst": int(sst),
                              **_attrs(ues=s.ues, thp_mbps=s.thp_mbps, prb_used=s.prb_used, delay_ms=s.delay_ms)})
                edge(cid, "HAS_SLICE", fid)
            for ue in sample.ues:
                uid = f"{sid}/ue{ue.ue_id}"
                nodes.append({"id": uid, "kind": "ue_state", "ue": str(ue.ue_id),
                              **_attrs(sst=ue.sst, sinr_db=ue.sinr_db, thp_mbps=ue.thp_mbps,
                                       delay_ms=(ue_delay_ms or {}).get(str(ue.ue_id)))})
                edge(uid, "CONNECTED_TO", cid)
                if ue.sst in sample.slices:
                    edge(uid, "IN_SLICE", f"{cid}/sst{ue.sst}")
                for other, rsrp in sorted(ue.rsrp_dbm.items()):
                    if other in names:
                        edge(uid, "MEASURES", f"{sid}/{other}", **_attrs(rsrp_dbm=rsrp))
        with self._lock:
            self._current = {"schema": SCHEMA, "state_id": sid, "t_ms": int(t_ms), "nodes": nodes, "edges": edges}
        return sid

    def keep(self) -> None:
        """Houve decisão nesta janela: o estado dela é guardado. Acima de ``max_snapshots``, sai o mais antigo."""
        with self._lock:
            if self._current is None or self._current["t_ms"] in self._kept:
                return
            t_ms = self._current["t_ms"]
            self._kept[t_ms] = self._current
            self._dirty.append(t_ms)
            while len(self._kept) > self.max_snapshots:
                old, _ = self._kept.popitem(last=False)
                if old in self._dirty:
                    self._dirty.remove(old)
                self._gone.append(old)

    # ------------------------------------------------------------------ consultas
    def current(self) -> Optional[Dict[str, Any]]:
        return self._current

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            graph = self._current
            counts: Dict[str, Any] = {"state_id": graph["state_id"] if graph else None, "kept": len(self._kept)}
            for n in graph["nodes"] if graph else ():
                counts[n["kind"]] = counts.get(n["kind"], 0) + 1
            counts["edges"] = len(graph["edges"]) if graph else 0
            return counts

    def history(self, since: int = -1, limit: Optional[int] = None) -> Dict[str, Any]:
        """Os estados guardados depois de ``since`` (ms), no máximo ``limit``, num grafo só e no formato de
        ``KnowledgeGraph.to_dict``. ``last_t_ms``: o último incluído, para pedir o lote seguinte (None: acabou)."""
        with self._lock:
            nodes: Dict[str, Dict[str, Any]] = {}
            edges: List[Dict[str, Any]] = []
            times = [t for t in sorted(self._kept) if t > since][:limit]
            for graph in (self._kept[t] for t in times):
                nodes.update((n["id"], n) for n in graph["nodes"])
                edges += graph["edges"]
            return {"schema": SCHEMA, "run_id": self.run_id, "last_t_ms": times[-1] if times else None,
                    "nodes": list(nodes.values()), "edges": edges}

    # ------------------------------------------------------------------ persistência (SDL)
    def take_changes(self) -> Tuple[Optional[Dict[str, Any]], Dict[int, Dict[str, Any]], List[int]]:
        """(estado atual, estados a guardar, instantes a apagar) desde a chamada anterior."""
        with self._lock:
            changed, gone = {t: self._kept[t] for t in self._dirty}, self._gone
            self._dirty, self._gone = [], []
            return self._current, changed, gone

    def return_changes(self, changed: Iterable[int], gone: Iterable[int]) -> None:
        """A gravação falhou: as mudanças voltam para a próxima tentativa."""
        with self._lock:
            self._dirty = sorted({*self._dirty, *(t for t in changed if t in self._kept)})
            self._gone = sorted({*self._gone, *gone})
