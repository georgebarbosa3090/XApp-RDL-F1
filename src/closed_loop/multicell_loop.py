"""
Decisão multicelular para a bancada NORI com um nó E2 por gNB (docs/01 §B.4).

Substitui o socket do orquestrador (``scripts/closed_loop/orchestrator.py``) no lado da decisão: as ações
vencedoras viram RIC Control pela E2 real, cada uma enviada ao nó E2 do gNB de destino, com o
``ricInstanceID`` da subscrição da própria xApp naquele nó (docs/01 §B.6).

Mapeamento NORI:

- Nó E2 -> célula: o NORI faz o E2 Setup com o gNB ID igual ao ID da célula
  (``E2TermHelper::InstallE2Term``), e o E2Mgr nomeia o nó ``gnb_<mcc>_<mnc>_<gNB ID em hex, 8 dígitos>``.
- Célula -> índice do gNB no catálogo: o 5G-LENA numera as células a partir de 1, na ordem de instalação
  dos gNBs (o cenário imprime ``[RDL-SCN] gNB <g>: célula <c>`` para conferência).
- UE: o KPM por UE do NORI reporta o IMSI como AMF-UE-NGAP-ID; o HANDOVER vai com esse ID.

Fontes da decisão:

- ``fixed_actions``: lista fixa de ações (validação da cadeia, ``decision_source=FIXED_PROBE``);
- ``decide_multicell``: propostas do catálogo arbitradas pelo RDL-N1 (``decision_source=H_RDL``), com todas
  as ações atuáveis na bancada multicelular.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Sequence

ACTUABLE = ("PRB_QUOTA", "HANDOVER", "TX_POWER", "CELL_STATE", "A3_OFFSET", "SCHEDULER_WEIGHT", "BEAM_COLUMNS", "BEAM_INDEX")


def cell_of_meid(meid: str) -> Optional[int]:
    """ID da célula (= gNB ID do E2 Setup) a partir do nome do nó no E2Mgr, ou None."""
    try:
        return int(str(meid).rsplit("_", 1)[-1], 16)
    except ValueError:
        return None


def gnb_index_of_cell(cell_id: int) -> int:
    return int(cell_id) - 1


def cell_of_gnb_index(gnb: int) -> int:
    return int(gnb) + 1


def nodes_by_gnb(meids: Sequence[str]) -> Dict[int, str]:
    """Índice do gNB no catálogo -> meid, para os nós conhecidos."""
    out: Dict[int, str] = {}
    for meid in meids:
        cell = cell_of_meid(meid)
        if cell is not None and cell >= 1:
            out[gnb_index_of_cell(cell)] = meid
    return out


def parse_fixed_actions(text: str) -> List[Dict[str, Any]]:
    """``[{"gnb": 0, "parameter": "HANDOVER", "value": 1, "ues": 2}, ...]`` (``ues``: quantos UEs, ou "all")."""
    actions = json.loads(text) if text else []
    for a in actions:
        if a.get("parameter") not in ACTUABLE:
            raise ValueError(f"parâmetro não atuável: {a.get('parameter')}")
        a.setdefault("xapp_id", "fixed")
        a.setdefault("action_id", f"fixed-g{int(a['gnb'])}-{a['parameter']}")
    return actions


def expand_actions(actions: Sequence[Dict[str, Any]], nodes: Dict[int, str],
                   last_kpm: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """Ações por gNB -> controles por nó E2. HANDOVER: um controle por UE (o E2SM-RC é por UE), com os UEs
    do último KPM por UE do nó de origem; BEAM_INDEX: só para o UE da proposta. Devolve ``controls`` e ``not_actuated`` (com o motivo)."""
    controls: List[Dict[str, Any]] = []
    not_actuated: List[Dict[str, Any]] = []
    for a in actions:
        gnb = int(a["gnb"])
        meid = nodes.get(gnb)
        base = {"action_id": a.get("action_id"), "xapp_id": a.get("xapp_id"), "gnb": gnb,
                "parameter": a["parameter"], "value": float(a["value"])}
        if meid is None:
            not_actuated.append({**base, "reason": f"gNB {gnb} sem nó E2 conectado"})
            continue
        base.update(meid=meid, cell_id=cell_of_gnb_index(gnb))
        if a["parameter"] == "BEAM_INDEX":
            if int(a.get("ue_id", -1)) < 0:
                not_actuated.append({**base, "reason": "BEAM_INDEX sem o UE"})
            else:
                controls.append({**base, "ue_id": int(a["ue_id"])})
            continue
        if a["parameter"] != "HANDOVER":
            controls.append(base)
            continue
        target = int(a["value"])
        if target not in nodes:
            not_actuated.append({**base, "reason": f"gNB de destino {target} sem nó E2 conectado"})
            continue
        ue_ids = [u.get("ue_id") for u in (last_kpm.get(meid) or {}).get("ues") or [] if u.get("ue_id") is not None]
        wanted = a.get("ues", "all")
        if int(a.get("ue_id", -1)) >= 0:           # proposta para um UE: só ele, pelo IMSI
            ue_ids = [int(a["ue_id"])]
        elif wanted != "all":
            ue_ids = ue_ids[:int(wanted)]
        if not ue_ids:
            not_actuated.append({**base, "reason": "nenhum UE no último KPM por UE do nó de origem"})
            continue
        for ue in ue_ids:
            controls.append({**base, "ue_id": int(ue), "target_gnb": target,
                             "target_cell_id": cell_of_gnb_index(target)})
    return {"controls": controls, "not_actuated": not_actuated}


def fixed_decision(actions: Sequence[Dict[str, Any]], nodes: Dict[int, str],
                   last_kpm: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    record: Dict[str, Any] = {"decision_source": "FIXED_PROBE", "mode": "multicell", "actions": list(actions)}
    record.update(expand_actions(actions, nodes, last_kpm))
    return record


def decide_multicell(scenario: str, nodes: Dict[int, str], last_kpm: Dict[str, Dict[str, Any]],
                     catalog: Dict[str, Any], decider: Any = None,
                     a1_policies: Optional[Dict[str, Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Propostas do cenário (primeira ocorrência por xApp/gNB/parâmetro) arbitradas pelo RDL-N1; as
    selecionadas viram controles por nó E2."""
    from src.closed_loop.catalog_loop import catalog_actions
    from src.closed_loop.hrdl_slice_loop import ENGINE, HrdlDecider

    proposals = catalog_actions(catalog, scenario, "nori")
    record: Dict[str, Any] = {
        "decision_source": "H_RDL", "engine": ENGINE, "mode": "multicell", "scenario": scenario,
        "scenario_summary": catalog["scenarios"][scenario].get("summary"),
        "nodes": {str(g): m for g, m in sorted(nodes.items())},
        "proposals": [{"action_id": a.action_id, "xapp_id": a.xapp_id, "target": a.node_id,
                       "parameter": a.parameter, "value": a.value, "priority": a.priority} for a in proposals],
    }
    own = decider is None
    decider = decider or HrdlDecider()
    try:
        if a1_policies:
            manager = decider.app.a1_policies
            for key, body in a1_policies.items():
                type_id, _, instance_id = key.partition(":")
                manager.put_policy(type_id, instance_id, body)
            record["a1_policy"] = manager.effective_policy()
        out = decider.decide(proposals)
    finally:
        if own:
            decider.close()
    selected = list(out["selected"])
    record["resolutions"] = out["resolutions"]
    record["decision_wall_ms"] = out["decision_wall_ms"]
    record["selected"] = [{"action_id": a.action_id, "xapp_id": a.xapp_id, "target": a.node_id,
                           "parameter": a.parameter, "value": a.value} for a in selected]
    record["not_selected"] = sorted({a.action_id for a in proposals} - {a.action_id for a in selected})
    actions = [{"gnb": int(str(a.node_id).rsplit("#g", 1)[-1]), "parameter": a.parameter, "value": a.value,
                "xapp_id": a.xapp_id, "action_id": a.action_id, "ues": "all"}
               for a in selected if a.parameter in ACTUABLE]
    record.update(expand_actions(actions, nodes, last_kpm))
    return record
