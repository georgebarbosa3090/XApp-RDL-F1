#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto RDL. Licença: Apache-2.0 (ver LICENSE).
"""
Prevê quais UEs ficam sem dados pelo defeito dos números de acesso do 5G-LENA v5.1 e compara com os que pararam.

O defeito (docs/preregistros/32_ate_30_sementes.md, nota de 2026-12-31): no HANDOVER, a célula de destino reserva para o UE
um número de 52 a 63 e não apaga a reserva quando o handover termina. O contador das entradas comuns é um só na rede e
passa por esses números, embora devesse parar em 51. Quem entra com um número reservado recebe a identidade do UE antigo.

A previsão usa só os HANDOVERs aceitos (logs/stdout.log) e as trocas de célula (raw/rdl_kpi_por_ue.csv); não usa a vazão.
"Parado" é o UE com 1 s seguido ou mais de vazão zero depois dos 2 s. A ordem das entradas é conhecida a cada 0,1 s.

    python scripts/closed_loop/preambulo_ues.py <pasta da execução>... [--json saida.json]
"""
import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path

HO = re.compile(r"t=([\d.]+)s célula \d+ HANDOVER .*?-> ACK \(UE IMSI (\d+) RNTI \d+: célula \d+ -> (\d+)")
RESERVADOS, REUSO_S, MINIMO = range(52, 64), 0.4, 10     # 10 amostras de 0,1 s


def ler(run: Path):
    ue, ho = {}, defaultdict(list)
    with (run / "raw/rdl_kpi_por_ue.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            ue[round(10 * float(r["t_end_s"])), int(r["imsi"])] = (int(r["cell_id"]), float(r["throughput_mbps"]))
    for m in HO.finditer((run / "logs/stdout.log").read_text(encoding="utf-8", errors="replace")):
        ho[int(m[2])].append((float(m[1]), int(m[3])))
    return ue, ho


def prever(ue, ho, desvio=0):
    """UEs que perdem a identidade e UEs que entram com ela, com o instante, e quantas entradas comuns houve. ``desvio``:
    erro suposto na contagem, porque a ordem dentro de 0,1 s não é conhecida."""
    fim, entradas = max(t for t, _ in ue), []
    for u in {k[1] for k in ue}:
        antes = None
        for t in range(1, fim):
            c = ue.get((t, u), (0,))[0]
            if c and c != antes:
                veio = antes is not None and any(x[1] == c and 0 <= t / 10 - x[0] <= 0.35 for x in ho.get(u, []))
                entradas.append((t, not veio, u, c))
            antes = c
    contador, reservas, vitimas, novos = 0, defaultdict(dict), {}, {}
    for t, comum, u, c in sorted(entradas):
        for celula, m in reservas.items():               # quem sai da célula libera a reserva
            for p in [p for p, x in m.items() if x[0] == u and celula != c]:
                del m[p]
        m = reservas[c]
        if comum:
            dono = m.pop((contador + desvio) % 255, None)
            contador += 1
            if dono and dono[0] != u:
                vitimas[dono[0]] = novos[u] = t / 10
        else:
            livre = [p for p in RESERVADOS if p not in m or (t - m[p][1]) / 10 > REUSO_S]
            if livre:
                m[livre[0]] = (u, t)
    return vitimas, novos, contador


def parados(ue):
    fim, out = max(t for t, _ in ue), {}
    for u in {k[1] for k in ue}:
        n = pior = 0
        for t in range(21, fim):
            n = n + 1 if ue.get((t, u), (0, 0.0))[1] == 0 else 0
            if n > pior:
                pior, inicio = n, (t - n) / 10
        if pior >= MINIMO:
            out[u] = inicio
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+", type=Path)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    linhas = {}
    for run in a.execucoes:
        ue, ho = ler(run)
        prev, _, n = prever(ue, ho)
        par = parados(ue)
        linhas[run.name] = {"handovers": sum(map(len, ho.values())), "entradas_comuns": n,
                            "previstos": {str(u): t for u, t in sorted(prev.items())},
                            "parados": {str(u): t for u, t in sorted(par.items())}}
        if prev or par:
            print(run.name, "| previstos", sorted(prev), "| parados", sorted(par))
    soma = {k: sum(len(f(set(x["previstos"]), set(x["parados"]))) for x in linhas.values()) for k, f in
            (("previstos_e_parados", set.__and__), ("so_previstos", set.__sub__), ("so_parados", lambda p, q: q - p))}
    print(len(linhas), "execuções;", soma)
    if a.json:
        a.json.write_text(json.dumps({"soma": soma, "execucoes": linhas}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
