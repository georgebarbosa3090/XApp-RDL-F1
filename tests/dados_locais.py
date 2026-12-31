# Autor: George Barbosa
"""Dados brutos usados pelos testes, que ficam fora da main.

``RUNS`` e ``DISSECACAO``: ramo ``dados-brutos`` do repositório original; baixe com ``bash scripts/baixar_dados_brutos.sh --testes``.
Sem eles, o teste é pulado com o motivo; no CI, ``RDL_EXIGE_DADOS=1`` transforma a falta em erro.

``raiz()``: execuções que não estão no GitHub (docs/06, "Dados fora do repositório"): propostas do catálogo ou malha sem o RIC real.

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


class DadosBrutos:
    """Pasta de ``experiments/``: ``pasta / nome`` devolve o caminho, ou pula o teste se os dados não foram baixados."""

    def __init__(self, pasta: str):
        self.pasta = Path(__file__).resolve().parents[1] / "experiments" / pasta

    def __truediv__(self, nome: str) -> Path:
        caminho = self.pasta / nome
        if not caminho.exists():
            falta = f"sem {nome}: rode bash scripts/baixar_dados_brutos.sh --testes"
            if os.environ.get("RDL_EXIGE_DADOS") == "1":
                pytest.fail(falta)
            pytest.skip(falta)
        return caminho


RUNS = DadosBrutos("runs")
DISSECACAO = DadosBrutos("e2_dissection")
