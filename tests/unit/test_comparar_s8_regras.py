"""Critério do pré-registro 16 (scripts/closed_loop/comparar_s8_regras.py), conferido antes das execuções."""
import pytest

from scripts.closed_loop.comparar_s8_regras import ATUAL, CARGAS, FONTE, NOVA, SEMENTES, compara, decide

GANHO = (0.0, 0.14, 0.0, 0.18, 0.01)          # como se espera na S8D: ganho só nas sementes em que a regra em uso erra


def _linhas(dif, calada=None):
    """``dif``: carga -> diferença da regra com medidas, por semente (as demais cargas empatam)."""
    return [{"execucao": f"{c}_{b}_{s}", "carga": c, "braco": b, "semente": s, "valida": True,
             "satisfacao_ponderada": 0.5 + (dif.get(c, (0,) * 5)[i] if b == NOVA else 0.0),
             "disputas_por_fonte": {} if (c, b) == calada else {FONTE[b]: 1}}
            for c in CARGAS for b in (ATUAL, NOVA) for i, s in enumerate(SEMENTES)]


@pytest.mark.parametrize("dif,saida", [
    ({"S8D": GANHO}, "propor a regra com medidas"),
    ({"S8E": GANHO}, "propor a regra com medidas"),
    ({"S8D": GANHO, "S8C": (-0.03,) * 5}, "manter a regra em uso"),
    ({"S8D": GANHO, "S8E": (0.3, 0.3, 0.3, 0.3, -0.03)}, "manter a regra em uso"),
    ({"S8B": GANHO}, "manter a regra em uso: sem ganho nas cargas com feixes"),
    ({}, "manter a regra em uso: sem ganho nas cargas com feixes")])
def test_conclusion_follows_the_table_of_the_preregistration(dif, saida):
    assert decide(_linhas(dif))["conclusao"] == saida


@pytest.mark.parametrize("dif,veredito", [(GANHO, "melhor"), ((0.0, 0.0, 0.0, 0.0, 0.05), "igual"),
                                          ((0.1, 0.1, 0.1, 0.1, -0.01), "melhor"), ((0.1, 0.1, 0.1, 0.1, -0.03), "misto"),
                                          ((-0.1, 0.0, 0.0, -0.1, 0.01), "pior")])
def test_verdict_per_load(dif, veredito):
    assert compara(_linhas({"S8D": dif}), "S8D")["veredito"] == veredito


def test_no_answer_with_missing_runs_or_without_rdl_n2_decisions():
    linhas = _linhas({"S8D": GANHO})
    assert decide(linhas[:-1])["conclusao"].startswith("sem resposta")
    invalida = [{**r, "valida": r["execucao"] != linhas[0]["execucao"]} for r in linhas]
    assert decide(invalida)["conclusao"].startswith("sem resposta")
    out = decide(_linhas({"S8D": GANHO}, calada=("S8C", NOVA)))
    assert out["conclusao"].startswith("sem resposta") and len(out["execucoes_sem_decisao_da_n2"]) == 5
