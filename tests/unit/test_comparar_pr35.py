# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Pré-registro 35: plano, braço da Beamformer calada, pareamento por UE, hipóteses e conclusão do S6G."""

import json
from pathlib import Path

import pytest

from scripts.closed_loop import comparar_pr35 as a
from scripts.closed_loop import valores_ric as vr

ROOT = Path(__file__).resolve().parents[2]


def campanha(sinr=(3, 3, 3, 3, 3), satisfacao=0.0, difere=0, trocas=1):
    """``sinr`` e ``satisfacao``: troca menos fixo; ``difere``: em quantas sementes a RDL difere do B2; ``trocas``: por execução."""
    out = []
    for b, s in a.plano():
        i, t = s - 35001, b == "troca"
        out.append({"braco": b, "semente": s, "valida": True, "satisfacao": 0.5 + 0.01 * i + satisfacao * t, "reversoes": {"total": 4},
                    "trocas": [[4000, 16, 9]] * trocas * t, "difere_do_b2_ms": 6000 if t and i < difere else None,
                    "sinr": {(k, 16): 20.0 + sinr[i] * (t and k > 4000) for k in range(4000, 8001, 200)},
                    "kpi": {(k / 10, 16): ("1", str(k + (t and k > 41))) for k in range(300)}})
    return out


def resultado(linhas):
    d = a.decide(linhas)
    return [v for k, v in d.items() if k.startswith("H35")], d["conclusao"]


def test_plano_e_nomes():
    p = a.plano()
    assert len(p) == len(set(p)) == 10 and [b for b, _ in p[::2]] == ["troca", "fixo", "troca", "fixo", "troca"]
    assert a.da_campanha("pr35t_S6Gx06_N12_seed35001") and a.da_campanha("pr35f_S6Gx06_N12_seed35005")
    for nome in ("pr35f_S6Gx06_N12_seed35000", "feixes_S6Gx06_N12_seed34000", "pr35t_S6Fx06_N12_seed35001"):
        assert not a.da_campanha(nome)


def test_o_braco_fixo_muda_so_a_margem_da_beamformer():
    antes = vr.values("S6Gx06", "xapps")
    depois = vr.set_params(vr.values("S6Gx06", "xapps"), "S6Gx06", [f"beamformer.bf_beam_margin_db={a.MARGEM_DB['fixo']}"])
    mudou = [(x, y) for x, y in zip(antes["xapps"], depois["xapps"]) if x != y]
    assert len(mudou) == 1 and mudou[0][1] == {**mudou[0][0], "xappId": "beamformer", "params": {"bf_beam_margin_db": 1000.0}}
    for errado in ("beamformer.margem=1", "traffic_steering.ts_priority=1"):
        with pytest.raises(SystemExit):
            vr.set_params(antes, "S6Gx06", [errado])


def test_a_margem_do_braco_da_troca_e_a_da_xapp():
    from src.xapps.proprias import Beamformer
    assert Beamformer.DEFAULTS["bf_beam_margin_db"] == a.MARGEM_DB["troca"]


def test_ues_que_andam_no_cenario():
    cen = json.loads((ROOT / "simulations/nori/cenarios/S6G.json").read_text(encoding="utf-8"))
    assert a.moveis(cen) == list(range(12, 18))


def test_pareia_no_mesmo_ue_e_instante():
    r = {(x["braco"], x["semente"]): x for x in campanha()}
    p = a.pareia(r["troca", 35001], r["fixo", 35001])
    assert p["amostras"] == 21 and p["sinr_db"] == pytest.approx(3 * 20 / 21, abs=0.001)
    assert p["efeito_das_trocas"] == [{"t_ms": 4000, "ue": 16, "feixe": 9, "ganho_db": 3.0}]
    assert (p["primeira_troca_ms"], p["primeira_diferenca_ms"]) == (4000, 4200)


def test_volta_de_feixe_so_conta_no_mesmo_ue():
    assert a.voltas_de_feixe([[1000, 16, 5], [1000, 17, 9], [2000, 16, 6], [3000, 17, 5], [4000, 16, 5]]) == 1
    assert a.voltas_de_feixe([[1000, 16, 5], [2000, 16, 6], [6200, 16, 5]]) == 0


def test_primeira_janela_em_que_o_b2_escolheria_outra_coisa():
    def janela(t, propostas, escolhidas):
        return {"event": "window_decision", "t_ms": t, "decision": {"selected": escolhidas},
                "proposals": [{"id": i, "gnb": 0, "parameter": p, "ue": ue, "priority": pr, "t": t, "arrival": k}
                              for k, (i, p, ue, pr) in enumerate(propostas)]}
    juntos = janela(200, [("a", "BEAM_INDEX", 16, 70), ("b", "BEAM_INDEX", 17, 70), ("c", "TX_POWER", None, 75)], ["a", "b", "c"])
    recusa = janela(400, [("d", "BEAM_INDEX", 16, 70), ("e", "TX_POWER", None, 75)], ["e"])
    assert a.difere_do_b2([juntos]) is None and a.difere_do_b2([juntos, recusa]) == 400


REVER, OUTRO = "rever a regra da Beamformer antes de outra campanha com feixes", \
    "a Beamformer fica como está; o S6G não separa a RDL da prioridade estática e precisa de outro desenho"


@pytest.mark.parametrize("mudanca,hipoteses,conclusao", [
    ({}, ["confirmada", "refutada", "refutada"], OUTRO),
    ({"satisfacao": 0.03, "difere": 3}, ["confirmada"] * 3, "propor a campanha da RDL contra a prioridade estática no S6G"),
    ({"difere": 2}, ["confirmada", "refutada", "refutada"], OUTRO),
    ({"satisfacao": -0.03, "difere": 5}, ["confirmada", "refutada", "confirmada"], REVER),
    ({"sinr": (0.5,) * 5}, ["refutada"] * 3, REVER),
    ({"sinr": (9, 9, 9, 9, -3)}, ["refutada"] * 3, REVER),
    ({"trocas": 0}, ["sem resposta"] * 3, "sem resposta: há semente sem nenhuma troca de feixe; rever o cenário")])
def test_criterio(mudanca, hipoteses, conclusao):
    assert resultado(campanha(**mudanca)) == (hipoteses, conclusao)


def test_execucao_que_falta_deixa_tudo_sem_resposta():
    assert resultado(campanha()[1:]) == (["sem resposta"] * 3, "sem resposta: falta execução válida")
