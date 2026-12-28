"""Leitor de despejos do ns-3 (achado 110): despejo ELF mínimo com três blocos livres encadeados."""
import importlib.util
import struct
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "ler_despejo_ns3", Path(__file__).resolve().parents[2] / "scripts" / "ler_despejo_ns3.py")
ler = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ler)

BASE, TAM = 0x500000000000, 0x1000


def despejo(perdidas):
    mem = bytearray(TAM)
    blocos = [BASE + 0x100 * k for k in (1, 2, 3)]
    for k, b in enumerate(blocos):
        o = b - BASE
        struct.pack_into("<QQQ", mem, o + 8, 0xB1, blocos[(k + 1) % 3], blocos[(k - 1) % 3])
        struct.pack_into("<II", mem, o + 0x40, 218, 0)                      # consultas a GetObject e id do nó
    struct.pack_into("<Q", mem, blocos[1] - BASE + 0x18, blocos[0] - perdidas)
    cab = bytearray(64 + 56)
    struct.pack_into("<Q", cab, 32, 64)
    struct.pack_into("<H", cab, 56, 1)
    struct.pack_into("<IIQQQQQQ", cab, 64, 1, 6, len(cab), BASE, 0, TAM, TAM, 8)
    return ler.Despejo(bytes(cab + mem))


def test_lista_integra():
    assert ler.blocos_corrompidos(despejo(0)) == (3, [])


def test_referencia_perdida_aparece_como_menos_um():
    integros, errados = ler.blocos_corrompidos(despejo(1))
    assert integros == 1 and len(errados) == 1   # o vizinho que aponta para o bloco errado também sai da conta
    assert errados[0]["erro_em_bk"] == -1 and errados[0]["tamanho"] == 0xB0
    assert errados[0]["se_for_no"] == {"id": 0, "consultas_a_getobject": 218}
