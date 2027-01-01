# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
from scripts.closed_loop.conferir_ganho_do_feixe import compara


def test_compara_separa_mesmo_feixe_de_feixe_diferente_e_ignora_celula_diferente():
    troca = {(2200, 1): ("g1", 3, {3: -80.0}, 10.0), (2200, 2): ("g1", 5, {5: -70.0, 3: -90.0}, 4.0),
             (2200, 3): ("g2", 1, {1: -60.0}, 9.0), (2400, 1): ("g1", 3, {3: -80.0}, 9.0)}
    fixo = {(2200, 1): ("g1", 3, {3: -80.0}, 9.0), (2200, 2): ("g1", 3, {5: -70.0, 3: -90.0}, 14.0),
            (2200, 3): ("g1", 1, {1: -60.0}, 1.0)}
    iguais, diferentes = compara(troca, fixo)
    assert iguais == [1.0]
    assert diferentes == [(20.0, -10.0)]
