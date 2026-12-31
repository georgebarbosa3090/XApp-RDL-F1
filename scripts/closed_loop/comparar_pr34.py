#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""S6 27008 e 27018 com o simulador original e com o corrigido (docs/preregistros/34).

    python scripts/closed_loop/comparar_pr34.py --originais <pasta com as pr27_* e pr32_*> --novas <pasta com as pr34*> [--json saida.json]

Três versões de cada execução: publicada (notebook), controle (servidor, simulador original) e corrigida. Satisfação do
pré-registro 17. "Parado": UE com 1 s seguido ou mais sem dados (``preambulo_ues.py``). "Igual": mesma vazão, célula e
atraso por UE a cada 0,1 s, pelo sha256 de ``raw/rdl_kpi_por_ue.csv``.
"""
import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.closed_loop import comparar_n1_bracos as n1
from scripts.closed_loop import preambulo_ues as pu

REGRAS, SEMENTES = ("B2", "B3F", "B3FR", "B3FRD"), (27008, 27018)
DEFEITO = {("B3F", 27008), ("B3FR", 27018)}


def medir(run: Path):
    if not run.is_dir():
        return None
    cen = json.loads((run / "raw/cenario_resolvido.json").read_text(encoding="utf-8"))
    kpi = run / "raw/rdl_kpi_por_ue.csv"
    with kpi.open(encoding="utf-8") as fh:
        linhas = list(csv.DictReader(fh))
    ue, ho = pu.ler(run)
    fim = max(t for t, _ in ue)
    ultimo = {u: max((t for t in range(fim) if ue.get((t, u), (0, 0.0))[1] > 0), default=0) for u in {k[1] for k in ue}}
    return {"execucao": run.name, "satisfacao": n1.servico(linhas, n1.ue_profiles(cen), 2.0, float(cen["simTime"]))["satisfacao"],
            "previstos": sorted(pu.prever(ue, ho)[0]), "parados": sorted(pu.parados(ue)),
            "sem_dados_ate_o_fim": sorted(u for u, t in ultimo.items() if fim - t > pu.MINIMO),
            "handovers": sum(map(len, ho.values())), "entradas_comuns": pu.prever(ue, ho)[2],
            "sha256_kpi": hashlib.sha256(kpi.read_bytes()).hexdigest()}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--originais", type=Path, required=True)
    ap.add_argument("--novas", type=Path, required=True)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    saida = []
    for s in SEMENTES:
        for r in REGRAS:
            pre = "pr27" if r in ("B2", "B3F") else "pr32"
            x = {"regra": r, "semente": s, "publicada": medir(a.originais / f"{pre}_S6_{r}_seed{s}"),
                 "controle": medir(a.novas / f"pr34o_S6_{r}_seed{s}"), "corrigida": medir(a.novas / f"pr34c_S6_{r}_seed{s}")}
            saida.append(x)
            print(f"{s} {r:5s}", " | ".join(f"{v}: " + ("não rodou" if x[v] is None else
                  f"{x[v]['satisfacao']:.4f}, {len(x[v]['parados'])} parados, {len(x[v]['sem_dados_ate_o_fim'])} sem dados no fim, "
                  f"{x[v]['handovers']} handovers, {x[v]['entradas_comuns']} entradas, kpi {x[v]['sha256_kpi'][:8]}")
                  for v in ("publicada", "controle", "corrigida")))
    if a.json:
        a.json.write_text(json.dumps(saida, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
