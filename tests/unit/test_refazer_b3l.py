# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Pré-registro 21: decisões gravadas refeitas com a tabela fixa e com a medida, só com execuções reais."""
import json
from pathlib import Path

import pytest

from scripts.closed_loop import refazer_b3l as rb
from tests.dados_locais import RUNS

ROOT = Path(__file__).resolve().parents[2]
MEDIDAS = ROOT / "reports/avaliacao/rdl_n1_pr21_dependencias_20261224.json"


@pytest.fixture(scope="module")
def dep():
    return json.loads(MEDIDAS.read_text(encoding="utf-8"))["dependencias"]


def test_a_tabela_de_uma_execucao_nao_usa_a_semente_dela(dep):
    fora = "18001"
    sem = {n: {**d, "por_cenario_e_semente": {k: v for k, v in d["por_cenario_e_semente"].items() if not k.endswith(fora)}}
           for n, d in dep.items()}
    com_minimo_menor = rb.tabela_sem(fora, dep)
    assert com_minimo_menor["local"]["TX_POWER"] == ["L1M.DL-sinr"]
    for escopo, tabela in rb.tabela_sem("sem-semente", sem).items():       # apagar os dados dela não acrescenta nada
        assert all(set(k) <= set(com_minimo_menor[escopo].get(p, [])) for p, k in tabela.items())


@pytest.mark.parametrize("nome", ["pr18_S7_B3_seed18401", "pr13b_S13_B3_seed18001", "pr18_S1_B3_seed18403"])
def test_o_b3_refeito_repete_o_gravado(dep, nome):
    r = rb.compara(RUNS / nome, dep)
    assert r["b3_repete_o_gravado"] and r["janelas_com_proposta"] > 0


def test_execucao_que_nao_repete_nao_conta():
    linhas = json.loads((ROOT / "reports/avaliacao/rdl_n1_pr21_decisoes_20261224.json").read_text(encoding="utf-8"))["execucoes"]
    assert len(linhas) == 70 and rb.resume(linhas)["nao_repetem"] == []
    marcada = [{**r, "b3_repete_o_gravado": r["cenario"] != "S7"} for r in linhas]
    assert "S7" in rb.resume(linhas)["cenarios"] and "S7" not in rb.resume(marcada)["cenarios"]
