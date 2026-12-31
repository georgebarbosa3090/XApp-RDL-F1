#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Comandos aceitos de uma execução, para a repetição sem RIC (docs/preregistros/34): "t célula tipo a b", um por linha.

    python scripts/closed_loop/comandos_gravados.py <pasta da execução> > comandos.txt

Lê ``logs/stdout.log``. Para se algum comando não for reconhecido ou tiver sido recusado: a repetição ficaria incompleta.
"""
import re
import sys
from pathlib import Path

C = re.compile(r"\[RDL-E2-CTRL\] t=([\d.]+)s célula (\d+) (\S+) requestor=\d+ instance=\d+ ranFunction=\d+ -> (.*)")
TIPOS = {"TX_POWER": re.compile(r"ACK \(TxPower=([-\d.]+) dBm; \)"),
         "PRB_QUOTA": re.compile(r"ACK \(SST \d+: garantido \d+ %, min \d+ %, max (\d+) %; \)"),
         "HANDOVER": re.compile(r"ACK \(UE IMSI (\d+) RNTI \d+: célula \d+ -> (\d+)")}


def ler(texto):
    out = []
    for m in C.finditer(texto):
        if m[3] == "FIM_DE_DECISAO":
            continue
        d = TIPOS[m[3]].match(m[4]) if m[3] in TIPOS else None
        if d is None:
            raise SystemExit(f"comando não reconhecido: {m[0]}")
        out.append((m[1], m[2], m[3], d[1], d[2] if m[3] == "HANDOVER" else "0"))
    return out


if __name__ == "__main__":
    for c in ler((Path(sys.argv[1]) / "logs/stdout.log").read_text(encoding="utf-8", errors="replace")):
        print(*c)
