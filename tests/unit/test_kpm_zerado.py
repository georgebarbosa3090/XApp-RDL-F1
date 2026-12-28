# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Vazão zerada no KPM depois de o UE se reconectar (achado 122)."""

from scripts.closed_loop import kpm_zerado as kz


def caso(vazao_kpm, recebe=0.5, cai_em=8, n=30):
    """Um UE que desconecta na janela ``cai_em`` e volta na seguinte com ``vazao_kpm``."""
    janelas = [(round(0.2 * (i + 1), 1), {4: (i != cai_em, 0.0 if i == cai_em else vazao_kpm if i > cai_em else 0.5)})
               for i in range(n)]
    return janelas, {4: {t: recebe for t, _ in janelas}}


def test_zero_depois_de_reconectar_recebendo_dados():
    achados, total = kz.trechos(*caso(0.0))
    assert achados == [(4, 21, True)] and total == 24


def test_nao_conta_quem_nao_recebe_nem_quem_tem_vazao():
    assert kz.trechos(*caso(0.0, recebe=0.0))[0] == [] and kz.trechos(*caso(0.4))[0] == []


def test_resumo_por_cenario():
    r = kz.resume({("S6", "B3F"): [kz.trechos(*caso(0.0)), kz.trechos(*caso(0.4))]})
    assert r["trechos"] == r["trechos_depois_de_desconectar"] == 1
    assert r["por_cenario"]["S6 B3F"] == {"execucoes": 2, "atingidas": 1, "ues_por_execucao": 0.5, "medidas_zeradas_pct": 43.8}
