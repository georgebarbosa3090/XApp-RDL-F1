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
import logging
import math
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

from src.closed_loop.implicit_watch import ImplicitWatch
from src.closed_loop.multicell_loop import ACTUABLE, cell_of_meid, expand_actions, gnb_index_of_cell, nodes_by_gnb
from src.closed_loop.ric_xapps import samples_from_nori, ue_delay_ms
from src.closed_loop.window_decision import (EEVS, EXPLORE_EPSILON, HIERARCHICAL, WindowBaseline, _arrival,
                                             expand_proposals)

ARMS = ("B0", "B1", "B2", *EEVS)
STATE_GRAPH_OFF = ("0", "false", "no")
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
        self.missing_streak = 0                     # janelas seguidas, até a última, fechadas sem algum aviso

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
        self.missing_streak = self.missing_streak + 1 if missing else 0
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
    """Propostas do RMR 30000, na ordem de chegada (``ProposalWindow.drain``), no formato do decisor; ``arrival`` guarda
    essa ordem dentro da janela. As de nó desconhecido voltam à parte, com o motivo."""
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
                       "ue": int(ue) if ue is not None else -1, "arrival": len(events) + 1,
                       "id": f"{p['xapp_id']}-g{gnb}-{p['parameter']}-{t_s:.3f}-{len(events):03d}",
                       "node_id": str(p.get("node_id")), **{k: p[k] for k in ("ad", "qp") if p.get(k)}})
    return events, refused


class _PodBaseline(WindowBaseline):
    def __init__(self, baseline: str, factory: Optional[Callable[[], Any]]) -> None:
        self._factory = factory
        super().__init__(baseline)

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
        seed = re.search(r"_seed(\d+)", run_id)
        if arm == "N12X" and seed is None:
            raise ValueError(f"N12X exige a semente no nome da execução (..._seed<n>): {run_id}")
        spec: Dict[str, Any] = catalog["scenarios"].get(scenario) or {"topology": topology}
        self.scenario, self.arm, self.run_id, self.proposals = scenario, arm, run_id, proposals
        self.window_s = float(window_s or catalog.get("decision_window_s", 0.2))
        self.catalog = CatalogProposals(spec, self.window_s) if proposals == "catalog" else None
        # evento do cenário que não vem de xApp (a falha de célula do S13): com xApps reais, também entra pelo catálogo
        roles = (closed_loop or {}).get("roles", {})
        self.scenario_events = CatalogProposals(
            {"proposals": [p for p in spec.get("proposals", []) if roles.get(p["xapp_id"], {}).get("replay_catalog")]},
            self.window_s) if proposals == "xapps" else None
        topology = spec.get("topology")
        if not topology and proposals == "xapps":
            topology = ((closed_loop or {}).get("scenarios", {}).get(scenario) or {}).get("topology")
        self._topology_file = None
        self._saved = {k: os.environ.get(k) for k in ("RDL_TOPOLOGY_FILE", "RDL_SDL_NAMESPACE", "CARDL_EXPLORE",
                                                        "CARDL_EXPLORE_SEED")}
        # só o N12X sorteia, com a semente da simulação, qualquer que seja o ambiente do pod
        os.environ.pop("CARDL_EXPLORE", None)
        if arm == "N12X" and seed is not None:
            os.environ.update(CARDL_EXPLORE=str(EXPLORE_EPSILON), CARDL_EXPLORE_SEED=seed[1])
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
        self.baseline = _PodBaseline(arm, factory if arm in HIERARCHICAL else None)
        self.windows = 0
        # conflito implícito, em todos os braços: só registra (implicit_watch.py)
        self.implicit = None if os.getenv("RDL_IMPLICIT_WATCH", "true").strip().lower() in STATE_GRAPH_OFF else ImplicitWatch()
        # grafo de estado da rede (core/state_graph.py): só registra o que a RDL via; nenhuma decisão o consulta
        self.state_graph = None
        self._state_info: Dict[str, Any] = {}
        if self.app is not None and os.getenv("RDL_STATE_GRAPH", "true").strip().lower() not in STATE_GRAPH_OFF:
            from src.core.state_graph import StateGraph
            self.state_graph = StateGraph(run_id, int(os.getenv("RDL_STATE_MAX_SNAPSHOTS", "500")))
        if self.app is not None:             # grafo guardado no SDL da execução; nada é recarregado de outra
            self.app.persist_knowledge_graph(restore=False)
            self.app.memory.deferred = True   # nada vai ao SDL dentro da decisão: quem chama usa save_window
            self.app.inter_cell_rules.initial_power_dbm = {k: float(v) for k, v in (initial_power_dbm or {}).items()}
        info = self.baseline.n2_info or {}
        # essas políticas observam o KPM da janela: sem ele, a RDL-N2 cairia na reserva sem avisar
        self.needs_kpm = any((info.get("families") or {}).get("families", {}).values())
        if arm == "N12X" and not info.get("explore_epsilon"):
            self.close()
            raise RuntimeError("N12X sem sorteio: o pacote da Fase 2 no pod não tem a exploração")

    @property
    def app(self) -> Any:
        """A RDLxApp da execução (para /governance, /rejections e /kg), ou None em B0–B2."""
        return getattr(self.baseline.stream, "app", None)

    def info(self) -> Dict[str, Any]:
        return {"scenario": self.scenario, "arm": self.arm, "run_id": self.run_id, "window_s": self.window_s,
                "proposals": self.proposals, "sdl_namespace": self.sdl_namespace if self.app is not None else None,
                "rdl_n2": self.baseline.n2_info, "engine": "src/closed_loop/window_decision.py WindowBaseline"}

    def observe_state(self, t_ms: int, kpm: Dict[str, Dict[str, Any]],
                      cells: Optional[Dict[str, Dict[str, Any]]] = None) -> None:
        """Monta o estado da rede no fim da janela, antes da decisão, para ela ficar ligada a ele. Nunca impede a
        decisão: em caso de erro, a janela fica sem estado e o motivo vai para ``save_window``."""
        self._state_info = {}
        if self.state_graph is None:
            return
        self.app.observed_state = None
        started = time.perf_counter()
        try:
            delays = {str(u["ue_id"]): ue_delay_ms(u.get("measurements") or {})
                      for e in kpm.values() for u in e.get("ues") or []}
            sid = self.state_graph.observe(t_ms, samples_from_nori(kpm, t_ms / 1000.0, cells), cells,
                                           self.app.inter_cell_rules.neighbors, delays)
            self.app.observed_state = {"id": sid, "run_id": self.run_id, "t_ms": int(t_ms),
                                       "sdl_namespace": self.sdl_namespace, "sdl_key": self.app.memory.state_key(t_ms)}
            self._state_info = {"state_id": sid}
        except Exception as exc:  # noqa: BLE001
            self._state_info = {"error": f"{type(exc).__name__}: {exc}"}
        self._state_info["build_ms"] = round((time.perf_counter() - started) * 1000.0, 3)

    def watch_implicit(self, t_ms: int, kpm: Dict[str, Dict[str, Any]], cells: Dict[str, Dict[str, Any]],
                       sliced: bool) -> List[Dict[str, Any]]:
        """Conflitos implícitos novos na janela, para o registro. Chamar depois dos controles: nada aqui volta à decisão."""
        return [] if self.implicit is None else self.implicit.observe(t_ms, kpm, cells, sliced)

    def save_window(self) -> Optional[Dict[str, Any]]:
        """Grava no SDL, depois dos controles, os registros da decisão, o grafo de conhecimento e o de estado.

        Devolve o registro do grafo de estado, ou None se ele estiver desligado. Sem o SDL, os registros da decisão
        falham (``SdlIndisponivel``) e a execução não vale; os grafos esperam a próxima gravação."""
        if self.app is not None:
            self.app.save_to_sdl()
        if self.state_graph is None:
            return None
        info = dict(self._state_info, **{k: v for k, v in self.state_graph.stats().items() if k != "state_id"})
        current, changed, gone = self.state_graph.take_changes()
        started = time.perf_counter()
        try:
            info["bytes"] = self.app.memory.save_state_graph(current, changed, gone)
        except Exception as exc:  # noqa: BLE001 - a próxima gravação leva estas mudanças
            self.state_graph.return_changes(changed, gone)
            info["error"] = f"{type(exc).__name__}: {exc}"
        info["save_ms"] = round((time.perf_counter() - started) * 1000.0, 3)
        return info

    def decide(self, t_ms: int, kpm: Dict[str, Dict[str, Any]], messages: Sequence[Dict[str, Any]] = (),
               a1_policies: Optional[Dict[str, Dict[str, Any]]] = None, native: Optional[Dict[str, Any]] = None,
               offered: Optional[Dict[int, float]] = None) -> Dict[str, Any]:
        """Decisão da janela que terminou em ``t_ms``; ``controls`` já por nó E2, na ordem de envio.

        ``native`` e ``offered``: KPM da janela e oferta por UE de ``ric_xapps.NativeKpm``, para a RDL-N2."""
        if native is not None:
            self.baseline.observe_kpm(native, offered)
        elif self.needs_kpm:
            raise RuntimeError("políticas das famílias da RDL-N2 sem o KPM da janela")
        t_s = t_ms / 1000.0
        refused: List[Dict[str, Any]] = []
        if self.catalog is not None:
            group = self.catalog.take(t_s)
        else:
            group, refused = events_from_messages(messages, t_s)
            events = self.scenario_events.take(t_s) if self.scenario_events is not None else []
            group += [dict(e, node_id=f"gnb_{e['gnb']}", scenario_event=True) for e in events]
        group = sorted(group, key=_arrival)
        effective = None
        if a1_policies and self.app is not None:
            for key, body in a1_policies.items():
                type_id, _, instance_id = key.partition(":")
                self.app.a1_policies.put_policy(type_id, instance_id, body)
            effective = self.app.a1_policies.effective_policy()
        actions, entry = self.baseline.decide(group, t_s)
        if group and self.app is not None and self.app.observed_state is not None:
            self.state_graph.keep()
        if self.implicit is not None:
            self.implicit.decided(group, actions, t_s)
        nodes = nodes_by_gnb(list(kpm))
        out = expand_actions([{"gnb": a["gnb"], "parameter": a["parameter"], "value": a["value"],
                               "xapp_id": a["xapp_id"], "action_id": a["id"], "ues": "all", "ue_id": a["ue"],
                               "skip_ues": [u["ue"] for u in (entry.get("uncovered_ues") or {}).get(a["id"], [])]}
                              for a in actions], nodes, kpm)
        self.windows += 1
        return {"decision_source": "H_RDL" if self.app is not None else self.arm, "mode": "window",
                "scenario": self.scenario, "baseline": self.arm, "t_ms": t_ms, "proposals": group,
                "refused_at_entry": refused, "decision": entry, "a1_policy": effective,
                "nodes": {str(g): m for g, m in sorted(nodes.items())}, **out}

    def close(self) -> None:
        if self.app is not None:
            try:
                self.app.save_to_sdl()              # o que uma janela interrompida deixou à espera
            except Exception as exc:  # noqa: BLE001 - o encerramento segue; a falha já invalidou a execução
                logging.getLogger(__name__).error("registros da última janela não gravados no SDL: %s", exc)
        self.baseline.close()
        if self._topology_file:
            Path(self._topology_file).unlink(missing_ok=True)
        for k, v in self._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
