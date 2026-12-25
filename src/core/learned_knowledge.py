"""
Dependências parâmetro → KPI aprendidas dos registros (braço B3L).

A RDL-N1 detecta conflito indireto por uma tabela fixa (``Perception.kpi_dependency_graph``) e conflito entre
células por regras escritas à mão (``inter_cell.py``). Este módulo troca a tabela pelo que as execuções registradas
mostram: depois de um controle confirmado pela RAN, quais indicadores da própria célula (``local``) e das células
vizinhas (``vizinha``) mudaram além da variação normal. O arquivo vem de ``scripts/closed_loop/aprender_dependencias.py``.

Para não avaliar com dados de treino, o arquivo traz uma tabela por semente deixada de fora (``folds``): a execução
da semente S usa a tabela aprendida sem nenhuma execução da semente S. Parâmetro sem eventos suficientes no
treino fica com a linha da tabela fixa, e isso vai para o registro (``fixed_fallback``).
"""

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "simulations" / "nori" / "conhecimento" / "dependencias_aprendidas.json"


def seed_of_run(run_id: str) -> Optional[str]:
    m = re.search(r"_seed(\d+)", str(run_id))
    return m.group(1) if m else None


def load_fold(run_id: str, path: Optional[str] = None) -> Dict[str, Any]:
    """Tabela aprendida sem a semente da execução. Sem tabela para ela, erro: o braço não roda com dado vazado."""
    p = Path(path or os.environ.get("RDL_LEARNED_KNOWLEDGE_FILE") or DEFAULT_PATH)
    data = json.loads(p.read_text(encoding="utf-8"))
    seed = seed_of_run(run_id)
    folds = data.get("folds") or {}
    if seed is None or seed not in folds:
        raise ValueError(f"B3L: não há tabela aprendida sem a semente {seed!r} em {p}")
    fold = folds[seed]
    return {"seed_left_out": seed, "local": fold["local"], "vizinha": fold["vizinha"],
            "file_sha256": data.get("sha256_fontes"), "method": data.get("metodo"), "path": str(p)}


def apply_learned(app: Any, fold: Dict[str, Any]) -> Dict[str, Any]:
    """Põe as dependências aprendidas na Percepção e nas regras entre células desta instância."""
    fixed: Dict[str, List[str]] = dict(app.perception.kpi_dependency_graph)
    local = {p: list(k) for p, k in fold["local"].items()}
    fallback = sorted(p for p in fixed if p not in local)
    table = {**{p: fixed[p] for p in fallback}, **local}
    app.perception.kpi_dependency_graph = table
    app.inter_cell_rules.learned_effects = {"local": table, "vizinha": {p: list(k) for p, k in fold["vizinha"].items()}}
    return {"seed_left_out": fold["seed_left_out"], "learned": sorted(local), "fixed_fallback": fallback,
            "vizinha": sorted(p for p, k in fold["vizinha"].items() if k), "file_sha256": fold.get("file_sha256")}
