# Autor: George Barbosa
"""Execuções que não estão no GitHub (docs/06, "Dados fora do repositório"): propostas do catálogo ou malha sem o RIC real.

O teste que depende delas roda onde houver a cópia, indicada em ``RDL_ARQUIVO_LOCAL``; sem ela, é pulado com o motivo.
"""
import os
from pathlib import Path

import pytest


def raiz() -> Path:
    base = os.environ.get("RDL_ARQUIVO_LOCAL")
    if not base:
        pytest.skip("usa execuções guardadas fora do repositório: defina RDL_ARQUIVO_LOCAL")
    pasta = Path(base)
    assert (pasta / "experiments/runs").is_dir(), f"RDL_ARQUIVO_LOCAL sem experiments/runs: {pasta}"
    return pasta
