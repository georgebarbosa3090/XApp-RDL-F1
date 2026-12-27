# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""
Decisão por janela, comum à simulação nativa e ao RIC real.

Um só código decide nos dois ambientes: o orquestrador da malha nativa (``scripts/closed_loop/orchestrator.py``,
KPM pelo socket do ns-3), o executor de cronograma (``scripts/certification/run_conflict_experiment.py``) e a
kpm-probe no Near-RT RIC (``src/closed_loop/ric_windows.py``, KPM pela E2). Muda só de onde vêm o KPM e as
propostas e para onde vão as ações.

- ``WindowBaseline``: decide as propostas de uma janela em qualquer braço (B0–B3, ablações, N12 e variantes);
- ``HrdlStream``: o pipeline real da xApp RDL, uma janela por vez, no relógio simulado;
- ``BoundsCheck``: só a checagem de limites da RDL, para o B2V;
- ``expand_proposals``: propostas periódicas do catálogo como eventos no tempo.
"""

from __future__ import annotations

import logging
import os
import time as _time
from typing import Any, Dict, List, Tuple, cast

from src.core import baselines as bl
from src.core.slice_throughput import SliceThroughput

# O que cada ablação desliga: as dependências parâmetro -> KPIs (conflito indireto) e as regras entre células
KNOWLEDGE_ABLATION = {"B3I": ("indirect",), "B3C": ("inter_cell",), "B3K": ("indirect", "inter_cell")}
EEVS = {"B3": "additive", "B3A": "additive", "B3M": "mean", "B3S": "additive", "N12": "additive", "N12X": "additive",
        "N12G": "additive", "N12R": "additive", "N12M": "additive", "N12RM": "additive",
        "B3T": "additive", "B3R": "additive", "B3TR": "additive", "B3F": "additive",
        **{b: "additive" for b in KNOWLEDGE_ABLATION}}
# Correções da RDL-N1 em avaliação (pré-registro 18). B3T: termo de vazão medido por fatia; B3R: a xApp pode desfazer a
# própria redução de potência ou religar a célula antes de 1 s; B3TR: as duas. O B3 continua sem nenhuma.
MEASURED_THROUGHPUT = {"B3T", "B3TR"}
SERVICE_RETURN = {"B3R", "B3TR"}
# B3F: termo de SLA da cota de PRB medido por fatia, o atendimento da pior atendida (pré-registro 22). Só isso muda do B3
MEASURED_SERVICE = {"B3F"}
# Braço usado quando nenhum é pedido: a RDL-N1 em uso. É o B3F desde 2026-12-24 (decisão do autor, pré-registro 22). Os
# nomes não mudam de sentido: o B3 segue com o termo de SLA original, para repetir as campanhas publicadas.
DEFAULT_ARM = "B3F"
# N12: RDL hierárquica, RDL-N1 e RDL-N2 juntas (decisão do autor de 2026-11-20): o pipeline do B3 com o raciocínio
# trocado pelo roteador da Fase 2 (XApp-RDL-F2, cardl/hierarchy.py): baixa complexidade na RDL-N1 (TVS/EEVS), alta
# na RDL-N2 (MAPPO com restrições; fora do escopo do modelo, reserva na RDL-N1). A Fase 1 não importa a Fase 2:
# o caminho vem de RDL_F2_ROOT (padrão: repositório irmão XApp-RDL-F2).
HIERARCHICAL = {"N12", "N12X", "N12G", "N12R", "N12RM", "N12M"}
# N12X: coleta para o treino (docs/07 §8 e §10 da Fase 2). Igual ao N12, mas a RDL-N2 sorteia, nas famílias B, C, D, E
# e M, uma ação admissível com probabilidade EXPLORE_EPSILON (senão, a da RDL-N1) e registra a probabilidade. Nunca
# entra em comparação de braços.
EXPLORE_EPSILON = 0.5
# N12G: ablação do grafo de conhecimento (2026-12-14). Igual ao N12, mas o roteador não usa o critério do grafo
# (conflito recorrente no mesmo alvo dentro de RDL_KG_LOOKBACK_S): só C(c, s) >= RDL_COMPLEXITY_THRESHOLD leva à
# RDL-N2. O grafo continua registrando conflitos e decisões; só deixa de pesar no roteamento.
KG_ABLATION = {"N12G"}
KG_DISABLED_THRESHOLD = 10 ** 9
# Quem decide a disputa de teto de PRB (família A) na RDL-N2: o valor da implantação (CARDL_FAMILIA_A; no Helm,
# rdl.familiaA, "regra_medida" desde 2026-12-17, pelo pré-registro 16; antes dela, "regra"). Três braços fixam a
# escolha, para comparação: N12R, a regra fixa sobre o KPM por fatia; N12RM, a mesma regra com as vazões já medidas em
# outros tetos (pré-registro 16); N12M, o modelo. No pré-registro 15 e antes, o N12 usava o modelo.
FAMILY_A = {"N12R": "regra", "N12RM": "regra_medida", "N12M": "modelo"}
# B3S: ablação do slew-rate (docs/08, item 6a): o B3 com o Refinement limitando o passo em relação ao último
# valor aplicado (3 dB de potência, 30 pontos de PRB). Desligado no B3 porque muda a semântica pré-registrada.
SLEW_RATE = {"B3S"}


def expand_proposals(spec: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Expande as propostas periódicas do catálogo em eventos ordenados no tempo."""
    events = []
    for p in spec["proposals"]:
        period = float(p.get("period", 0))
        t = float(p["start"])
        end = float(p["end"])
        while t < end - 1e-9:
            events.append({
                "t": round(t, 6),
                "xapp_id": p["xapp_id"],
                "gnb": int(p["gnb"]),
                "parameter": p["parameter"],
                "value": float(p["value"]),
                "priority": int(p["priority"]),
                "ue": int(p.get("ue", -1)),
                "id": f"{p['xapp_id']}-g{p['gnb']}-{p['parameter']}-{t:.3f}",
            })
            if period <= 0:
                break
            t += period
    events.sort(key=lambda e: (e["t"], e["id"]))
    return events


def _target(e: Dict[str, Any]) -> Tuple[int, str, int]:
    return (e["gnb"], e["parameter"], e["ue"])


def _arrival(e: Dict[str, Any]) -> Tuple[float, int, str]:
    """Ordem de chegada. No RIC, todas as propostas da janela têm o mesmo ``t`` e ``arrival`` traz a ordem de recepção
    no RMR; sem ele (catálogo e malha nativa, em que não há recepção), o empate é pelo id."""
    return (e["t"], int(e.get("arrival", 0)), e["id"])


def ablate_knowledge(app, parts) -> None:
    """Desliga partes do conhecimento da RDL-N1 nesta instância da xApp. Só existe no executor de experimentos:
    a xApp em produção não tem essa opção, porque ela remove uma proteção.

    - ``indirect``: sem a tabela parâmetro -> KPIs, a percepção não detecta conflito indireto;
    - ``inter_cell``: nenhum par de ações viola regra entre células, nem na percepção nem no EEVS.

    Continuam ativos o conflito direto (TVS), o Safety Guard (inclusive o destino conhecido do handover), o
    Refinement e o registro das decisões."""
    unknown = set(parts) - {"indirect", "inter_cell"}
    if unknown:
        raise ValueError(f"ablação desconhecida: {sorted(unknown)}")
    if "indirect" in parts:
        app.perception.kpi_dependency_graph = {}
    if "inter_cell" in parts:
        app.inter_cell_rules.pair_conflict = lambda a, b, check_time=False: None


class _SimClock:
    def __init__(self):
        self.now = 0.0

    def time(self) -> float:
        return self.now


class HrdlStream:
    """
    Pipeline real da xApp RDL decidindo uma janela por vez, no relógio simulado. Usado pelo
    B3 em malha aberta (baseline_b3, todas as janelas em sequência) e pelo orquestrador da
    malha fechada (scripts/closed_loop/orchestrator.py, uma janela a cada KPM do ns-3).
    """

    def __init__(self, reasoning_factory=None, knowledge_ablation=()):
        """``reasoning_factory(app, clock)``: troca o raciocínio da xApp (ex.: RDL hierárquica N1 + N2 da Fase 2,
        ``cardl.hierarchy.attach_hierarchical``) antes da captura das resoluções; ``clock`` é o relógio simulado.
        ``knowledge_ablation``: partes do conhecimento desligadas (``ablate_knowledge``)."""
        os.environ.setdefault("RDL_MODE", "OFFLINE_SIMULATION")
        os.environ.setdefault("RAN_BACKEND", "NORI_NS3")   # o SDL vem do DBaaS (DBAAS_SERVICE_HOST), como no RIC
        from src.conflict_types import XAppAction
        from src.rdl_xapp import RDLxApp

        self._XAppAction = XAppAction
        self._clock = _SimClock()
        logging.disable(logging.INFO)  # mantém a saída ao vivo legível; avisos continuam visíveis
        # Sem servidores HTTP (8080/8081): o executor só chama o pipeline de decisão
        self.app = RDLxApp(serve_http=False)
        ablate_knowledge(self.app, knowledge_ablation)
        # Nos experimentos, quem liga o termo de SLA medido é o braço (``WindowBaseline``), e não o padrão da xApp
        self.app.reasoning.slice_service = None
        # Histerese (Refinement) e janela de ping-pong entre células (Perception) no relógio simulado:
        # as janelas são decididas em sequência, em milissegundos de tempo real. O relógio é
        # injetado nos dois componentes; o módulo time não é mais trocado.
        self.app.perception.clock = self._clock.time
        self.app.refinement.clock = self._clock.time
        if reasoning_factory is not None:
            reasoning_factory(self.app, self._clock.time)
        self._dispatched: List[str] = []
        self._resolutions: List[Dict[str, Any]] = []

        def capture_dispatch(decision, decision_latency_ms=None):
            action = decision.selected_actions[0]
            self._dispatched.append(action.action_id)
            self.app.perception.commit_actions([action])  # aplicada na RAN simulada (sem E2/ACK)
            return f"sim-{action.action_id}"

        original_resolve = self.app.reasoning.resolve

        def capture_resolve(conflict):
            resolution = original_resolve(conflict)
            record: Dict[str, Any] = {
                "conflict_type": conflict.conflict_type.name,
                "involved": [a.action_id for a in conflict.involved_xapps],
                "winners": [a.action_id for a in resolution.winning_actions],
                "strategy": resolution.strategy_used.name,
            }
            trace = getattr(self.app.reasoning, "trace_last", None)
            if callable(trace):                   # RDL hierárquica: nível, C(c, s), grafo, origem e reserva
                record.update(cast(Dict[str, Any], trace()))
            self._resolutions.append(record)
            return resolution

        self.app.dispatcher.dispatch_control = capture_dispatch
        self.app.reasoning.resolve = capture_resolve

        # Motivo de cada proposta não atendida, inclusive sem conflito (Safety Guard, histerese do alvo): vai para o
        # registro da janela ("rejections"). Antes, uma recusa sem conflito só aparecia como proposta não selecionada
        # (docs/08 §10.15 e §10.16).
        self._rejections: List[Dict[str, Any]] = []
        original_record = self.app.proposals.record

        def capture_record(action, reason, detail="", *args, **kwargs):
            entry = original_record(action, reason, detail, *args, **kwargs)
            self._rejections.append({"action_id": entry["action_id"], "reason": entry["reason"],
                                     "detail": entry["detail"], "winner": entry.get("winner_action_id")})
            return entry

        self.app.proposals.record = capture_record

    def decide(self, group: List[Dict[str, Any]], t_close: float) -> Tuple[List[str], Dict[str, Any]]:
        """Decide as propostas de uma janela. Retorna os ids selecionados e o registro da janela."""
        self._clock.now = t_close
        # UE do handover no alvo (docs/08 §10.9), como no B1/B2 (_target); sem UE (catálogo: -1) o alvo não muda
        actions = [self._XAppAction(xapp_id=e["xapp_id"], node_id=f"gnb_{e['gnb']}", parameter=e["parameter"],
                                    value=e["value"], priority=e["priority"], action_id=e["id"],
                                    timestamp=t_close,
                                    ue_id=int(e["ue"]) if int(e.get("ue", -1)) >= 0 else None,
                                    # contexto da xApp que propôs (degradação apontada pelo AD no handover do TS,
                                    # docs/08 §A.5; previsão do QP que o TS usou, relatório "TS, AD e QP",
                                    # alternativa 2), lido pela observação das famílias da RDL-N2
                                    context_features={k: e[k] for k in ("ad", "qp") if e.get(k)} or None)
                   for e in group]
        before, res_before, rej_before = len(self._dispatched), len(self._resolutions), len(self._rejections)
        guard = getattr(self.app, "guard_events", [])
        guard_before = len(guard)
        released_before = len(self.app.refinement.released)
        kg = getattr(self.app, "knowledge_graph", None)
        kg_before = kg.op_totals() if kg is not None and hasattr(kg, "op_totals") else None
        started = _time.perf_counter()
        self.app.process_actions(actions)
        latency_ms = (_time.perf_counter() - started) * 1000.0
        selected = self._dispatched[before:]
        entry = {"t_close": round(t_close, 6), "proposal_ids": [e["id"] for e in group],
                 "selected": selected, "resolutions": self._resolutions[res_before:] + guard[guard_before:],
                 "rejections": self._rejections[rej_before:],
                 "decision_wall_ms": round(latency_ms, 3), "rule": "hrdl-pipeline"}
        released = self.app.refinement.released[released_before:]
        if released:                              # retornos aceitos dentro da trava (B3R e B3TR)
            entry["service_returns"] = released
        if kg_before is not None:                 # consultas e escritas no grafo nesta decisão (docs/08 §10.4)
            after = kg.op_totals()
            entry["kg_queries"] = after["queries"] - kg_before["queries"]
            entry["kg_writes"] = after["writes"] - kg_before["writes"]
        return selected, entry

    def close(self) -> None:
        logging.disable(logging.NOTSET)
        self.app.stop()


NOT_SELECTED = "NOT_SELECTED"       # o mesmo motivo que a sonda manda à xApp quando o braço não registra outro


class BoundsCheck:
    """A checagem de limites da RDL (``Refinement.check_bounds``) sem o resto dela, para o B2V (pré-registro 30).

    É a função que a RDL chama antes da arbitragem, com os mesmos limites: os físicos, a faixa de potência do cenário e o
    destino do handover na topologia (``RDL_TOPOLOGY_FILE``). Não há SDL, trava de tempo, grafo nem política A1."""

    def __init__(self) -> None:
        from src.conflict_types import XAppAction
        from src.core.inter_cell import InterCellRules, load_inter_cell_config
        from src.core.refinement import Refinement

        self._XAppAction = XAppAction
        rules = InterCellRules.from_config(load_inter_cell_config())
        known = set(rules.neighbors)
        self._guard = Refinement(memory=None)
        self._guard.tx_power_limits_lookup = lambda: rules.tx_power_limits_dbm
        self._guard.handover_target_check = lambda action: not known or rules.handover_target(action) in known

    def split(self, group: List[Dict[str, Any]], t_close: float) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """(propostas dentro dos limites, recusas no formato de ``rejections`` da RDL)."""
        from src.core.proposal_registry import SAFETY
        safe, refused = [], []
        for e in group:
            ok, why = self._guard.check_bounds(self._XAppAction(
                xapp_id=e["xapp_id"], node_id=f"gnb_{e['gnb']}", parameter=e["parameter"], value=e["value"],
                priority=e["priority"], action_id=e["id"], timestamp=t_close,
                ue_id=int(e["ue"]) if int(e.get("ue", -1)) >= 0 else None))
            if ok:
                safe.append(e)
            else:
                refused.append({"action_id": e["id"], "reason": SAFETY, "detail": why, "winner": None})
        return safe, refused


class WindowBaseline:
    """Decide as propostas de uma janela. B0/B1/B2 como no executor; B2V, o B2 depois de ``BoundsCheck``; B3* pelo
    pipeline real."""

    def __init__(self, baseline: str):
        self.baseline = baseline
        self.stream = None
        self.bounds = BoundsCheck() if baseline in bl.VALIDATED else None
        self.n2_info = None
        self._previous_eevs = os.environ.get("RDL_EEVS_AGGREGATION")
        self._previous_kg = os.environ.get("RDL_KG_RECENT_THRESHOLD")
        self._previous_family_a = os.environ.get("CARDL_FAMILIA_A")
        family_a = FAMILY_A.get(baseline) or self._previous_family_a or "modelo"
        if baseline in FAMILY_A:
            os.environ["CARDL_FAMILIA_A"] = family_a
        if baseline in KG_ABLATION:            # lido pelo roteador da Fase 2 ao montar o raciocínio (abaixo)
            os.environ["RDL_KG_RECENT_THRESHOLD"] = str(KG_DISABLED_THRESHOLD)
        if baseline in EEVS:
            os.environ["RDL_EEVS_AGGREGATION"] = EEVS[baseline]
            factory = None
            if baseline in HIERARCHICAL:
                factory, self.n2_info = self.hierarchical_factory()
            self.stream = HrdlStream(reasoning_factory=factory,
                                         knowledge_ablation=KNOWLEDGE_ABLATION.get(baseline, ()))
            if self.n2_info is not None:
                reasoning = self.stream.app.reasoning
                self.n2_info["policy_loaded_sha256"] = getattr(reasoning, "policy_sha256", None)
                # políticas das famílias B, D, E e M da RDL-N2 (docs/07 §8 da Fase 2): seleção e sha256 carregados
                self.n2_info["families"] = getattr(reasoning, "families_info", None) or None
                # N12X: ε da exploração (0 nos demais braços); a probabilidade de cada ação vai no traço da resolução
                self.n2_info["explore_epsilon"] = float(getattr(reasoning, "explore_epsilon", 0.0) or 0.0)
                self.n2_info["family_a"] = getattr(reasoning, "family_a", "modelo")
                if self.n2_info["family_a"] != family_a:
                    self.close()
                    raise RuntimeError(f"{baseline}: família A pedida com {family_a!r}, mas o pacote da Fase 2 usa "
                                       f"{self.n2_info['family_a']!r}")
            # o braço fixa as correções, qualquer que seja o ambiente
            app = self.stream.app
            app.refinement.config["release_service_return"] = baseline in SERVICE_RETURN
            app.reasoning.slice_throughput = SliceThroughput() if baseline in MEASURED_THROUGHPUT else None
            app.reasoning.slice_service = SliceThroughput() if baseline in MEASURED_SERVICE else None
            if baseline in SLEW_RATE:
                self.stream.app.refinement.config["enforce_slew_rate"] = True

    def hierarchical_factory(self):
        """(fábrica do raciocínio N1 + N2, proveniência): cada ambiente sabe onde está o código da Fase 2."""
        raise RuntimeError(f"{self.baseline}: RDL-N2 indisponível neste processo")

    def observe_kpm(self, kpm: Dict[str, Any], offered: Dict[str, float] | None) -> None:
        """KPM da janela ao raciocínio que o aceita (RDL-N2: observação das políticas das famílias; docs/08 §10.23).
        Na RDL-N1, só os termos medidos (vazão em B3T e B3TR, SLA em B3F) o usam; o B3 o ignora."""
        reasoning = getattr(getattr(self.stream, "app", None), "reasoning", None) if self.stream is not None else None
        fn = getattr(reasoning, "observe_kpm", None)
        if callable(fn):
            fn(kpm, offered)

    def decide(self, group: List[Dict[str, Any]], t_close: float) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        if not group:
            return [], {"t_close": round(t_close, 6), "proposal_ids": [], "selected": [], "rule": "empty"}
        if self.stream is not None:
            ids, entry = self.stream.decide(group, t_close)
            by_id = {e["id"]: e for e in group}
            return [by_id[i] for i in ids if i in by_id], entry
        rule = bl.B0_AT_WINDOW_CLOSE if self.baseline == "B0" else bl.RULES[self.baseline]
        entry: Dict[str, Any] = {"t_close": round(t_close, 6), "proposal_ids": [e["id"] for e in group]}
        if self.bounds is not None:
            group, entry["rejections"] = self.bounds.split(group, t_close)
        winners = bl.select(group, bl.VALIDATED.get(self.baseline, self.baseline), _target, _arrival,
                            lambda e: e["priority"])
        if self.bounds is not None:                # todo pedido do B2V fica com destino registrado
            won = {_target(w): w["id"] for w in winners}
            entry["rejections"] += [{"action_id": e["id"], "reason": NOT_SELECTED, "detail": "prioridade menor no mesmo alvo",
                                     "winner": won[_target(e)]} for e in group if e["id"] != won[_target(e)]]
        return winners, {**entry, "selected": [w["id"] for w in winners], "rule": rule}

    def close(self) -> None:
        if self.stream is not None:
            self.stream.close()
        for name, previous in (("RDL_EEVS_AGGREGATION", self._previous_eevs),
                               ("RDL_KG_RECENT_THRESHOLD", self._previous_kg),
                               ("CARDL_FAMILIA_A", self._previous_family_a)):
            if previous is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = previous
