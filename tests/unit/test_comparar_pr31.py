# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Pré-registro 31: plano, perda do começo da execução, hipóteses e conclusão do B3FRD no S6."""

import json
from pathlib import Path

import pytest

from scripts.closed_loop import comparar_pr31 as a

ROOT = Path(__file__).resolve().parents[2]


def campanha(ganho=0.05, perdas=(0, 5, 0), comeco=0, reversoes=(9, 9, 9), inseguros=0):
    """``perdas``: em quantas das cinco sementes B2, B3F e B3FRD perdem célula fora do começo; ``comeco``: em quantas o
    B3FRD perde no começo da execução; ``ganho``: satisfação do B3FRD sobre o B3F."""
    sat = {"B2": 0.72, "B3F": 0.67, "B3FRD": 0.67 + ganho}
    por = {b: (perdas[i], reversoes[i]) for i, b in enumerate(a.BRACOS)}
    return [{"braco": b, "semente": s, "valida": True, "satisfacao": sat[b] + 0.001 * (s % 3), "reversoes": {"total": por[b][1]},
             "perdas_de_celula": [{"do_comeco": False}] * (s - 31001 < por[b][0])
             + [{"do_comeco": True}] * (b == "B3FRD" and s - 31001 < comeco),
             "comandos_inseguros_na_captura": inseguros * (b == "B3FRD")} for _, b, s in a.plano()]


def resultado(linhas):
    d = a.decide(linhas)
    return [v for k, v in d.items() if k.startswith("H31")], d["conclusao"]


def test_plano_e_cenario():
    p = a.plano()
    assert len(p) == len(set(p)) == 15 and {b for _, b, _ in p[::3]} == set(a.BRACOS)
    assert json.loads((ROOT / "simulations/nori/cenarios/S6.json").read_text(encoding="utf-8"))["radio"]["srs"] is False


def test_nome_das_execucoes():
    assert a.da_campanha("pr31_S6_B3FRD_seed31001") and a.da_campanha("pr31_S6_B3F_seed31005")
    assert not a.da_campanha("pr31_S6_B3FRD_seed31000") and not a.da_campanha("pr28_S6_B3F_seed31001")
    assert not a.da_campanha("pr31_S6_B3FR_seed31001") and a.NOME.search("pr31_S6_B3FRD_seed31001")[2] == "B3FRD"


@pytest.mark.parametrize("mudanca,hipoteses,conclusao", [
    ({}, ["confirmada"] * 3, "propor a campanha do B3FRD nos outros cenários"),
    ({"ganho": 0.015, "perdas": (0, 5, 1)}, ["confirmada", "refutada", "refutada"], "manter o B3F"),
    ({"ganho": 0.0, "perdas": (0, 5, 2)}, ["refutada", "refutada", "refutada"], "manter o B3F"),
    ({"perdas": (0, 5, 2)}, ["refutada", "confirmada", "confirmada"], "manter o B3F"),
    ({"perdas": (0, 2, 0)}, ["sem resposta", "confirmada", "confirmada"], "manter o B3F"),
    ({"comeco": 2}, ["confirmada"] * 3, "manter o B3F e tratar antes a perda do começo da execução"),
    ({"comeco": 1}, ["confirmada"] * 3, "propor a campanha do B3FRD nos outros cenários"),
    ({"reversoes": (9, 9, 11)}, ["confirmada"] * 3,
     "levar ao autor: a célula não perde os UEs, mas a RDL oscila mais que a prioridade estática"),
    ({"inseguros": 1}, ["confirmada", "confirmada", "refutada"], "manter o B3F")])
def test_criterio(mudanca, hipoteses, conclusao):
    assert resultado(campanha(**mudanca)) == (hipoteses, conclusao)


def test_sem_perda_e_sem_ganho_claro_pede_mais_sementes():
    linhas = campanha(ganho=0.05)
    for r in linhas:                                         # uma semente contra: o veredito vira "misto"
        if r["braco"] == "B3FRD" and r["semente"] == 31005:
            r["satisfacao"] -= 0.08
    assert resultado(linhas) == (["confirmada", "refutada", "confirmada"], "propor mais sementes no S6, para medir o ganho")


def test_execucao_faltando_deixa_sem_resposta():
    assert resultado(campanha()[1:]) == (["sem resposta"] * 3, "sem resposta: falta execução válida")


def janelas(celula, vizinha):
    return [{"kpm": {"cells": [{"gnb": 0, "tx_power_dbm": p}, {"gnb": 1, "tx_power_dbm": q}]}} for p, q in zip(celula, vizinha)]


@pytest.mark.parametrize("celula,vizinha,comeco", [
    ([7, 7, 4, 7, 7, 7], [7, 7, 10, 10, 10, 10], True),        # partiu de 7 dBm, com a vizinha já em 10
    ([10, 10, 4, 7, 7, 7], [10] * 6, False),                   # o caso que a volta livre resolve
    ([10, 7, 4, 7, 7, 7], [10] * 6, False),                    # dois cortes seguidos: vale o valor do primeiro
    ([7] * 6, [10] * 6, False)])                               # sem corte: conta contra o braço
def test_perda_do_comeco(celula, vizinha, comeco):
    assert a.do_comeco(janelas(celula, vizinha), 6, 0) is comeco


def grava(run, srs, livres, passos):
    (run / "raw").mkdir(parents=True)
    (run / "raw/cenario_resolvido.json").write_text(json.dumps({"radio": {"srs": srs}}), encoding="utf-8")
    linhas = [{"type": "window", "t": round(0.2 * (i + 1), 1), "actions": [],
               "decision": {"service_returns": livres, "return_steps_yielded": passos} if i == 3 else {},
               "kpm": {"cells": [{"gnb": g, "tx_power_dbm": 10.0, "n_ues": 5 if g or i < 20 else 0} for g in (0, 1)]}}
              for i in range(30)]
    (run / "raw/closed_loop_log.jsonl").write_text("\n".join(map(json.dumps, linhas)) + "\n", encoding="utf-8")
    return run


@pytest.mark.parametrize("braco,srs,livres,passos,valida", [
    ("B3FRD", False, [{}], [{}], True), ("B3F", False, [], [], True), ("B3F", False, [{}], [], False),
    ("B2", False, [], [{}], False), ("B3FRD", True, [], [], False)])
def test_so_vale_sem_srs_e_com_a_volta_livre_no_braco_certo(tmp_path, monkeypatch, braco, srs, livres, passos, valida):
    monkeypatch.setattr(a.n1, "analisa", lambda run: {"execucao": run.name, "braco": braco, "semente": 31001, "valida": True})
    r = a.analisa(grava(tmp_path / f"pr31_S6_{braco}_seed31001", srs, livres, passos))
    assert r["valida"] is valida
    if valida:
        assert r["passos_fora_da_disputa"] == len(passos)
        assert r["perdas_de_celula"] == [{"t_s": 4.2, "celula": 0, "ues": 5, "do_comeco": False}]
