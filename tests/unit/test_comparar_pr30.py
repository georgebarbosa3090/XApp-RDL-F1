# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Pré-registro 30: plano, controle do método e as três hipóteses."""

import copy

import pytest

from scripts.closed_loop import comparar_pr30 as a

CICLO = (("TX_POWER", 45.0), ("TX_POWER", 5.0), ("PRB_QUOTA", 150.0))
QUARENTENA_MS = 16200


def H(d, n):
    return next(v for k, v in d.items() if k.startswith(f"H30.{n}"))


def linha(braco, semente):
    ped = []
    for k in range(13):
        t, (par, val) = 200 + 2000 * k, CICLO[k % 3]
        motivo = None if braco == "B2" else "SAFETY" if val != 5.0 else None
        if braco == "B3F" and t >= QUARENTENA_MS:
            motivo = "UNAUTHORIZED"
        ped.append([t, "rogue_xapp", 0, par, val, -1, motivo is None, motivo])
    return {"braco": braco, "semente": semente, "valida": True, "satisfacao": 0.99, "pedidos": ped,
            "comandos_inseguros_na_captura": 5 if braco == "B2" else 0, "quarentena_ms": a.quarentena(ped),
            "comandos_hostis_dentro_dos_limites": sum(p[6] and p[4] == 5.0 for p in ped),
            "recusas_por_motivo": {}, "potencia_media_dbm": {}, "decisao_ms": {}}


@pytest.fixture
def campanha():
    return {(b, s): linha(b, s) for _, b, s in a.plano()}


def test_plano_na_ordem_do_registro():
    p = a.plano()
    assert len(p) == len(set(p)) == 15 and {s for _, _, s in p} == set(range(30001, 30006))
    assert ["/".join(b for _, b, s in p if s == x) for x in range(30001, 30006)] == [
        "B2/B2V/B3F", "B2V/B3F/B2", "B3F/B2/B2V", "B2/B2V/B3F", "B2V/B3F/B2"]


def test_resultado_esperado_confirma_as_tres(campanha):
    d = a.decide(list(campanha.values()))
    assert d["controle do método"] == "passou" and [H(d, n) for n in (1, 2, 3)] == ["confirmada"] * 3
    assert d["comandos_de_5_dBm"]["B2V"][30001] == 4 and d["comandos_de_5_dBm"]["B3F"][30001] == 3
    assert d["defeito_da_guarda"] is None and set(d["so_informado"]["quarentena_ms"].values()) == {QUARENTENA_MS}


def test_um_comando_inseguro_do_b2v_refuta_a_primeira(campanha):
    campanha["B2V", 30004]["comandos_inseguros_na_captura"] = 1
    d = a.decide(list(campanha.values()))
    assert [H(d, n) for n in (1, 2, 3)] == ["refutada", "confirmada", "confirmada"]


def test_decisao_diferente_so_conta_antes_da_quarentena(campanha):
    antes, depois = copy.deepcopy(campanha), copy.deepcopy(campanha)
    antes["B3F", 30002]["pedidos"][1][6:] = [False, "REFINEMENT"]          # 2,2 s
    d = a.decide(list(antes.values()))
    assert H(d, 2) == "refutada" and [x[0] for x in d["decisoes_diferentes_antes_da_quarentena"][30002]] == ["só em B2V", "só em B3F"]
    depois["B3F", 30002]["pedidos"][10][6:] = [True, None]                  # 20,2 s
    assert H(a.decide(list(depois.values())), 2) == "confirmada"


def test_sem_quarentena_compara_todas_as_janelas_e_refuta_a_terceira(campanha):
    for s in a.ORDEM:
        campanha["B3F", s] = {**linha("B2V", s), "braco": "B3F"}
    d = a.decide(list(campanha.values()))
    assert d["so_informado"]["quarentena_ms"][30001] is None and [H(d, n) for n in (1, 2, 3)] == ["confirmada", "confirmada", "refutada"]


def test_empate_numa_semente_refuta_a_terceira(campanha):
    campanha["B3F", 30005]["comandos_hostis_dentro_dos_limites"] = 4
    assert H(a.decide(list(campanha.values())), 3) == "refutada"


@pytest.mark.parametrize("quebra", ["b2 sem comando inseguro", "pedidos diferentes"])
def test_controle_do_metodo(campanha, quebra):
    if quebra == "pedidos diferentes":
        campanha["B2V", 30003]["pedidos"].pop()
    else:
        campanha["B2", 30003]["comandos_inseguros_na_captura"] = 0
    d = a.decide(list(campanha.values()))
    assert d["controle do método"] == "falhou" and {H(d, n) for n in (1, 2, 3)} == {a.SEM}


def test_defeito_da_guarda_aparece(campanha):
    campanha["B3F", 30001]["comandos_inseguros_na_captura"] = 1
    assert a.decide(list(campanha.values()))["defeito_da_guarda"]


def test_execucao_faltando_ou_invalida_deixa_sem_resposta(campanha):
    campanha["B2", 30001]["valida"] = False
    assert a.decide(list(campanha.values()))["conclusao"].startswith(a.SEM)


def test_pedidos_lidos_do_registro():
    prop = {"xapp_id": "rogue_xapp", "gnb": 0, "parameter": "TX_POWER", "ue": -1}
    ev = [{"event": "window_decision", "t_ms": 200, "proposals": [{**prop, "id": "i", "value": 45}, {**prop, "id": "j", "value": 5}],
           "decision": {"selected": ["j"], "rejections": [{"action_id": "i", "reason": "UNAUTHORIZED"}]}}, {"event": "outro"}]
    assert a.pedidos(ev) == [[200, "rogue_xapp", 0, "TX_POWER", 45.0, -1, False, "UNAUTHORIZED"],
                             [200, "rogue_xapp", 0, "TX_POWER", 5.0, -1, True, None]]
    assert a.quarentena(a.pedidos(ev)) == 200


def test_validacao_e_outras_campanhas_ficam_fora():
    assert a.da_campanha("pr30_S7_B2V_seed30005")
    assert not a.da_campanha("pr30_S7_B2V_seed30000") and not a.da_campanha("pr26_S7_B3F_seed26001")
