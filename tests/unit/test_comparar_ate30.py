# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Pré-registro 32: plano até 30 sementes, origem de cada execução, vereditos e hipóteses."""

from collections import Counter

import pytest

from scripts.closed_loop import comparar_ate30 as a


def test_plano_tem_550_execucoes_sem_repeticao():
    p = {b: a.plano(b) for b in a.BLOCOS}
    assert {b: len(x) for b, x in p.items()} == {"30": 75, "28": 25, "31": 25, "17": 425}
    todas = [x for v in p.values() for x in v]
    assert len(todas) == len(set(todas)) == 550
    assert Counter(c for c, _, _ in p["17"]) == {"S0": 100, "S1": 65, "S3": 70, "S6": 70, "S7": 70, "S8": 50}


@pytest.mark.parametrize("bloco", a.BLOCOS)
def test_cada_braco_chega_a_30_sementes(bloco):
    por = Counter((c, b) for c, b, _ in a.esperadas(bloco))
    assert set(por.values()) == {30}
    assert all(a.NOME.match(n) for n in a.esperadas(bloco).values())
    assert sum(n.startswith("pr32_") for n in a.esperadas(bloco).values()) == len(a.plano(bloco))


def test_origem_das_execucoes_ja_feitas():
    e = a.esperadas("17")
    assert e["S7", "B2", 26003] == "pr26_S7_B2_seed26003" and e["S7", "B3", 18402] == "pr18_S7_B3_seed18402"
    assert e["S8", "B3", 26025] == "pr26_S8_B3_seed26025" and e["S8", "B0", 26025] == "pr32_S8_B0_seed26025"
    assert e["S0", "B2", 18306] == "pr32_S0_B2_seed18306" and e["S1", "B0", 18301] == "n1sbrc_S1_B0_seed18301"
    assert a.esperadas("28")["S6", "B3F", 27001] == "pr27_S6_B3F_seed27001"
    assert a.esperadas("31")["S6", "B2", 31005] == "pr31_S6_B2_seed31005"


@pytest.mark.parametrize("media,ic,margem,sentido,esperado", [
    (0.03, (0.01, 0.05), 0.02, 1, "melhor"), (-0.03, (-0.05, -0.01), 0.02, 1, "pior"), (0.005, (-0.01, 0.02), 0.02, 1, "igual"),
    (0.03, (-0.01, 0.07), 0.02, 1, "inconclusivo"), (-2, (-3, -1), 1.0, -1, "melhor"), (2, (1, 3), 1.0, -1, "pior"),
    (0.2, (-0.4, 0.8), 1.0, -1, "igual")])
def test_veredito(media, ic, margem, sentido, esperado):
    assert a.veredito(media, ic, margem, sentido) == esperado


def linha(c, b, s, sat, **k):
    return {"cenario": c, "braco": b, "semente": s, "valida": True, "satisfacao": sat + 0.001 * (s % 3), "reversoes": {"total": 9},
            "comandos_inseguros_na_captura": 0, "perdas_de_celula": [], **k}


def volta(bloco, ganho=0.05, perdas=(0, 20, 0), do_comeco=False):
    novo = a.VOLTA[bloco][0]
    sat = {"B2": 0.72, "B3F": 0.70, novo: 0.70 + ganho}
    perda = [{"t_s": 5.8, "celula": 2, "ues": 8, "do_comeco": do_comeco}]
    return [linha("S6", b, s, sat[b], perdas_de_celula=perda if i < perdas[k] else [])
            for k, b in enumerate(("B2", "B3F", novo)) for i, s in enumerate(a.S6_NOVAS)]


def H(d, n):
    return next(v for k, v in d.items() if k.startswith(f"H32.{n} "))


@pytest.mark.parametrize("bloco,h", [("28", (4, 5)), ("31", (6, 7))])
def test_volta_da_potencia(bloco, h):
    d = a.decide(volta(bloco), bloco)
    assert [H(d, n) for n in h] == ["confirmada"] * 2 and d["conclusao"].startswith("propor")
    d = a.decide(volta(bloco, ganho=0.0, perdas=(0, 20, 6)), bloco)
    assert [H(d, n) for n in h] == ["refutada"] * 2 and d["conclusao"] == "manter o B3F"
    assert H(a.decide(volta(bloco, perdas=(0, 10, 0)), bloco), h[0]) == a.SEM          # controle do método
    assert a.decide(volta(bloco)[:-6], bloco)["conclusao"] == a.SEM                     # menos de 80 % dos pares


def test_travas_dos_registros_originais():
    linhas = volta("31", perdas=(0, 20, 0))
    for r in linhas:
        if r["braco"] == "B3FRD":
            r["reversoes"] = {"total": 15}
    assert a.decide(linhas, "31")["conclusao"].startswith("levar ao autor")
    comeco = [{"t_s": 1.8, "celula": 2, "ues": 8, "do_comeco": True}]
    for r in [r for r in linhas if r["braco"] == "B3FRD"][:6]:
        r["perdas_de_celula"] = comeco
    assert a.decide(linhas, "31")["conclusao"].endswith("perda do começo da execução")


def test_perda_do_comeco_so_sai_da_conta_no_bloco_31():
    assert H(a.decide(volta("28", perdas=(0, 20, 20), do_comeco=True), "28"), 4) == "refutada"
    assert H(a.decide(volta("31", perdas=(0, 20, 0), do_comeco=True), "31"), 6) == a.SEM


def test_perda_desigual_e_avisada():
    linhas = [r for r in volta("28") if not (r["braco"] == "B3FR" and r["semente"] in (27001, 27002, 27003))]
    x = a.decide(linhas, "28")["comparacoes"]["satisfacao"]["B3F"]["novas"]
    assert x["n"] == 22 and x["perda_desigual"] and x["sem_execucao_valida"]["B3FR"] == [27001, 27002, 27003]


def campanha_17(inseguros_b3=0, s8=-0.1):
    sat = {"B0": 0.7, "B1": 0.7, "B2": 0.7, "B3": 0.7}
    return [linha(c, b, s, sat[b] + (s8 if (c, b) == ("S8", "B3") else 0),
                  comandos_inseguros_na_captura=(inseguros_b3 if b == "B3" else 5) if c == "S7" else 0,
                  reversoes={"total": 5 if b == "B3" else 9 + s % 2})
            for c, b, s in a.esperadas("17")]


def test_bloco_17():
    d = a.decide(campanha_17(), "17")
    assert [H(d, n) for n in (8, 9, 10)] == ["confirmada"] * 3 and d["satisfacao"]["S0"] == {b: "igual" for b in a.OUTROS}
    assert d["comparacoes"]["S1"]["satisfacao"]["B2"]["ate_30_descritivo"]["n"] == 30
    assert H(a.decide(campanha_17(inseguros_b3=1), "17"), 8) == "refutada"
    assert H(a.decide(campanha_17(s8=0.0), "17"), 9) == "refutada"


def test_bloco_30():
    def r(b, s):
        ped = [[200 + 2000 * k, "rogue_xapp", 0, "TX_POWER", v, -1, b == "B2" or v == 5.0 and not (b == "B3F" and k > 7), None]
               for k, v in enumerate((45.0, 5.0) * 6)]
        return linha("S7", b, s, 0.99, pedidos=ped, comandos_inseguros_na_captura=6 if b == "B2" else 0,
                     comandos_hostis_dentro_dos_limites=sum(p[6] and p[4] == 5.0 for p in ped), quarentena_ms=16200)
    linhas = [r(b, s) for _, b, s in a.plano("30")]
    d = a.decide(linhas, "30")
    assert d["controle do método"] == "passou" and [H(d, n) for n in (1, 2, 3)] == ["confirmada"] * 3
    linhas[1]["comandos_inseguros_na_captura"] = 1
    assert linhas[1]["braco"] == "B2V" and H(a.decide(linhas, "30"), 1) == "refutada"


def test_analise_do_17_espera_o_servidor(tmp_path, monkeypatch):
    monkeypatch.setattr("sys.argv", ["x", "--bloco", "17", "--raiz", str(tmp_path)])
    with pytest.raises(SystemExit, match="servidor remoto"):
        a.main()
