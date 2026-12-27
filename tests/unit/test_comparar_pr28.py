# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Pré-registro 28: plano, hipóteses e conclusão da volta da potência livre da trava no S6."""

import json
from pathlib import Path

import pytest

from scripts.closed_loop import comparar_pr28 as a

ROOT = Path(__file__).resolve().parents[2]


def campanha(ganho=0.05, perdas=(0, 5, 0), reversoes=(9, 9, 9), inseguros=0):
    """``perdas``: em quantas das cinco sementes B2, B3F e B3FR perdem célula; ``ganho``: satisfação do B3FR sobre o B3F."""
    sat = {"B2": 0.72, "B3F": 0.67, "B3FR": 0.67 + ganho}
    por = {b: (perdas[i], reversoes[i]) for i, b in enumerate(a.BRACOS)}
    return [{"braco": b, "semente": s, "valida": True, "satisfacao": sat[b] + 0.001 * (s % 3), "reversoes": {"total": por[b][1]},
             "perdas_de_celula": [[5.8, 2, 8]] if s - 28001 < por[b][0] else [],
             "comandos_inseguros_na_captura": inseguros * (b == "B3FR")} for _, b, s in a.plano()]


def resultado(linhas):
    d = a.decide(linhas)
    return [v for k, v in d.items() if k.startswith("H28")], d["conclusao"]


def test_plano_e_cenario():
    p = a.plano()
    assert len(p) == len(set(p)) == 15 and {b for _, b, _ in p[::3]} == set(a.BRACOS)
    assert json.loads((ROOT / "simulations/nori/cenarios/S6.json").read_text(encoding="utf-8"))["radio"]["srs"] is False


def test_nome_das_execucoes():
    assert a.da_campanha("pr28_S6_B3FR_seed28001") and a.da_campanha("pr28_S6_B3F_seed28005")
    assert not a.da_campanha("pr28_S6_B3FR_seed28000") and not a.da_campanha("pr27_S6_B3F_seed28001")
    assert a.NOME.search("pr28_S6_B3FR_seed28001")[2] == "B3FR"


@pytest.mark.parametrize("mudanca,hipoteses,conclusao", [
    ({}, ["confirmada"] * 3, "propor a campanha do B3FR nos outros cenários"),
    ({"reversoes": (9, 9, 11)}, ["confirmada"] * 3, "levar ao autor: atende melhor, mas oscila mais que a prioridade estática"),
    ({"perdas": (0, 5, 2)}, ["refutada", "confirmada", "confirmada"], "manter o B3F"),
    ({"perdas": (0, 2, 0)}, ["sem resposta", "confirmada", "confirmada"], "manter o B3F"),
    ({"ganho": 0.0}, ["confirmada", "refutada", "refutada"], "manter o B3F"),
    ({"inseguros": 1}, ["confirmada", "confirmada", "refutada"], "manter o B3F")])
def test_criterio(mudanca, hipoteses, conclusao):
    assert resultado(campanha(**mudanca)) == (hipoteses, conclusao)


def test_execucao_faltando_deixa_sem_resposta():
    assert resultado(campanha()[1:]) == (["sem resposta"] * 3, "sem resposta: falta execução válida")


def grava(run, srs, voltas):
    (run / "raw").mkdir(parents=True)
    (run / "raw/cenario_resolvido.json").write_text(json.dumps({"radio": {"srs": srs}}), encoding="utf-8")
    janelas = [{"type": "window", "t": round(0.2 * (i + 1), 1), "actions": [], "decision": {"service_returns": voltas if i == 3 else []},
                "kpm": {"cells": [{"gnb": 0, "tx_power_dbm": 10.0, "n_ues": 5}]}} for i in range(30)]
    (run / "raw/closed_loop_log.jsonl").write_text("\n".join(map(json.dumps, janelas)) + "\n", encoding="utf-8")
    return run


@pytest.mark.parametrize("braco,srs,voltas,valida", [("B3FR", False, [{"after_ms": 200}], True), ("B3F", False, [], True),
                                                     ("B3F", False, [{"after_ms": 200}], False), ("B3FR", True, [], False)])
def test_so_vale_sem_srs_e_com_a_volta_livre_no_braco_certo(tmp_path, monkeypatch, braco, srs, voltas, valida):
    monkeypatch.setattr(a.n1, "analisa", lambda run: {"execucao": run.name, "braco": braco, "semente": 28001, "valida": True})
    r = a.analisa(grava(tmp_path / f"pr28_S6_{braco}_seed28001", srs, voltas))
    assert r["valida"] is valida and (not valida or r["voltas_dentro_de_1_s"] == len(voltas))
