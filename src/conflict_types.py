from enum import Enum
from dataclasses import dataclass, field
from typing import List, Optional
import uuid
import time

class ConflictType(Enum):
    DIRECT = "DIRECT"
    INDIRECT = "INDIRECT"
    # Entre células: handover para célula desligada/reduzida, ping-pong, vizinhas dormindo
    INTER_CELL = "INTER_CELL"
    # Implícito: o KPM contradiz a ação confirmada (alguém agiu por fora da RDL)
    IMPLICIT = "IMPLICIT"

class ConflictSeverity(Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"

class ResolutionStrategy(Enum):
    PRIORITY_TABLE = "PRIORITY_TABLE"
    ROLLBACK = "ROLLBACK"
    TVS = "TVS"
    EEVS = "EEVS"
    MARL_AGENT = "MARL_AGENT"

@dataclass
class XAppAction:
    xapp_id: str
    node_id: str
    parameter: str
    value: float
    priority: int
    action_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: float = field(default_factory=time.time)
    t_arrival: float = 0.0
    t_selection: float = 0.0
    t_encode_start: float = 0.0
    t_dispatch_start: float = 0.0
    t_dispatch_end: float = 0.0
    t_ack: float = 0.0
    arrival_monotonic: float = 0.0
    context_features: Optional[dict] = None
    confidence_score: Optional[float] = None
    # Janela de decisão: classe de urgência atribuída na chegada e pedido de adiamento da xApp
    urgency: str = "NORMAL"
    defer_ok: bool = False
    ttl_ms: Optional[float] = None
    # Governança: prioridade pedida antes do teto do registro/A1 e origem interceptada (nível 2)
    requested_priority: Optional[int] = None
    intercepted: bool = False
    # UE do handover (docs/08 §10.9): handovers de UEs diferentes são alvos diferentes; None = sem UE
    ue_id: Optional[int] = None

    def __post_init__(self):
        if self.t_arrival == 0.0:
            now = time.perf_counter()
            self.t_arrival = now
            self.arrival_monotonic = now

    @property
    def queue_delay_ms(self) -> float:
        if self.t_selection > 0 and self.t_arrival > 0:
            return max(0.0, (self.t_selection - self.t_arrival) * 1000.0)
        return 0.0

    @property
    def processing_delay_ms(self) -> float:
        if self.t_dispatch_end > 0 and self.t_selection > 0:
            return max(0.0, (self.t_dispatch_end - self.t_selection) * 1000.0)
        return 0.0

    @property
    def rtt_ack_ms(self) -> Optional[float]:
        if self.t_ack > 0 and self.t_dispatch_start > 0:
            return max(0.0, (self.t_ack - self.t_dispatch_start) * 1000.0)
        return None


UE_TARGET_SEP = "#ue"
# Controles por UE: cada UE é um alvo, e o valor confirmado não é estado do nó
UE_PARAMETERS = ("HANDOVER", "BEAM_INDEX")


def target_parameter(action: "XAppAction") -> str:
    """Parâmetro do alvo (nó, parâmetro) da arbitragem. O handover de um UE identificado é um alvo próprio
    (``HANDOVER#ue<i>``): dois UEs da mesma célula não disputam o mesmo controle, como já tratam o B1 e o B2
    (docs/08 §10.9). O feixe da grade (``BEAM_INDEX``) segue a mesma regra. Sem UE (catálogo, ``ue_id`` None ou
    negativo), o alvo é o parâmetro, como antes."""
    ue = getattr(action, "ue_id", None)
    if action.parameter in UE_PARAMETERS and ue is not None and int(ue) >= 0:
        return f"{action.parameter}{UE_TARGET_SEP}{int(ue)}"
    return action.parameter


def base_parameter(key: str) -> str:
    """Parâmetro de RAN de uma chave de alvo (tira o UE)."""
    return key.split(UE_TARGET_SEP, 1)[0]


def other_ue(key_a: str, key_b: str) -> bool:
    """Os dois alvos são de UEs identificados e diferentes: um controle não alcança o UE do outro."""
    ue_a, ue_b = key_a.partition(UE_TARGET_SEP)[2], key_b.partition(UE_TARGET_SEP)[2]
    return bool(ue_a and ue_b) and ue_a != ue_b


@dataclass
class ConflictEvent:
    conflict_type: ConflictType
    severity: ConflictSeverity
    involved_xapps: List[XAppAction]
    affected_kpis: List[str] = field(default_factory=list)
    description: str = ""
    conflict_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    detected_at: float = field(default_factory=time.time)
    # Regra que formou um conflito entre células (src/core/inter_cell.py); None nos demais tipos
    rule: Optional[str] = None


@dataclass
class ConflictSet:
    conflict_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    conflicting_actions: List[XAppAction] = field(default_factory=list)
    affected_kpis: List[str] = field(default_factory=list)
    graph_embedding: Optional[dict] = None
    topology_state: Optional[dict] = None


@dataclass
class ResolutionAction:
    conflict_id: str
    strategy_used: ResolutionStrategy
    winning_actions: List[XAppAction]
    modified_value: Optional[float]
    confidence: float
    validation_level: int
    resolved_at: float = field(default_factory=time.time)

@dataclass
class KPMReport:
    node_id: str
    ue_id: str
    drb_thp_dl: Optional[float]
    drb_thp_ul: Optional[float]
    drb_delay_dl: Optional[float]
    prb_used_dl: Optional[int]
    timestamp: float = field(default_factory=time.time)

@dataclass
class RDLDecision:
    """
    Contrato formal de saída da Camada de Decisão (RDL-N1 / RDL-N2).
    Separa estritamente a inteligência por regras/analítica/MARL da camada de transporte E2.
    """
    decision_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    state: dict = field(default_factory=dict)
    proposals: List[XAppAction] = field(default_factory=list)
    conflicts: List[ConflictEvent] = field(default_factory=list)
    safety_result: dict = field(default_factory=dict)
    selected_actions: List[XAppAction] = field(default_factory=list)
    reason: str = "PASS_THROUGH_CLEAN"
    strategy_used: str = "RDL_N1"
    timestamp: float = field(default_factory=time.time)
    marl_agent_id: Optional[str] = None
    reward_estimate: Optional[float] = None
    affected_node: str = "gnb_01"
    affected_cell: str = "cell_01"
    previous_safe_value: Optional[float] = None
    conflict_id: Optional[str] = None
    conflict_ids: List[str] = field(default_factory=list)
