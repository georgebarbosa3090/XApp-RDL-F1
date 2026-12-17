"""Critério do pré-registro 15 (scripts/closed_loop/comparar_s8_bracos.py), conferido antes das execuções."""
import pytest

from scripts.closed_loop.comparar_s8_bracos import CARGAS, FONTE_N2, decide


def _linhas(notas, muda=None):
    """``notas``: carga -> (B3, N12R, N12)."""
    return [{"execucao": f"{c}_{b}_{s}", "carga": c, "braco": b, "semente": s, "valida": True,
             "satisfacao_ponderada": v + 0.001 * s, "disputas_por_fonte": {} if (c, b) == muda else {FONTE_N2.get(b, "H_RDL"): 7}}
            for c in notas for b, v in zip(("B3", "N12R", "N12"), notas[c]) for s in range(5)]


@pytest.mark.parametrize("notas,saida", [
    ({"S8": (.34, .48, .48), "S8B": (.62, .78, .62), "S8C": (.99, .99, .99)}, "propor a regra fixa no lugar do modelo"),
    ({"S8": (.34, .48, .48), "S8B": (.62, .62, .78), "S8C": (.99, .99, .99)}, "propor o modelo"),
    ({"S8": (.34, .48, .48), "S8B": (.62, .78, .78), "S8C": (.99, .80, .99)}, "propor o modelo"),
    ({"S8": (.34, .48, .48), "S8B": (.62, .62, .62), "S8C": (.99, .80, .80)}, "manter o que está em uso"),
    ({"S8": (.34, .35, .35), "S8B": (.62, .62, .62), "S8C": (.99, .99, .99)}, "manter o que está em uso")])
def test_conclusion_follows_the_table_of_the_preregistration(notas, saida):
    assert decide(_linhas(notas))["conclusao"] == saida


def test_s8d_counts_when_it_has_run():
    notas = {"S8": (.34, .48, .48), "S8B": (.62, .78, .62), "S8C": (.99, .99, .99)}
    assert decide(_linhas(notas))["provisoria"] is True
    out = decide(_linhas({**notas, "S8D": (.79, .62, .62)}))            # a regra perde da RDL-N1 na S8D
    assert out["conclusao"] == "manter o que está em uso" and out["provisoria"] is False


def test_no_answer_with_missing_runs_or_without_rdl_n2_decisions():
    notas = {c: (.3, .5, .5) for c in CARGAS}
    assert decide(_linhas(notas)[:-1])["conclusao"].startswith("sem resposta")
    out = decide(_linhas(notas, muda=("S8C", "N12")))
    assert out["conclusao"].startswith("sem resposta") and len(out["execucoes_sem_decisao_da_n2"]) == 5


def test_seeds_with_opposite_signs_are_a_tie():
    linhas = _linhas({c: (.3, .5, .5) for c in CARGAS})
    for r in linhas:
        if r["carga"] == "S8" and r["braco"] == "N12R" and r["semente"] == 0:
            r["satisfacao_ponderada"] = .29
    assert decide(linhas)["comparacoes"]["S8"]["N12R contra B3"]["veredito"] == "igual"
