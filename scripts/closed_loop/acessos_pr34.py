"""Avalia a prova direta do pré-registro 34 (emenda 4): números de acesso usados e identidades reservadas entregues a outro UE.

Uso: python scripts/closed_loop/acessos_pr34.py [--vivas <pasta com pr26_S2_B2_seed*>] [--json saida.json] [<pasta das repetições>]
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path

LIMITE = 52  # de 52 a 63, os números são do handover
UE = re.compile(
    r"\[ACESSO\] t=([\d.]+) UE IMSI (\d+) célula (\d+) número (\d+) (comum|handover)"
)
CELULA = re.compile(
    r"\[ACESSO-GNB\] t=([\d.]+) célula (\d+) número (\d+) RNTI (\d+) (reservado|novo)"
)
PASTA = re.compile(r"pr34m_(original|corrigido)_pr26_S2_B2_seed(\d+)")


def linhas(arquivo: Path) -> dict[tuple[float, int], tuple[str, ...]]:
    with arquivo.open(encoding="utf-8") as f:
        return {
            (float(r["t_end_s"]), int(r["imsi"])): tuple(r.values())
            for r in csv.DictReader(f)
        }


def diferenca(a: dict, b: dict) -> dict:
    d = [k for k in sorted(a) if a[k] != b.get(k)]
    return {
        "linhas_diferentes": len(d),
        "linhas": len(a),
        "primeira_s": d[0][0] if d else None,
    }


def acessos(saida: str) -> dict:
    """Entradas comuns e por handover, e as comuns que receberam da célula uma identidade já reservada."""
    ues = [
        (float(t), int(i), int(c), int(n), tipo)
        for t, i, c, n, tipo in UE.findall(saida)
    ]
    reservadas = {
        (int(c), int(n), float(t)): int(r)
        for t, c, n, r, tipo in CELULA.findall(saida)
        if tipo == "reservado"
    }
    comuns = [u for u in ues if u[4] == "comum"]
    tomadas = []
    for t, imsi, celula, numero, _ in comuns:
        rnti = [
            r
            for (c, n, tc), r in reservadas.items()
            if c == celula and n == numero and 0 <= tc - t < 0.01
        ]
        if rnti:
            tomadas.append(
                {
                    "t_s": t,
                    "ue": imsi,
                    "celula": celula,
                    "numero": numero,
                    "rnti": rnti[0],
                }
            )
    altas = [u for u in comuns if u[3] >= LIMITE]
    return {
        "comuns": len(comuns),
        "comuns_acima_de_51": len(altas),
        "primeira_comum_acima_de_51_s": altas[0][0] if altas else None,
        "maior_numero_comum": max(u[3] for u in comuns),
        "handovers": sum(u[4] == "handover" for u in ues),
        "numeros_de_handover": sorted({u[3] for u in ues if u[4] == "handover"}),
        "identidades_tomadas": tomadas,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "pasta", nargs="?", type=Path, default=Path("experiments/repeticoes/pr34")
    )
    p.add_argument(
        "--vivas",
        type=Path,
        help="pasta com as execuções pr26_S2_B2_seed* (ramo feat/pr26-30-sementes)",
    )
    p.add_argument("--json", type=Path)
    a = p.parse_args()
    rodadas: dict[str, dict[str, dict]] = {}
    tabelas: dict[tuple[str, str], dict] = {}
    for d in sorted(a.pasta.glob("pr34m_*")):
        if not (m := PASTA.fullmatch(d.name)):
            continue
        modulo, semente = m.groups()
        tabelas[modulo, semente] = linhas(d / "rdl_kpi_por_ue.csv")
        r = acessos((d / "stdout.log").read_text(encoding="utf-8", errors="replace"))
        if a.vivas:
            viva = linhas(a.vivas / f"pr26_S2_B2_seed{semente}/raw/rdl_kpi_por_ue.csv")
            r["contra_a_execucao_ao_vivo"] = diferenca(viva, tabelas[modulo, semente])
        rodadas.setdefault(semente, {})[modulo] = r
    for semente, r in rodadas.items():
        o, c = r["original"], r["corrigido"]
        entre = diferenca(tabelas["original", semente], tabelas["corrigido", semente])
        viva = o.get("contra_a_execucao_ao_vivo")
        r["original_x_corrigido"] = entre
        r["criterios"] = {
            "P1": None if viva is None else viva["linhas_diferentes"] == 0,
            "D1": bool(o["identidades_tomadas"]),
            "D2": c["comuns_acima_de_51"] == 0,
            "D3": bool(c["numeros_de_handover"])
            and all(LIMITE <= n <= 63 for n in c["numeros_de_handover"]),
            "D4": entre["primeira_s"] is None
            or entre["primeira_s"] > (o["primeira_comum_acima_de_51_s"] or 0),
        }
    texto = json.dumps(rodadas, indent=1, ensure_ascii=False)
    print(texto)
    if a.json:
        a.json.write_text(texto + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
