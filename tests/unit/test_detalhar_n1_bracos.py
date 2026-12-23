# Autor: George Barbosa
"""Primeira divergência entre dois braços (scripts/closed_loop/detalhar_n1_bracos.py)."""

from scripts.closed_loop.detalhar_n1_bracos import divergencia, trajetoria


def janela(t, *valores):
    return {"event": "window_decision", "t_ms": t,
            "proposals": [{"gnb": "gnb_0", "parameter": "TX_POWER", "ue": None, "value": v} for v in valores]}


def comando(t, valor):
    return {"event": "control_request", "t_ms": t, "cell_id": 1, "parameter": "TX_POWER", "value": valor}


def test_iguais_mesmo_com_outra_ordem_na_janela():
    a = trajetoria([janela(200, 1.0, 4.0), comando(200, 1.0), comando(200, 4.0)])
    b = trajetoria([janela(200, 4.0, 1.0), comando(200, 4.0), comando(200, 1.0)])
    assert divergencia(a, b) == ("iguais", None)


def test_decisao_quando_as_propostas_eram_as_mesmas():
    a = trajetoria([janela(200, 1.0), comando(200, 1.0), janela(400, 4.0), comando(400, 4.0)])
    b = trajetoria([janela(200, 1.0), comando(200, 1.0), janela(400, 4.0), janela(600, 4.0), comando(600, 4.0)])
    assert divergencia(a, b) == ("decisao", 400)


def test_propostas_quando_mudam_antes_ou_na_mesma_janela():
    a = trajetoria([janela(200, 1.0), comando(200, 1.0)])
    b = trajetoria([janela(400, 1.0), comando(400, 1.0)])
    assert divergencia(a, b) == ("propostas", 200)
    assert divergencia(a, trajetoria([])) == ("propostas", 200)


def test_janela_sem_proposta_nao_conta_como_diferenca():
    assert divergencia(trajetoria([janela(200)]), trajetoria([janela(400)])) == ("iguais", None)
