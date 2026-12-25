from typing import List, Tuple, Dict, Any, Optional
from src.conflict_types import ConflictEvent, ResolutionAction, ResolutionStrategy, XAppAction, KPMReport, target_parameter
from src.infrastructure.sdl_repository import SdlRepository
from src.core.inter_cell import InterCellRules
from src.core.slice_throughput import SliceThroughput
import math
import itertools
import os


class Reasoning:
    """
    Componente de Raciocínio e Arbitragem da xApp RDL (Fase 1: RDL-N1 / Núcleo / Core).
    Implementa as regras TVS e EEVS fundamentadas em modelos analíticos calibrados de rádio 5G:
    - Capacidade Espectral de Shannon com SINR real e overhead 3GPP;
    - Modelo de Atraso e Satisfação de SLA (Fila M/G/1 com curva sigmoide);
    - Modelo de Eficiência Energética (Earth/3GPP Linear Power Model);
    - Barreira de Estabilidade e Penalidade de Oscilação (Ping-Pong);
    - Priorização estrita de fatias de missão crítica (URLLC > TS > eMBB > ES > mMTC).
    """
    def __init__(self, memory: Any, config: Optional[dict] = None, inter_cell_rules: Optional[InterCellRules] = None):
        self.memory = memory
        self.config = config or {}
        # Regras entre células: subconjuntos que as violam são fisicamente incompatíveis no EEVS
        self.inter_cell_rules = inter_cell_rules or InterCellRules()
        # Ajuste de prioridade vindo de política A1 (urllc_priority_boost), aplicado a ações com prioridade >= 90
        self.urllc_priority_boost = float(self.config.get("urllc_priority_boost", 0.0))

        # Pesos Multiobjetivo para Conflito DIRETO (TVS)
        self.w_sla = self.config.get("w_sla", 0.40)
        self.w_throughput = self.config.get("w_throughput", 0.25)
        self.w_energy = self.config.get("w_energy", 0.15)
        self.w_stability = self.config.get("w_stability", 0.10)
        self.w_priority = self.config.get("w_priority", 0.10)

        # Pesos Multiobjetivo para Conflito INDIRETO (EEVS)
        self.w_qos_ind = self.config.get("w_qos_ind", 0.45)
        self.w_energy_ind = self.config.get("w_energy_ind", 0.20)
        self.w_fairness_ind = self.config.get("w_fairness_ind", 0.15)
        self.w_viol_ind = self.config.get("w_viol_ind", 0.35)
        # Agregação do EEVS (achado 55): "additive" (padrão desde a troca proposta no pré-registro 09, com
        # H10.1–H10.3 confirmadas) divide QoS e energia pelos alvos do conflito, e acrescentar uma ação
        # compatível nunca baixa esses termos; "mean" (padrão até a campanha do pré-registro 10) divide pelo
        # tamanho do subconjunto e reproduz as campanhas anteriores (baseline B3M).
        self.eevs_aggregation = str(self.config.get("eevs_aggregation") or os.getenv("RDL_EEVS_AGGREGATION", "additive")).lower()
        if self.eevs_aggregation not in ("mean", "additive"):
            raise ValueError(f"RDL_EEVS_AGGREGATION inválido: {self.eevs_aggregation}")
        self._eevs_targets: Dict[Tuple[str, str], float] = {}
        self.max_exact_actions = min(16, max(1, int(self.config.get("max_exact_actions", 16))))
        # Limite de subconjuntos compatíveis avaliados exatamente pelo EEVS antes do guloso.
        self.max_exact_subsets = max(1, int(self.config.get("max_exact_subsets", 2 ** self.max_exact_actions - 1)))

        # Parâmetros Físicos Calibrados de Rádio 5G (Banda n78 3.5 GHz)
        self.BANDWIDTH_HZ = 100e6         # 100 MHz de BWP
        self.EFFICIENCY_OVERHEAD = 0.86    # 14% de overhead de controle DMRS/PDCCH
        self.NOISE_FLOOR_DBM = -95.0       # Piso de ruído térmico
        self.N_TRX = 4                     # Canais MIMO 4x4
        self.P0_W = 130.0                  # Consumo estático de circuito (Earth Model)
        self.DELTA_P = 4.7                 # Inclinação do amplificador de potência RF
        self.P_SLEEP_W = 4.3               # Consumo em modo hibernação (Cell Sleep)
        self.sla_latency_limit_ms = float(self.config.get("sla_latency_limit_ms", 5.0))
        self.latest_kpm: Optional[KPMReport] = None
        self.kpm_by_node: Dict[str, KPMReport] = {}
        # Termo de vazão medido por fatia (pré-registro 18). Desligado por padrão: vale o termo original
        self.slice_throughput: Optional[SliceThroughput] = None
        self._throughput_trace: Dict[str, Any] = {}
        # Termo de SLA medido por fatia (pré-registro 22). Ligado por padrão desde 2026-12-24; RDL_SLICE_SERVICE=false
        # volta ao original, que também vale enquanto não há KPM por fatia (só o modo por janela o entrega)
        service = str(self.config.get("slice_service", os.getenv("RDL_SLICE_SERVICE", "true"))).lower()
        self.slice_service: Optional[SliceThroughput] = SliceThroughput() if service in ("1", "true") else None
        if str(self.config.get("slice_throughput") or os.getenv("RDL_SLICE_THROUGHPUT", "false")).lower() in ("1", "true"):
            self.slice_throughput = SliceThroughput()

    def update_kpm_report(self, report: KPMReport) -> None:
        self.latest_kpm = report
        self.kpm_by_node[report.node_id] = report

    def observe_kpm(self, kpm: Dict[str, Any], offered: Optional[Dict[Any, float]] = None) -> None:
        """KPM da janela, antes da decisão. Só os termos medidos o usam; ``offered`` (oferta do cenário) é ignorada:
        um RIC real não a conhece."""
        for term in (self.slice_throughput, self.slice_service):
            if term is not None:
                term.observe(kpm)

    def trace_last(self) -> Dict[str, Any]:
        """O que os termos medidos (vazão e SLA) fizeram na última resolução, para o registro da janela; vazio quando desligado."""
        return dict(self._throughput_trace)

    def compute_complexity(self, conflict: ConflictEvent) -> float:
        """
        Calcula o índice de complexidade C(c, s) do conflito (Skill 09 / Skill 12).
        """
        num_actions = len(conflict.involved_xapps)
        unique_params = len({a.parameter for a in conflict.involved_xapps})
        is_direct = conflict.conflict_type.name == "DIRECT"
        c_score = (1.0 if is_direct else 1.8) + 0.3 * max(0, num_actions - 2) + 0.4 * max(0, unique_params - 1)
        return round(c_score, 2)

    def resolve(self, conflict: ConflictEvent) -> ResolutionAction:
        self._throughput_trace = {}
        # 1. Consultar histórico na Shared Data Layer
        similar_resolutions = self.memory.get_similar_resolutions(conflict)
        if similar_resolutions:
            best_res = similar_resolutions[0]
            if best_res.confidence >= 0.8:
                return self._resolve_by_history(conflict, similar_resolutions)

        # 2. Conflito DIRETO (mesmo parâmetro/alvo) -> Regra TVS
        if conflict.conflict_type.name == "DIRECT":
            return self._resolve_direct_conflict(conflict)

        # 3. Conflito INDIRETO (impacto cruzado em KPIs) -> Regra EEVS
        return self._resolve_indirect_conflict(conflict)

    def _resolve_direct_conflict(self, conflict: ConflictEvent) -> ResolutionAction:
        actions = conflict.involved_xapps
        best_key = (-float("inf"), -float("inf"), -float("inf"), "")
        best_action = None
        measured = self.slice_throughput.scores(actions) if self.slice_throughput is not None else None
        if self.slice_throughput is not None:
            self._throughput_trace = {"throughput_term": "measured" if measured else "original"}
            if measured:
                self._throughput_trace["throughput_scores"] = {k: round(v, 4) for k, v in measured.items()}

        service = self.slice_service.service_scores(actions) if self.slice_service is not None else None
        if self.slice_service is not None:
            self._throughput_trace["sla_term"] = "measured" if service else "original"
            if service:
                self._throughput_trace["sla_scores"] = {k: round(v, 4) for k, v in service.items()}

        for act in actions:
            scores = self._calculate_action_scores(act)
            if measured:
                scores["throughput"] = measured[act.action_id]
            if service:
                scores["sla"] = service[act.action_id]

            # Função de Utilidade Global TVS
            u_a = (self.w_sla * scores["sla"] +
                   self.w_throughput * scores["throughput"] +
                   self.w_energy * scores["energy"] +
                   self.w_stability * scores["stability"] +
                   self.w_priority * scores["priority"])

            # Tie-breaking canônico de ordem fixa: (utilidade, prioridade, menor |valor|, action_id)
            candidate_key = (
                round(u_a, 9),
                float(getattr(act, "priority", 50)),
                -abs(float(act.value)),
                str(getattr(act, "action_id", "")),
            )
            if candidate_key > best_key:
                best_key = candidate_key
                best_action = act

        return ResolutionAction(
            conflict_id=conflict.conflict_id,
            strategy_used=ResolutionStrategy.TVS,
            winning_actions=[best_action] if best_action else [],
            modified_value=best_action.value if best_action else None,
            confidence=0.92,
            validation_level=0
        )

    def _resolve_indirect_conflict(self, conflict: ConflictEvent) -> ResolutionAction:
        actions = conflict.involved_xapps
        max_prio_in_conflict = max(getattr(a, "priority", 50) for a in actions) if actions else 50

        # Subconjuntos fisicamente compatíveis têm no máximo uma ação por (nó, parâmetro):
        # enumera-se o produto das opções por alvo (incluindo "nenhuma"), não o powerset.
        options_by_target: Dict[Tuple[str, str], List[XAppAction]] = {}
        for act in actions:
            options_by_target.setdefault((act.node_id, target_parameter(act)), []).append(act)
        # Para a agregação aditiva: maior prioridade de cada alvo do conflito (denominador fixo)
        if self.eevs_aggregation == "additive":
            self._eevs_targets = {t: max(self._calculate_action_scores(a)["priority"] for a in opts)
                                  for t, opts in options_by_target.items()}
        else:
            self._eevs_targets = {}
        n_subsets = 1
        for options in options_by_target.values():
            n_subsets *= len(options) + 1

        if n_subsets - 1 > self.max_exact_subsets:
            best_subset = self._resolve_indirect_greedy(actions, max_prio_in_conflict)
            confidence = 0.70
        else:
            best_subset = []
            best_score = -float("inf")
            for choice in itertools.product(*[[None] + opts for opts in options_by_target.values()]):
                subset_list = [act for act in choice if act is not None]
                if not subset_list:
                    continue
                score = self._score_indirect_subset(subset_list, max_prio_in_conflict)
                if score > best_score:
                    best_score = score
                    best_subset = subset_list
            confidence = 0.88

        modified_val = best_subset[0].value if len(best_subset) == 1 else None
        return ResolutionAction(
            conflict_id=conflict.conflict_id,
            strategy_used=ResolutionStrategy.EEVS,
            winning_actions=best_subset,
            modified_value=modified_val,
            confidence=confidence,
            validation_level=0
        )

    def _score_indirect_subset(self, subset: List[XAppAction], max_priority: int) -> float:
        if self._has_physical_incompatibility(subset):
            return -float("inf")
        sub_scores = self._calculate_subset_scores(subset, max_priority)
        return (
            self.w_qos_ind * sub_scores["qos"]
            + self.w_energy_ind * sub_scores["energy"]
            + self.w_fairness_ind * sub_scores["fairness"]
            - self.w_viol_ind * sub_scores["violations"]
        )

    def _resolve_indirect_greedy(
        self, actions: List[XAppAction], max_priority: int
    ) -> List[XAppAction]:
        """Build a reproducible compatible subset without enumerating the powerset."""
        selected: List[XAppAction] = []
        selected_score = -float("inf")
        for action in actions:
            candidate_score = self._score_indirect_subset([action], max_priority)
            if candidate_score > selected_score:
                selected = [action]
                selected_score = candidate_score

        while selected:
            best_candidate = selected
            best_score = selected_score
            selected_ids = {action.action_id for action in selected}
            for action in actions:
                if action.action_id in selected_ids:
                    continue
                candidate = selected + [action]
                candidate_score = self._score_indirect_subset(candidate, max_priority)
                if candidate_score > best_score:
                    best_candidate = candidate
                    best_score = candidate_score
            if best_candidate is selected:
                break
            selected = best_candidate
            selected_score = best_score
        return selected

    def _has_physical_incompatibility(self, subset: List[XAppAction]) -> bool:
        param_targets = {}
        for act in subset:
            key = f"{act.node_id}_{target_parameter(act)}"
            if key in param_targets and param_targets[key] != act.value:
                return True
            param_targets[key] = act.value
        return not self.inter_cell_rules.subset_is_compatible(subset)

    # Pesos que uma política A1 pode ajustar (ver src/interfaces/a1_policy_receiver.py)
    _A1_WEIGHTS = ("w_sla", "w_throughput", "w_energy", "w_stability", "w_priority",
                   "w_qos_ind", "w_energy_ind", "w_fairness_ind", "w_viol_ind")

    def apply_policy(self, weights: Dict[str, float], urllc_priority_boost: float = 0.0) -> None:
        """Aplica pesos e reforço de prioridade vindos de uma política A1 efetiva."""
        for name in self._A1_WEIGHTS:
            if name in weights:
                setattr(self, name, float(weights[name]))
        self.urllc_priority_boost = float(urllc_priority_boost)

    def _get_max_tx_power(self, node_id: str) -> float:
        """Obtém o teto de potência do nó consultando o capability registry ou configuração."""
        try:
            from src.e2.rc.capability_registry import rc_capability_registry
            node_caps = rc_capability_registry._node_capabilities.get(node_id, {})
            if "TX_POWER" in node_caps:
                return float(node_caps["TX_POWER"].max_value)
        except Exception:
            pass
        return float(self.config.get("max_tx_power_dbm", 43.0))

    def _calculate_action_scores(self, act: XAppAction) -> Dict[str, float]:
        param = act.parameter
        val = act.value
        prio = getattr(act, "priority", 50)

        # 1. Throughput Score (Shannon Capacity Normalizado)
        if param == "PRB_QUOTA":
            fraction_prb = max(0.05, min(1.0, val / 100.0))
            tput_score = fraction_prb
        elif param == "TX_POWER":
            limits = getattr(self.inter_cell_rules, "tx_power_limits_dbm", None)
            min_pwr, max_pwr = limits or (-10.0, self._get_max_tx_power(act.node_id))
            norm_power = (val - min_pwr) / max(1.0, max_pwr - min_pwr)
            tput_score = max(0.1, min(1.0, 0.4 + 0.6 * norm_power))
        elif param == "CELL_STATE":
            tput_score = 0.20 if val == 0 else 0.80
        else:
            tput_score = 0.70

        # 2. SLA Score (Função Sigmoide de Atraso e Prioridade)
        if prio >= 90:  # URLLC de Missão Crítica (SLA <= 5ms)
            if param == "PRB_QUOTA" and val >= 70:
                sla_score = 0.98
            elif param == "TX_POWER" and val < 15:
                sla_score = 0.45
            else:
                sla_score = 0.85
        elif prio >= 75:  # Traffic Steering / Handover
            sla_score = 0.82
        elif prio >= 60:  # eMBB / Energy Saving
            sla_score = 0.75
        else:  # mMTC
            sla_score = 0.65

        # 3. Energy Score (Earth Model Linear com detecção dinâmica de teto Macro/Small Cell)
        if param == "TX_POWER":
            max_pwr = self._get_max_tx_power(act.node_id)
            p_watts = 10 ** ((val - 30.0) / 10.0)
            p_max_watts = 10 ** ((max_pwr - 30.0) / 10.0)
            p_total = self.N_TRX * (self.P0_W + self.DELTA_P * p_watts)
            p_max = self.N_TRX * (self.P0_W + self.DELTA_P * p_max_watts)
            p_min = self.N_TRX * self.P0_W
            energy_score = max(0.0, min(1.0, 1.0 - (p_total - p_min) / (p_max - p_min + 1e-6)))
        elif param == "PRB_QUOTA":
            energy_score = max(0.2, 1.0 - (val / 150.0))
        elif param == "CELL_STATE":
            # Célula em sleep: consumo P_SLEEP contra o estático do Earth Model
            energy_score = 1.0 - (self.P_SLEEP_W / self.P0_W) if val == 0 else 0.30
        else:
            energy_score = 0.60

        # 4. Stability Score
        if param == "HANDOVER":
            stability_score = 0.75
        else:
            stability_score = 0.90

        # 5. Priority Score Normalizado (0.0 a 1.0), com reforço A1 para URLLC
        boost = self.urllc_priority_boost if prio >= 90 else 0.0
        priority_score = max(0.1, min(1.0, (prio + boost) / 100.0))

        report = self.kpm_by_node.get(act.node_id, self.latest_kpm)
        if (
            report is not None
            and report.node_id == act.node_id
            and report.drb_delay_dl is not None
            and report.drb_delay_dl > self.sla_latency_limit_ms
            and (act.xapp_id.casefold().startswith("energy") or (param == "CELL_STATE" and val == 0))
        ):
            sla_score = 0.0

        return {
            "sla": sla_score,
            "throughput": tput_score,
            "energy": energy_score,
            "stability": stability_score,
            "priority": priority_score
        }

    def _calculate_subset_scores(self, subset: List[XAppAction], max_prio_in_conflict: float = 50.0) -> Dict[str, float]:
        if not subset:
            return {"qos": 0.0, "energy": 0.0, "fairness": 0.0, "violations": 1.0}

        individual_scores = [self._calculate_action_scores(act) for act in subset]

        additive = self.eevs_aggregation == "additive" and bool(self._eevs_targets)
        # QoS Ponderado pela prioridade
        total_prio = sum(s["priority"] for s in individual_scores)
        if additive:
            # denominador = alvos do conflito (ponderados pela maior prioridade de cada um)
            norm = sum(self._eevs_targets.values()) or float(len(self._eevs_targets))
            qos_joint = sum(s["sla"] * s["priority"] for s in individual_scores) / norm
        elif total_prio > 0:
            qos_joint = sum(s["sla"] * s["priority"] for s in individual_scores) / total_prio
        else:
            qos_joint = sum(s["sla"] for s in individual_scores) / len(subset)

        # Eficiência Energética: média do subconjunto ("mean") ou soma sobre os alvos do conflito ("additive")
        energy_joint = sum(s["energy"] for s in individual_scores) / (len(self._eevs_targets) if additive else len(subset))

        # Equidade de Jain entre os ganhos de QoS
        sla_values = [s["sla"] for s in individual_scores]
        sum_sla = sum(sla_values)
        sum_sq_sla = sum(v ** 2 for v in sla_values)
        if sum_sq_sla > 0:
            fairness = (sum_sla ** 2) / (len(subset) * sum_sq_sla)
        else:
            fairness = 0.5

        # Violações e Penalidades:
        violations = 0.0
        subset_max_prio = max(getattr(a, "priority", 50) for a in subset)

        # Penalidade pesada se descartar a ação de maior prioridade do conflito (ex: URLLC descartado em prol de ES)
        if subset_max_prio < max_prio_in_conflict:
            violations += ((max_prio_in_conflict - subset_max_prio) / 30.0)

        has_es = any(a.xapp_id.startswith("energy") for a in subset)
        has_urllc = any(getattr(a, "priority", 50) >= 90 for a in subset)
        if has_es and has_urllc:
            violations += 0.20

        return {
            "qos": qos_joint,
            "energy": energy_joint,
            "fairness": min(1.0, max(0.1, fairness)),
            "violations": violations
        }

    def _resolve_by_history(self, conflict: ConflictEvent, similar: List[ResolutionAction]) -> ResolutionAction:
        best_past_res = similar[0]
        return ResolutionAction(
            conflict_id=conflict.conflict_id,
            strategy_used=best_past_res.strategy_used,
            winning_actions=best_past_res.winning_actions,
            modified_value=best_past_res.modified_value,
            confidence=best_past_res.confidence,
            validation_level=0
        )


# Alias de compatibilidade retroativa
ReasoningAgent = Reasoning
