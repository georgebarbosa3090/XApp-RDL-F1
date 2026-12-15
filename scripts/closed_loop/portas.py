#!/usr/bin/env python3
# Autor: George Barbosa
"""
Conferência das portas TCP das simulações em malha fechada.

As campanhas rodam em fila dupla. Com SO_REUSEPORT (a RMR usa), dois processos escutam a mesma porta sem erro, e o
kernel distribui as conexões entre eles: foi assim que as filas da cl_pr11 misturaram as mensagens do Traffic Steering
(docs/07, achado 87). Uma porta está em disputa quando dois sockets escutam nela em endereços que se sobrepõem.

- orquestrador: confere as portas da própria execução ao iniciar e a cada 5 s simulados; em disputa, a execução para;
- vigia da campanha: confere a máquina toda a cada verificação.

Uso: python3 scripts/closed_loop/portas.py      # código 1 e a lista, se houver porta em disputa
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

TABELAS = ("/proc/net/tcp", "/proc/net/tcp6")


def sockets_em_escuta() -> List[Tuple[str, str, int, str]]:
    """(tabela, endereço, porta, inode) de cada socket TCP em escuta nesta rede."""
    out = []
    for tab in TABELAS:
        try:
            linhas = Path(tab).read_text(encoding="ascii").splitlines()[1:]
        except OSError:
            continue
        for c in (x.split() for x in linhas):
            if c[3] == "0A":
                end, porta = c[1].rsplit(":", 1)
                out.append((tab, end, int(porta, 16), c[9]))
    return out


def em_escuta(porta: int) -> int:
    return sum(1 for s in sockets_em_escuta() if s[2] == porta)


def em_disputa() -> List[int]:
    """Portas com mais de um socket em escuta no mesmo endereço ou com um deles em todos os endereços."""
    por: Dict[Tuple[str, int], List[str]] = {}
    for tab, end, porta, _ in sockets_em_escuta():
        por.setdefault((tab, porta), []).append(end)
    return sorted({porta for (_, porta), ends in por.items()
                   if len(ends) > len(set(ends)) or (len(ends) > 1 and any(set(e) == {"0"} for e in ends))})


def processos_da_arvore(raiz: int) -> Set[int]:
    filhos: Dict[int, List[int]] = {}
    for p in Path("/proc").iterdir():
        if p.name.isdigit():
            try:
                ppid = int((p / "stat").read_text(encoding="utf-8", errors="replace").rsplit(")", 1)[1].split()[1])
            except (OSError, IndexError):
                continue                                   # o processo terminou durante a leitura
            filhos.setdefault(ppid, []).append(int(p.name))
    out, pilha = set(), [raiz]
    while pilha:
        p = pilha.pop()
        out.add(p)
        pilha += filhos.get(p, [])
    return out


def portas_da_arvore(raiz: Optional[int] = None) -> List[int]:
    """Portas em que o processo ``raiz`` (padrão: este) e os descendentes escutam."""
    inodes = set()
    for pid in processos_da_arvore(raiz or os.getpid()):
        try:
            for fd in os.scandir(f"/proc/{pid}/fd"):
                alvo = os.readlink(fd.path)
                if alvo.startswith("socket:["):
                    inodes.add(alvo[8:-1])
        except OSError:
            continue
    return sorted({porta for _, _, porta, inode in sockets_em_escuta() if inode in inodes})


def conferir_execucao() -> List[int]:
    """Portas desta execução; RuntimeError se alguma estiver em disputa."""
    minhas = portas_da_arvore()
    ruins = sorted(set(minhas) & set(em_disputa()))
    if ruins:
        raise RuntimeError(f"porta(s) {ruins} em disputa com outro processo: as mensagens se misturariam; execução interrompida")
    return minhas


def main() -> int:
    ruins = em_disputa()
    print(f"portas em disputa: {' '.join(map(str, ruins))}" if ruins else "nenhuma porta em disputa")
    return 1 if ruins else 0


if __name__ == "__main__":
    sys.exit(main())
