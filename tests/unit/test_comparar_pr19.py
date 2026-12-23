"""Critério do pré-registro 19 (scripts/closed_loop/comparar_pr19.py), com medidas inventadas."""

from scripts.closed_loop import comparar_pr19 as p


def rows(loss, unsafe=0):
    """``loss``: degrau -> B3 menos B2 na satisfação, igual nas cinco sementes a menos de um desvio pequeno."""
    out = []
    for n, d in loss.items():
        for i, s in enumerate(p.SEMENTES):
            for arm in (p.REGRA, p.RDL):
                out.append({"valida": True, "xapps": n, "semente": s, "braco": arm, "reversoes": {"total": 3},
                            "satisfacao": 0.7 + i / 1000 + (d + i / 10000 if arm == p.RDL else 0),
                            "comandos_inseguros_na_captura": unsafe if arm == p.RDL else 5})
    return out


H1, H2, H3 = ("H19.1 (B3 atende pior que B2, por degrau)", "H19.2 (a perda cresce de 6 para 12 xApps)",
              "H19.3 (nenhum comando inseguro do B3)")


def test_names():
    assert p.na_comparacao("pr19_S6Ex08_B3_seed19101") and p.na_comparacao("pr19_S6Ex12_B2_seed19105")
    for name in ("pr19_S6Ex08_B3_seed19100", "pr19_S6Ex04_B3_seed19101", "valida_S6Ex08_N12X_seed9991"):
        assert not p.na_comparacao(name)


def test_growing_loss_is_confirmed():
    c = p.decide(rows({6: -0.03, 8: -0.05, 10: -0.07, 12: -0.09}), comum=0.0)
    assert set(c[H1].values()) == {"confirmada"} and c[H2] == c[H3] == "confirmada"


def test_constant_loss_and_unsafe_command_are_refuted():
    c = p.decide(rows({6: -0.05, 8: -0.05, 10: -0.05, 12: -0.05}, unsafe=1), comum=0.0)
    assert c[H1][6] == "confirmada" and c[H2] == c[H3] == "refutada"


def test_notebook_part_alone_answers_only_its_steps():
    r = rows({8: -0.05, 10: 0.0})
    c = p.decide(r)
    assert c[H1] == {6: "sem resposta", 8: "confirmada", 10: "refutada", 12: "sem resposta"}
    assert c[H2] == c[H3] == "sem resposta" and c["escala_8_10"]["media"] > 0 and c["degraus_incompletos"] == [6, 12]
    assert "| 8 | satisfacao |" in p.tabela(r, c)
    assert p.decide(r[1:])[H1][8] == "sem resposta"


def test_scale_needs_the_two_machines_to_agree():
    r = rows({6: 0.0, 8: 0.0, 10: 0.0, 12: -0.1})
    assert p.decide(r)[H2].startswith("sem resposta") and p.decide(r, comum=0.03)[H2].endswith("divergem")
