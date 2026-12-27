# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Pré-registro 26: plano de execução, vereditos e hipóteses."""

import subprocess
from collections import Counter
from pathlib import Path

import pytest

from scripts.closed_loop import comparar_pr26 as a

ROOT = Path(__file__).resolve().parents[2]


def listar(parte):
    r = subprocess.run(["bash", str(ROOT / "scripts/campanha_pr26.sh"), "listar", parte], capture_output=True, text=True, check=True)
    return [x.split() for x in r.stdout.splitlines()]


@pytest.mark.parametrize("parte,cenarios,total", [
    ("notebook", {**a.NOTEBOOK, **dict.fromkeys(a.CARGAS_NO_NOTEBOOK)}, 225),
    ("remoto", {**{c: 0 for c in a.CARGAS if c not in a.CARGAS_NO_NOTEBOOK}, **a.REMOTO}, 460)])
def test_o_plano_do_roteiro_e_o_da_analise(parte, cenarios, total):
    plano = listar(parte)
    assert len(plano) == len({tuple(x) for x in plano}) == total
    feito = {}
    for sc, braco, s in plano:
        m = a.NOME.search(f"pr26_{sc}_{braco}_seed{s}")
        feito.setdefault((m[1], m[2]), set()).add(int(m[3]))
    assert feito == {(c, b): set(a.novas(c)) for c in cenarios for b in (("B2", "B3", "B3F") if c in a.CARGAS else ("B2", "B3F"))}
    primeiros = Counter((sc, b) for i, (sc, b, s) in enumerate(plano) if i == 0 or plano[i - 1][2] != s)
    for c in {sc for sc, _, _ in plano}:                             # rodízio: nenhum braço abre mais que os outros
        n = [v for (sc, _), v in primeiros.items() if sc == c]
        assert max(n) - min(n) <= 1


@pytest.mark.parametrize("media,ic,esperado", [(0.05, [0.01, 0.09], "melhor"), (-0.05, [-0.09, -0.01], "pior"),
                                               (0.05, [-0.01, 0.11], "inconclusivo"), (0.0, [-0.01, 0.01], "igual"),
                                               (0.01, [0.005, 0.015], "igual")])
def test_veredito(media, ic, esperado):
    assert a.veredito(media, ic) == esperado


def test_emenda_1_nada_se_repete_nem_falta_e_o_s8_vem_primeiro_no_servidor():
    n, r = listar("notebook"), listar("remoto")
    assert not {tuple(x) for x in n} & {tuple(x) for x in r} and len(n) + len(r) == 685
    assert list(dict.fromkeys(x[0] for x in r)) == ["S8Dx04", "S8", "S8Bx04", "S8Cx04", "S2", "S5", "S4"]


def linha(c, b, s, sat, rev=0, ins=0):
    return {"execucao": f"pr26_{c}_{b}_seed{s}", "cenario": c, "braco": b, "semente": s, "valida": True, "satisfacao": sat, "reversoes": {"total": rev},
            "comandos_inseguros_na_captura": ins}


def campanha(ganho=0.1, contra_b2=0.0):
    out = []
    for c in a.PLANO:
        for s in a.novas(c):
            r = 0.001 * (s % 3)
            out += [linha(c, "B3F", s, 0.5 + r), linha(c, "B2", s, 0.5 - contra_b2)]
            if c in a.CARGAS:
                out.append(linha(c, "B3", s, 0.5 - ganho))
    return out


def refeitas(muda=()):
    return [{"cenario": c, "semente": s, "execucao": f"pr26_{c}_B3F_seed{s}", "repete_o_gravado": True,
             "janelas_com_proposta": 2, "janelas_com_outra_decisao": int((c, s) in muda)}
            for c in (*a.NOTEBOOK, *a.REMOTO) for s in a.novas(c)]


def hipoteses(linhas, ref):
    d = a.decide(linhas, ref)
    return [x["resultado"] if isinstance(x, dict) else x for k, x in d.items() if k.startswith("H26")]


def test_tudo_confirmado():
    assert hipoteses(campanha(), refeitas()) == ["confirmada"] * 5


def test_sem_ganho_refuta_a_primeira_e_perda_refuta_a_segunda():
    assert hipoteses(campanha(ganho=0.0), refeitas())[:2] == ["refutada", "confirmada"]
    assert hipoteses(campanha(ganho=-0.1), refeitas())[:2] == ["refutada", "refutada"]


def test_uma_decisao_diferente_refuta_so_a_parte_dela():
    assert hipoteses(campanha(), refeitas({("S6", 26003)}))[2:4] == ["refutada", "confirmada"]


def test_perder_da_prioridade_refuta_a_quarta():
    assert hipoteses(campanha(contra_b2=-0.1), refeitas())[4] == "refutada"


def test_comando_inseguro_refuta_e_execucao_faltando_deixa_sem_resposta():
    x = campanha()
    x[0]["comandos_inseguros_na_captura"] = 1
    assert hipoteses(x, refeitas())[1] == "refutada"
    falta = [r for r in campanha() if (r["cenario"], r["braco"], r["semente"]) != ("S8E", "B3F", 26001)]
    assert hipoteses(falta, refeitas()[:-1]) == ["sem resposta", "sem resposta", "confirmada", "sem resposta", "sem resposta"]


def test_ate_30_usa_as_antigas_so_na_conta_descritiva():
    antigas = [linha("S1", b, s, 0.4) for b in ("B2", "B3") for s in (*range(18301, 18306), *range(18401, 18411))]
    x = campanha() + antigas
    assert a.ate_30(x, "S1", "B2")["n"] == 30
    assert a.compara(x, "S1", "B2", "satisfacao")["n"] == 15
    assert a.ate_30(campanha(), "S4", "B2")["n"] == 30


def test_as_duas_maquinas_juntas_dao_o_mesmo_criterio():
    x = campanha()
    aqui = [r for r in x if r["cenario"] in (*a.NOTEBOOK, *a.CARGAS_NO_NOTEBOOK)]
    la = [r for r in x if r not in aqui]
    assert hipoteses(aqui, refeitas())[0] == "sem resposta"
    assert hipoteses(a.junta(aqui, la), refeitas()) == hipoteses(x, refeitas()) == ["confirmada"] * 5
    with pytest.raises(SystemExit):
        a.junta(aqui, [*la, aqui[0]])


def test_semente_de_validacao_fica_fora():
    assert not a.na_comparacao("pr26_S8Ex04_B3F_seed26000")
    assert not a.na_comparacao("pr26_S8Dx04_B3F_seed26000")
    assert a.na_comparacao("pr26_S8Ex04_B3F_seed26001") and a.na_comparacao("pr22_S8Ex04_B3F_seed18501")
