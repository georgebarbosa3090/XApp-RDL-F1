# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""
Decisão por janela no Near-RT RIC real (kpm-probe, ``RC_DECISION=window``), com o NORI v3.00 e um nó E2 por gNB.

A simulação para no fim de cada janela (patch 0007 do NORI) e espera o "fim de decisão" de cada nó. Por janela:

1. ``WindowAssembler`` junta o KPM de todos os nós com o mesmo instante simulado (``colletStartTime`` da v3.00, em ms)
   e, com xApps reais, espera cada uma avisar que terminou aquela janela;
2. ``RicWindows.decide`` entrega as propostas ao decisor da malha nativa (``window_decision.WindowBaseline``), no
   relógio simulado, e traduz as ações em controles por nó E2;
3. a kpm-probe envia os controles e, por último, o fim de decisão de cada nó.

Se a decisão falhar, o fim de decisão não é enviado: a simulação encerra pelo tempo-limite e a execução fica marcada
como falha, em vez de seguir com uma janela sem decisão.

Sem dependência de RMR nem de HTTP, para ser testado fora do pod.
"""

from __future__ import annotations

import json
import math
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

from src.closed_loop.multicell_loop import ACTUABLE, cell_of_meid, expand_actions, gnb_index_of_cell, nodes_by_gnb
from src.closed_loop.window_decision import EEVS, HIERARCHICAL, WindowBaseline, expand_proposals
from src.core.network_state import NetworkStateGraph

# N12X: coleta para treino da RDL-N2 (docs/08 §10.23; docs/07 §10 da Fase 2), igual ao N12, mas nas famílias B, C, D,
# E e M a RDL-N2 sorteia uma ação admissível com probabilidade EXPLORE_EPSILON e registra a probabilidade
# (``propensity``). Nunca entra em comparação de braços. A semente do sorteio é a da execução.
ARMS = ("B0", "B1", "B2", *EEVS)
EXPLORE_EPSILON = 0.5


def seed_of_run(run_id: str) -> int:
    m = re.search(r"_seed(\d+)", str(run_id))
    if not m:
        raise ValueError(f"N12X exige a semente no nome da execução (..._seed<N>): {run_id}")
    return int(m.group(1))
UES_DECLARED = "RRC.ConnMean"      # UEs conectados à célula (TS 28.552, 5.1.1.4.1)


class WindowAssembler:
    """Junta, por instante simulado, o KPM de todos os nós e os avisos das xApps. Um só thread (o do RMR)."""

    def __init__(self, ue_grace_s: float = 0.3, proposal_wait_s: float = 2.0, proposers: Sequence[str] = (),
                 wait_proposals: bool = False) -> None:
        self.ue_grace_s = ue_grace_s                # a célula sem UE não manda KPM de UEs: espera isto e segue
        self.proposal_wait_s = proposal_wait_s      # limite para os avisos (ou a espera fixa, sem lista de xApps)
        self.proposers = tuple(proposers)
        self.wait_proposals = wait_proposals
        self.reset()

    def reset(self) -> None:
        self.pending: Dict[int, Dict[str, Dict[str, Any]]] = {}
        self.marks: Dict[int, Set[Tuple[str, str]]] = {}
        self.last_closed = -1

    def add_kpm(self, meid: str, t_ms: int, kind: str, data: Any, sha: str, now: float) -> bool:
        """``kind``: "node" ou "ues". Devolve False se a janela já fechou."""
        if t_ms <= self.last_closed:
            return False
        entry = self.pending.setdefault(t_ms, {}).setdefault(meid, {})
        if kind == "ues" and "ues" in entry:
            # o relatório por UE vem em partes (o E2Term lê até 8192 bytes por mensagem): junta, sem repetir UE
            known = {u.get("ue_id") for u in entry["ues"]}
            data = entry["ues"] + [u for u in data if u.get("ue_id") not in known]
            sha = f"{entry['ues_sha256']},{sha}"
        entry.update({kind: data, f"{kind}_sha256": sha, f"{kind}_at": now})
        return True

    def add_mark(self, xapp_id: str, meid: str, t_ms: int) -> None:
        if t_ms > self.last_closed:
            self.marks.setdefault(t_ms, set()).add((xapp_id, meid))

    def missing_marks(self, t_ms: int) -> List[Tuple[str, str]]:
        """Avisos que faltam: cada xApp esperada, em cada nó da janela (elas avisam todos, com ou sem UE)."""
        have = self.marks.get(t_ms, set())
        nodes = list(self.pending.get(t_ms, {}))
        return [(x, m) for x in self.proposers for m in sorted(nodes) if (x, m) not in have]

    def _complete_at(self, t_ms: int, expected: Set[str], now: float) -> Optional[float]:
        """Instante em que o KPM da janela ficou completo, ou None.

        Com ``RRC.ConnMean`` no relatório da célula (NORI v3.00), a janela só fecha com todos os UEs que ela declara:
        um KPM perdido não pode passar por célula vazia. Sem essa medida, vale a espera ``ue_grace_s``.
        """
        got = self.pending[t_ms]
        last = 0.0
        for meid in expected:
            e = got.get(meid, {})
            if "node" not in e:
                return None
            declared = e["node"].get(UES_DECLARED)
            if declared is not None:
                if len(e.get("ues", ())) < int(declared):
                    return None
                last = max(last, e["node_at"], e.get("ues_at", 0.0))
            elif "ues" in e:
                last = max(last, e["node_at"], e["ues_at"])
            elif now - e["node_at"] >= self.ue_grace_s:
                last = max(last, e["node_at"] + self.ue_grace_s)
            else:
                return None
        return last

    def ready(self, expected: Set[str], now: float) -> Optional[int]:
        """Instante (ms) da janela a decidir agora, ou None."""
        if not expected:
            return None
        for t_ms in sorted(self.pending):
            done = self._complete_at(t_ms, expected, now)
            if done is None:
                continue
            if self.wait_proposals and now - done < self.proposal_wait_s \
                    and (not self.proposers or self.missing_marks(t_ms)):
                return None
            return t_ms
        return None

    def close(self, t_ms: int) -> Dict[str, Any]:
        """Fecha a janela: KPM por nó, avisos que faltaram e janelas anteriores que ficaram incompletas."""
        missing = self.missing_marks(t_ms) if self.wait_proposals else []
        kpm = self.pending.pop(t_ms)
        skipped = sorted(t for t in self.pending if t < t_ms)
        for t in skipped:
            self.pending.pop(t)
        self.marks = {t: m for t, m in self.marks.items() if t > t_ms}
        self.last_closed = t_ms
        for e in kpm.values():
            e.setdefault("ues", [])
        return {"kpm": kpm, "missing_marks": missing, "skipped": skipped}


def expected_gnbs(scenario: Dict[str, Any]) -> int:
    """Quantos gNBs (nós E2) o arquivo de cenário do NORI instala."""
    return len(scenario["gnbs"])


class CatalogProposals:
    """Propostas fixas do catálogo, entregues na janela em que foram emitidas (como o ``ReplayDriver`` nativo)."""

    def __init__(self, spec: Dict[str, Any], window_s: float) -> None:
        self.window_s = window_s
        self.by_window: Dict[int, List[Dict[str, Any]]] = {}
        for e in expand_proposals(spec):
            # o catálogo numera os UEs a partir de 0; na E2, o UE é o IMSI (a partir de 1)
            e = dict(e, ue=e["ue"] + 1 if e["ue"] >= 0 else -1)
            self.by_window.setdefault(int(math.floor(e["t"] / window_s + 1e-9)), []).append(e)

    def take(self, t_s: float) -> List[Dict[str, Any]]:
        return self.by_window.pop(int(round(t_s / self.window_s)) - 1, [])


def gnb_of_node_id(node_id: Any) -> Optional[int]:
    """Índice do gNB a partir de ``gnb_<índice>`` (nome nativo) ou do nome do nó no E2Mgr (``gnb_<mcc>_<mnc>_<hex>``)."""
    text = str(node_id or "")
    if text.count("_") == 1 and text.rsplit("_", 1)[-1].isdigit():
        return int(text.rsplit("_", 1)[-1])
    cell = cell_of_meid(text)
    return gnb_index_of_cell(cell) if cell is not None and cell >= 1 and text.count("_") >= 3 else None


def events_from_messages(messages: Sequence[Dict[str, Any]],
                         t_s: float) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Propostas do RMR 30000 no formato do decisor; as de nó desconhecido voltam à parte, com o motivo."""
    events, refused = [], []
    for p in messages:
        gnb = gnb_of_node_id(p.get("node_id"))
        if gnb is None or p["parameter"] not in ACTUABLE:
            refused.append({"xapp_id": p["xapp_id"], "node_id": p.get("node_id"), "parameter": p["parameter"],
                            "reason": "nó desconhecido" if gnb is None else "parâmetro não atuável"})
            continue
        ue = p.get("ue", p.get("ue_id", -1))
        events.append({"t": t_s, "xapp_id": str(p["xapp_id"]), "gnb": gnb, "parameter": str(p["parameter"]),
                       "value": float(p["value"]), "priority": int(p.get("priority", 50)),
                       "ue": int(ue) if ue is not None else -1,
                       "id": f"{p['xapp_id']}-g{gnb}-{p['parameter']}-{t_s:.3f}-{len(events):03d}",
                       "node_id": str(p.get("node_id")), **{k: p[k] for k in ("ad", "qp") if p.get(k)}})
    return events, refused


def _gnb_of_meid(meid: str) -> Optional[int]:
    cell = cell_of_meid(meid)
    return gnb_index_of_cell(cell) if cell is not None and cell >= 1 else None


class _PodBaseline(WindowBaseline):
    def __init__(self, baseline: str, factory: Optional[Callable[[], Any]], network_state=None, run_id: str = "") -> None:
        self._factory = factory
        super().__init__(baseline, network_state=network_state, run_id=run_id)

    def hierarchical_factory(self):
        if self._factory is None:
            raise RuntimeError(f"{self.baseline} exige RDL_LEVEL=N12 na implantação da kpm-probe")
        return self._factory()


class RicWindows:
    """Uma execução: o decisor do braço, novo e com SDL próprio, do primeiro KPM à desconexão dos nós."""

    def __init__(self, scenario: str, arm: str, catalog: Dict[str, Any], run_id: str,
                 closed_loop: Optional[Dict[str, Any]] = None, proposals: str = "catalog",
                 window_s: Optional[float] = None, factory: Optional[Callable[[], Any]] = None,
                 topology: Optional[Dict[str, Any]] = None,
                 initial_power_dbm: Optional[Dict[str, float]] = None) -> None:
        """``topology``: do arquivo do cenário (``_xapps``), para cenário só do RIC, fora do catálogo nativo.
        ``initial_power_dbm``: potência inicial por célula (``gnb_<índice>``), para a regra entre células."""
        if arm not in ARMS:
            raise ValueError(f"braço desconhecido: {arm} ({', '.join(ARMS)})")
        if proposals not in ("catalog", "xapps"):
            raise ValueError(f"origem das propostas desconhecida: {proposals} (catalog ou xapps)")
        if scenario not in catalog["scenarios"] and (proposals == "catalog" or not topology):
            raise ValueError(f"cenário fora do catálogo: {scenario}")
        spec = catalog["scenarios"].get(scenario) or {"topology": topology}
        self.scenario, self.arm, self.run_id, self.proposals = scenario, arm, run_id, proposals
        self.window_s = float(window_s or catalog.get("decision_window_s", 0.2))
        self.catalog = CatalogProposals(spec, self.window_s) if proposals == "catalog" else None
        topology = spec.get("topology")
        if not topology and proposals == "xapps":
            topology = ((closed_loop or {}).get("scenarios", {}).get(scenario) or {}).get("topology")
        self._topology_file = None
        self._saved = {k: os.environ.get(k) for k in ("RDL_TOPOLOGY_FILE", "RDL_SDL_NAMESPACE", "CARDL_EXPLORE", "CARDL_EXPLORE_SEED")}
        if arm == "N12X":                   # lido por cardl.hierarchy.attach_hierarchical ao montar a RDL-N2
            os.environ["CARDL_EXPLORE"] = str(EXPLORE_EPSILON)
            os.environ["CARDL_EXPLORE_SEED"] = str(seed_of_run(run_id))
        else:
            os.environ.pop("CARDL_EXPLORE", None)
            os.environ.pop("CARDL_EXPLORE_SEED", None)
        if topology:
            fd, self._topology_file = tempfile.mkstemp(suffix=".json", prefix="rdl_topology_")
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(topology, fh)
            os.environ["RDL_TOPOLOGY_FILE"] = self._topology_file
        else:
            os.environ.pop("RDL_TOPOLOGY_FILE", None)
        self.sdl_namespace = f"ric-{run_id}"
        if arm in EEVS:                      # estado da RDL próprio da execução, limpo na partida
            os.environ["RDL_SDL_NAMESPACE"] = self.sdl_namespace
            from src.infrastructure.sdl_repository import SdlRepository
            sdl = SdlRepository(namespace=self.sdl_namespace)
            sdl.clear()
            sdl.close()
        # grafo de estado da rede, refeito a cada janela com o KPM dela (auditoria e braço N12A)
        self.network_state = NetworkStateGraph(gnb_of_cell=gnb_index_of_cell)
        try:
            self.baseline = _PodBaseline(arm, factory if arm in HIERARCHICAL else None,
                                         network_state=self.network_state, run_id=run_id)
        except Exception:
            self._restore_env()
            raise
        self.windows = 0
        if self.app is not None:             # grafo guardado no SDL da execução; nada é recarregado de outra
            self.app.persist_knowledge_graph(restore=False)
            self.app.inter_cell_rules.initial_power_dbm = {k: float(v) for k, v in (initial_power_dbm or {}).items()}
        if any(((self.baseline.n2_info or {}).get("families") or {}).get("families", {}).values()):
            # essas políticas observam o KPM no formato da malha nativa, que o RIC ainda não fornece
            self.close()
            raise RuntimeError("políticas das famílias da RDL-N2 ainda não são aceitas na decisão por janela no RIC")

    @property
    def app(self) -> Any:
        """A RDLxApp da execução (para /governance, /rejections e /kg), ou None em B0–B2."""
        return getattr(self.baseline.stream, "app", None)

    def info(self) -> Dict[str, Any]:
        return {"scenario": self.scenario, "arm": self.arm, "run_id": self.run_id, "window_s": self.window_s,
                "proposals": self.proposals, "sdl_namespace": self.sdl_namespace if self.app is not None else None,
                "rdl_n2": self.baseline.n2_info, "learned_knowledge": self.baseline.learned_info,
                "footprint_routing": self.baseline.footprint_info,
                "network_state": {"hear_margin_db": self.network_state.hear_margin_db},
                "engine": "src/closed_loop/window_decision.py WindowBaseline"}

    def decide(self, t_ms: int, kpm: Dict[str, Dict[str, Any]], messages: Sequence[Dict[str, Any]] = (),
               a1_policies: Optional[Dict[str, Dict[str, Any]]] = None) -> Dict[str, Any]:
        """Decisão da janela que terminou em ``t_ms``; ``controls`` já por nó E2, na ordem de envio."""
        t_s = t_ms / 1000.0
        refused: List[Dict[str, Any]] = []
        if self.catalog is not None:
            group = self.catalog.take(t_s)
        else:
            group, refused = events_from_messages(messages, t_s)
        group = sorted(group, key=lambda e: (e["t"], e["id"]))
        effective = None
        if a1_policies and self.app is not None:
            for key, body in a1_policies.items():
                type_id, _, instance_id = key.partition(":")
                self.app.a1_policies.put_policy(type_id, instance_id, body)
            effective = self.app.a1_policies.effective_policy()
        self.network_state.update(t_s, kpm, _gnb_of_meid)
        actions, entry = self.baseline.decide(group, t_s)
        nodes = nodes_by_gnb(list(kpm))
        out = expand_actions([{"gnb": a["gnb"], "parameter": a["parameter"], "value": a["value"],
                               "xapp_id": a["xapp_id"], "action_id": a["id"], "ues": "all", "ue_id": a["ue"]}
                              for a in actions], nodes, kpm)
        self.windows += 1
        return {"decision_source": "H_RDL" if self.app is not None else self.arm, "mode": "window",
                "scenario": self.scenario, "baseline": self.arm, "t_ms": t_ms, "proposals": group,
                "refused_at_entry": refused, "decision": entry, "a1_policy": effective,
                "nodes": {str(g): m for g, m in sorted(nodes.items())}, **out}

    def close(self) -> None:
        self.baseline.close()
        if self._topology_file:
            Path(self._topology_file).unlink(missing_ok=True)
        self._restore_env()

    def _restore_env(self) -> None:
        for k, v in self._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
