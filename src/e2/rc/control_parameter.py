"""
Mapeamento e Validação Normativa de Parâmetros de RAN Control (E2SM-RC v1.03 / v10.00)
Conforme O-RAN.WG3.E2SM-RC.
"""

from typing import Dict, Any, Tuple
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class RANParameterDefinition:
    param_id: int
    param_name: str
    param_type: str # "INTEGER", "ENUM", "OCTET_STRING"
    min_value: float
    max_value: float
    unit: str
    description: str

# Tabela Canônica de Parâmetros da RAN para RDL-N1
RAN_PARAMETERS: Dict[str, RANParameterDefinition] = {
    "PRB_QUOTA": RANParameterDefinition(
        param_id=1,
        param_name="PRB_QUOTA",
        param_type="INTEGER",
        min_value=0.0,
        max_value=100.0,
        unit="percent",
        description="Fração de PRBs físicos alocados para a fatia de rede"
    ),
    "SCHEDULER_WEIGHT": RANParameterDefinition(
        param_id=2,
        param_name="SCHEDULER_WEIGHT",
        param_type="INTEGER",
        min_value=1.0,
        max_value=100.0,
        unit="weight",
        description="Peso relativo do agendador MAC Proportional Fair / RR"
    ),
    "TX_POWER": RANParameterDefinition(
        param_id=3,
        param_name="TX_POWER",
        param_type="INTEGER",
        min_value=-10.0,
        max_value=43.0,
        unit="dBm",
        description="Potência máxima de transmissão do setor gNodeB (macro 20 W)"
    ),
    "HANDOVER": RANParameterDefinition(
        param_id=4,
        param_name="HANDOVER",
        param_type="INTEGER",
        min_value=0.0,
        max_value=65535.0,
        unit="cell_id",
        description="Identificador da célula alvo para migração de UE"
    ),
    # Economia de energia (GreenRAN, atividade A1.3). Sem Control Style padrão no E2SM-RC:
    # o caminho normativo provável é o E2SM-CCC. Não há capacidade padrão registrada, então
    # o despacho só ocorre depois que o nó anunciar o parâmetro (fail-closed).
    "CELL_STATE": RANParameterDefinition(
        param_id=5,
        param_name="CELL_STATE",
        param_type="INTEGER",
        min_value=0.0,
        max_value=1.0,
        unit="state",
        description="Estado da célula: 0 = desligada (sleep), 1 = ativa"
    ),
    # Robustez de mobilidade (MRO, docs/08 §10.17): margem do evento A3 da célula, em dB. Sem capacidade padrão
    # registrada (fail-closed num nó real, como o CELL_STATE); no ns-3, o RdlMroHandoverAlgorithm a aplica.
    "A3_OFFSET": RANParameterDefinition(
        param_id=6,
        param_name="A3_OFFSET",
        param_type="INTEGER",
        min_value=0.0,
        max_value=10.0,
        unit="dB",
        description="Margem do evento A3 da célula: o UE só muda se a vizinha superar a servidora por este valor"
    ),
    # Largura do feixe (Beamformer, docs/08 §4.4): colunas da antena da gNB que transmitem, com a potência total
    # mantida. Extensão do projeto, sem capacidade padrão registrada (fail-closed num nó real, como o A3_OFFSET).
    "BEAM_COLUMNS": RANParameterDefinition(
        param_id=7,
        param_name="BEAM_COLUMNS",
        param_type="INTEGER",
        min_value=1.0,
        max_value=32.0,
        unit="columns",
        description="Colunas ligadas da antena: dobrar estreita o feixe e dá 3 dB de ganho sem subir a potência"
    ),
    # Feixe da grade que atende um UE (Beamformer, docs/08 §4.4). Controle por UE, como o HANDOVER. Extensão do projeto,
    # sem capacidade padrão registrada. O limite real é o tamanho da grade do cenário, e a gNB recusa o que passa dele.
    "BEAM_INDEX": RANParameterDefinition(
        param_id=8,
        param_name="BEAM_INDEX",
        param_type="INTEGER",
        min_value=0.0,
        max_value=255.0,
        unit="beam",
        description="Feixe da grade fixa da gNB que atende o UE"
    )
}

# Alias para retrocompatibilidade
PARAM_PROFILES = RAN_PARAMETERS

def validate_ran_parameter(param_name: str, value: float) -> Tuple[bool, int, str]:

    """
    Valida se o parâmetro pertence ao modelo E2SM-RC e respeita os limites operacionais.
    """
    if not isinstance(param_name, str) or param_name not in RAN_PARAMETERS:
        return False, 99, f"Parâmetro desconhecido no modelo E2SM-RC: {param_name}"

    try:
        numeric_value = float(value)
    except (OverflowError, TypeError, ValueError):
        return False, 99, f"Valor inválido para o parâmetro E2SM-RC: {param_name}"
    if not math.isfinite(numeric_value):
        return False, 99, f"Valor não finito para o parâmetro E2SM-RC: {param_name}"

    defn = RAN_PARAMETERS[param_name]
    if param_name in ("PRB_QUOTA", "SCHEDULER_WEIGHT", "HANDOVER", "CELL_STATE", "BEAM_COLUMNS", "BEAM_INDEX") \
            and not numeric_value.is_integer():
        return False, defn.param_id, f"Valor {numeric_value} deve ser inteiro para {param_name}"
    if param_name in ("TX_POWER", "A3_OFFSET") and not (numeric_value * 10).is_integer():
        return False, defn.param_id, f"{param_name} aceita no máximo uma casa decimal"
    if numeric_value < defn.min_value or numeric_value > defn.max_value:
        return False, defn.param_id, f"Valor {numeric_value} fora dos limites [{defn.min_value}, {defn.max_value}] {defn.unit}"
        
    return True, defn.param_id, "OK"
