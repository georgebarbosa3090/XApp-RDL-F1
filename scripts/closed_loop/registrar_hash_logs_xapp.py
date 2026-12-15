#!/usr/bin/env python3
"""
Reparo de proveniência: acrescenta ao ``hashes.sha256`` de cada execução em malha fechada o sha256 dos logs das
xApps originais (``logs/xapp_*.log``) que ficaram fora dele.

Até o commit que corrigiu o orquestrador (``registrar_hash``), esse log era copiado para a execução depois que o
executor do ns-3 já tinha fechado o arquivo de hashes, e a auditoria (scripts/validate_provenance.py) reprovava a
execução por "evidências brutas sem hash". O hash acrescentado aqui é calculado depois do fato: atesta o conteúdo
do log a partir deste reparo, não desde o fim da execução. O relato da campanha declara quais execuções passaram
por ele (a lista sai na saída padrão e em ``--registro``).

Uso: python3 scripts/closed_loop/registrar_hash_logs_xapp.py experiments/runs/cl_pr11_* [--registro arquivo.txt]
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.closed_loop.orchestrator import registrar_hash  # noqa: E402


def faltantes(run_dir: Path) -> list[Path]:
    hashes = run_dir / "hashes.sha256"
    if not hashes.exists():
        return []
    registrados = {l.split("  ", 1)[1] for l in hashes.read_text(encoding="utf-8").splitlines() if "  " in l}
    return [p for p in sorted((run_dir / "logs").glob("xapp_*.log"))
            if p.relative_to(run_dir).as_posix() not in registrados]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+", type=Path)
    ap.add_argument("--registro", type=Path, help="acrescenta aqui uma linha por arquivo reparado")
    a = ap.parse_args()
    reparados = []
    for run_dir in a.execucoes:
        for arquivo in faltantes(run_dir):
            registrar_hash(run_dir, arquivo)
            reparados.append(arquivo)
            print(f"hash acrescentado: {arquivo}")
    if a.registro and reparados:
        with open(a.registro, "a", encoding="utf-8") as fh:
            quando = time.strftime("%Y-%m-%dT%H:%M:%S%z")
            for arquivo in reparados:
                fh.write(f"{quando}  {arquivo}\n")
    print(f"{len(reparados)} arquivo(s) reparado(s) em {len(a.execucoes)} execução(ões)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
