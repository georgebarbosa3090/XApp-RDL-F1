"""
Regras de conflito entre células (RDL-N1).

A percepção original agrupa conflitos por gNB e não enxerga interações entre
células vizinhas (achado 11, cenários S4 e S5). Este módulo define as regras que a
percepção usa para detectar esses conflitos e que o raciocínio usa para recusar
subconjuntos fisicamente incompatíveis na arbitragem (EEVS):

- HANDOVER_INTO_REDUCED_CELL: uma xApp move UEs para uma célula enquanto outra
  desliga essa célula (``CELL_STATE = 0``) ou reduz sua potência abaixo de um limiar.
  Só redução conta (docs/07, achado 92): a proposta, em relação à potência atual da
  célula; a potência já confirmada, em relação à inicial. Sem esses valores, vale só o
  limiar.
  O handover é um evento, mas seu efeito (UEs servidos pela célula de destino) persiste:
  um handover confirmado continua valendo até ser substituído por outro do mesmo nó de
  origem, ou por ``handover_hold_s`` segundos quando configurado.
- HANDOVER_PING_PONG: handovers em sentidos opostos entre o mesmo par de células,
  vindos de xApps diferentes, dentro de uma janela de tempo. Quando os dois handovers
  identificam o UE (``ue_id`` >= 0), só formam ping-pong se o UE for o mesmo (docs/08
  §10.14); sem UE em algum dos lados (catálogo), vale o par de células.
- NEIGHBOR_SLEEP: duas células vizinhas desligadas por xApps diferentes na mesma
  decisão (risco de buraco de cobertura), quando a topologia é conhecida.

O valor de ``HANDOVER`` é o índice da célula de destino (como no catálogo de
cenários). O nó de destino é obtido trocando o índice final do ``node_id`` de origem
(``gnb_0`` -> ``gnb_1``; ``nori#g0`` -> ``nori#g1``), ou por um resolvedor injetado.
"""

import json
import math
import os
import re
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List, Optional, Set, Tuple

from src.conflict_types import XAppAction

HANDOVER_INTO_REDUCED_CELL = "HANDOVER_INTO_REDUCED_CELL"
HANDOVER_PING_PONG = "HANDOVER_PING_PONG"
NEIGHBOR_SLEEP = "NEIGHBOR_SLEEP"
# Braço B3L (src/core/learned_knowledge.py): o controle de uma célula muda, pela medição registrada, um indicador da
# vizinha que o parâmetro proposto nela também move. Só existe com efeitos aprendidos carregados.
LEARNED_NEIGHBOR_EFFECT = "LEARNED_NEIGHBOR_EFFECT"

_TRAILING_INDEX = re.compile(r"^(.*?)(\d+)$")


def _ue_of(action: XAppAction) -> Optional[int]:
    ue = getattr(action, "ue_id", None)
    return int(ue) if ue is not None and int(ue) >= 0 else None


def _same_ue_or_unknown(a: XAppAction, b: XAppAction) -> bool:
    """Dois handovers por UE só se desfazem se o UE for o mesmo: no S5 (docs/08 §10.14), o Load Balancer
    movendo os UEs 2 e 14 para a célula 2 não desfaz o TS ter movido os UEs 4 e 18 para a célula 1."""
    ua, ub = _ue_of(a), _ue_of(b)
    return ua is None or ub is None or ua == ub


def default_handover_target(action: XAppAction) -> Optional[str]:
    """Nó de destino de um HANDOVER: troca o índice final do nó de origem pelo valor."""
    try:
        value = float(action.value)
    except (TypeError, ValueError):
        return None
    if not value.is_integer() or value < 0:
        return None
    match = _TRAILING_INDEX.match(str(action.node_id))
    if not match:
        return None
    digits = match.group(2)
    # Mantém o preenchimento com zeros do nó de origem (gnb_01 com valor 2 -> gnb_02)
    width = len(digits) if digits.startswith("0") and len(digits) > 1 else 1
    return f"{match.group(1)}{int(value):0{width}d}"


def load_inter_cell_config(path: Optional[str] = None) -> dict:
    """Lê a topologia e os parâmetros das regras de um JSON (``RDL_TOPOLOGY_FILE``).

    Formato: ``{"neighbors": {"gnb_0": ["gnb_1"]}, "low_power_threshold_dbm": 10,
    "pingpong_window_s": 5, "allow_neighbor_sleep": false, "tx_power_limits_dbm": [57, 77]}``. Sem arquivo, as regras
    de handover continuam ativas e a de vizinhas dormindo fica inativa (sem topologia).
    """
    path = path or os.getenv("RDL_TOPOLOGY_FILE")
    if not path:
        return {}
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


@dataclass
class InterCellRules:
    """Parâmetros e topologia das regras entre células."""

    neighbors: Dict[str, Set[str]] = field(default_factory=dict)
    low_power_threshold_dbm: float = 10.0
    pingpong_window_s: float = 5.0
    # None: um handover confirmado protege a célula de destino até ser substituído
    handover_hold_s: Optional[float] = None
    allow_neighbor_sleep: bool = False
    # Ping-pong com um handover já confirmado: a volta só passa se a prioridade dela superar a do
    # confirmado em pelo menos esta margem (docs/08 §10.10); a ação confirmada não pode ser desfeita
    pingpong_override_margin: float = 20.0
    handover_target: Callable[[XAppAction], Optional[str]] = default_handover_target
    # Potência por célula: a inicial (informada por quem conhece a RAN) e a última ação confirmada (Perception)
    initial_power_dbm: Dict[str, float] = field(default_factory=dict)
    committed_power: Dict[str, XAppAction] = field(default_factory=dict)
    # Faixa de potência das células do cenário (mínimo, máximo), quando não é a da célula terrestre (−10 a 43 dBm):
    # no satélite, 5 dBm está dentro da faixa terrestre e derruba o feixe (docs/09, S15 no RIC em 2026-12-25)
    tx_power_limits_dbm: Optional[Tuple[float, float]] = None
    # Efeitos aprendidos dos registros (braço B3L): {"local": {parâmetro: [KPIs]}, "vizinha": {parâmetro: [KPIs]}}.
    # None (padrão): só as regras fixas acima.
    learned_effects: Optional[Dict[str, Dict[str, List[str]]]] = None

    @classmethod
    def from_config(cls, config: Optional[dict]) -> "InterCellRules":
        config = config or {}
        neighbors: Dict[str, Set[str]] = {}
        for node, adjacent in (config.get("neighbors") or {}).items():
            for other in adjacent:
                neighbors.setdefault(str(node), set()).add(str(other))
                neighbors.setdefault(str(other), set()).add(str(node))
        limits = config.get("tx_power_limits_dbm")
        if limits is not None:
            low, high = (float(v) for v in limits)
            if not (math.isfinite(low) and math.isfinite(high) and low < high):
                raise ValueError(f"tx_power_limits_dbm inválido: {limits} (use [mínimo, máximo], em dBm)")
            limits = (low, high)
        return cls(
            tx_power_limits_dbm=limits,
            neighbors=neighbors,
            low_power_threshold_dbm=float(config.get("low_power_threshold_dbm", 10.0)),
            pingpong_window_s=float(config.get("pingpong_window_s", 5.0)),
            handover_hold_s=(float(config["handover_hold_s"]) if config.get("handover_hold_s") is not None else None),
            allow_neighbor_sleep=bool(config.get("allow_neighbor_sleep", False)),
            pingpong_override_margin=float(config.get("pingpong_override_margin", 20.0)),
        )

    def are_neighbors(self, node_a: str, node_b: str) -> bool:
        return node_b in self.neighbors.get(node_a, set())

    def reduces_cell(self, action: XAppAction) -> bool:
        """A ação desliga a célula ou reduz sua potência abaixo do limiar."""
        try:
            value = float(action.value)
        except (TypeError, ValueError):
            return False
        if action.parameter == "CELL_STATE":
            return value == 0.0
        if action.parameter == "TX_POWER":
            return value <= self.low_power_threshold_dbm and self._lowers_power(action, value)
        return False

    def _lowers_power(self, action: XAppAction, value: float) -> bool:
        committed = self.committed_power.get(action.node_id)
        initial = self.initial_power_dbm.get(action.node_id)
        below_initial = initial is None or value < initial
        if committed is None:
            return below_initial
        if committed is action:
            return below_initial
        current = float(committed.value)
        return value < current or (value == current and below_initial)

    def is_sleep(self, action: XAppAction) -> bool:
        return action.parameter == "CELL_STATE" and self.reduces_cell(action)

    def pair_conflict(self, a: XAppAction, b: XAppAction, check_time: bool = False) -> Optional[str]:
        """Motivo do conflito entre duas ações de nós diferentes e xApps diferentes, ou None."""
        if a.node_id == b.node_id or a.xapp_id == b.xapp_id:
            return None
        for first, second in ((a, b), (b, a)):
            if first.parameter == "HANDOVER" and self.reduces_cell(second):
                if self.handover_target(first) == second.node_id:
                    return HANDOVER_INTO_REDUCED_CELL
        if a.parameter == "HANDOVER" and b.parameter == "HANDOVER":
            if (self.handover_target(a) == b.node_id and self.handover_target(b) == a.node_id
                    and _same_ue_or_unknown(a, b)):
                if not check_time or abs(float(a.timestamp) - float(b.timestamp)) <= self.pingpong_window_s:
                    return HANDOVER_PING_PONG
        if (
            not self.allow_neighbor_sleep
            and self.is_sleep(a)
            and self.is_sleep(b)
            and self.are_neighbors(a.node_id, b.node_id)
        ):
            return NEIGHBOR_SLEEP
        learned = self.learned_effects
        if learned and self.are_neighbors(a.node_id, b.node_id):
            for first, second in ((a, b), (b, a)):
                if set(learned.get("vizinha", {}).get(first.parameter, ())) & set(learned.get("local", {}).get(second.parameter, ())):
                    return LEARNED_NEIGHBOR_EFFECT
        return None

    def subset_is_compatible(self, subset: Iterable[XAppAction]) -> bool:
        """Nenhum par do subconjunto viola uma regra entre células."""
        items: List[XAppAction] = list(subset)
        for i, a in enumerate(items):
            for b in items[i + 1:]:
                if self.pair_conflict(a, b) is not None:
                    return False
        return True
