#!/usr/bin/env python3
"""Procura, no despejo de memória de uma quebra do ns-3, o sinal de referência perdida num objeto (achado 110).

Um bloco livre da glibc guarda dois ponteiros: ``fd`` (posição 0) e ``bk`` (posição 8). Num objeto do ns-3, a posição 8 é
a contagem de referências. Se um Ptr mexe num objeto já liberado, ele tira 1 de ``bk``, e o ``free()`` seguinte acusa
"corrupted double-linked list". O script lista os blocos com ``bk`` errado por até 8 unidades e lê os campos de ns3::Node.

Uso: python3 scripts/ler_despejo_ns3.py <despejo.dmp> [...]      (no WSL: /mnt/c/Users/<usuário>/AppData/Local/Temp/wsl-crashes)
"""
import bisect
import mmap
import struct
import sys
from array import array

PT_LOAD, ESCRITA = 1, 2


class Despejo:
    """Segmentos de memória de um despejo ELF de 64 bits."""

    def __init__(self, dados):
        self.dados = dados
        inicio, = struct.unpack_from("<Q", dados, 32)
        n, = struct.unpack_from("<H", dados, 56)
        cab = [struct.unpack_from("<IIQQQQQQ", dados, inicio + 56 * i) for i in range(n)]
        self.seg = sorted((va, off, tam, flags) for tipo, flags, off, va, _, tam, _, _ in cab
                          if tipo == PT_LOAD and tam and off + tam <= len(dados))
        self._va = [s[0] for s in self.seg]

    def le(self, endereco):
        i = bisect.bisect_right(self._va, endereco) - 1
        if i < 0:
            return None
        va, off, tam, _ = self.seg[i]
        return struct.unpack_from("<Q", self.dados, off + endereco - va)[0] if endereco - va + 8 <= tam else None


def blocos_corrompidos(d: Despejo):
    """(elos íntegros, blocos com ``bk`` errado por poucas unidades)."""
    integros, errados = 0, []
    for va, off, tam, flags in d.seg:
        if not flags & ESCRITA:
            continue
        a = array("Q")
        a.frombytes(d.dados[off:off + (tam & ~7)])
        for i in range(1, len(a) - 1):
            fd, bk, tamanho = a[i], a[i + 1], a[i - 1] & ~7
            if fd & 15 or not 0x10000 <= fd < 1 << 47 or not 0x10000 <= bk < 1 << 47 or not 0x20 <= tamanho < 1 << 26:
                continue
            bloco = va + (i - 2) * 8
            if bloco & 15 or d.le(fd + 0x18) != bloco:
                continue
            falta = -bk & 15
            if d.le(bk + falta + 0x10) != bloco:
                continue
            if falta == 0:
                integros += 1
            elif falta <= 8:
                contagem_e_id = d.le(bloco + 0x40) or 0
                errados.append({"bloco": hex(bloco), "tamanho": tamanho, "erro_em_bk": -falta,
                                "se_for_no": {"id": contagem_e_id >> 32, "consultas_a_getobject": contagem_e_id & 0xFFFFFFFF}})
    return integros, errados


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for nome in sys.argv[1:]:
        with open(nome, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
            integros, errados = blocos_corrompidos(Despejo(m))
            print(f"{nome.rsplit('/', 1)[-1]}: {integros} elos íntegros, {len(errados)} com bk errado")
            for e in errados:
                print("  ", e)
