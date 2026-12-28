#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""UEs conectados que o KPM informa com vazão zero enquanto recebem dados (achado 122).

    python scripts/closed_loop/kpm_zerado.py [--json saida.json] <execução> ...

Um trecho conta quando o UE aparece conectado e com vazão 0 em ``MINIMO`` janelas seguidas ou mais, depois de 1,2 s, e a
medida fim a fim (``raw/rdl_kpi_por_ue.csv``) mostra dados no mesmo período. "Depois de desconectar": o UE esteve
desconectado em alguma das 4 janelas anteriores. A mesma execução em mais de uma pasta conta uma vez.
"""

import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path
from statistics import mean

NOME = re.compile(r"^(.+?)_(S\d+[A-E]?)(?:x\d+)?_(\w+?)_(?:bw\d+_)?seed(\d+)$")
INICIO_S, MINIMO, RECEBE_MBPS = 1.2, 5, 0.02


def le(run):
    """Janelas (t, {UE: (conectado, vazão no KPM)}) e vazão fim a fim {UE: {t: Mb/s}}."""
    janelas = []
    with (Path(run) / "raw/closed_loop_log.jsonl").open(encoding="utf-8") as f:
        for w in map(json.loads, f):
            if w.get("type") == "window" and w.get("kpm"):
                janelas.append((w["t"], {int(u["ue"]): (u["connected"], u["thp_mbps"]) for u in w["kpm"]["ues"]}))
    real = defaultdict(dict)
    with (Path(run) / "raw/rdl_kpi_por_ue.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            real[int(r["imsi"])][float(r["t_end_s"])] = float(r["throughput_mbps"])
    return janelas, real


def trechos(janelas, real):
    """[(UE, janelas zeradas, depois de desconectar)] e o total de medidas de UE conectado."""
    ini = next((k for k, (t, _) in enumerate(janelas) if t >= INICIO_S), len(janelas))
    achados, total = [], 0
    for ue in sorted({u for _, ues in janelas for u in ues}):
        s = [ues.get(ue) for _, ues in janelas]
        zero = [bool(x and x[0] and x[1] == 0) for x in s]
        total += sum(1 for x in s[ini:] if x and x[0])
        k = ini
        while k < len(s):
            j = k
            while j < len(s) and zero[j]:
                j += 1
            if j - k >= MINIMO:
                v = [x for t, x in real.get(ue, {}).items() if janelas[k][0] - 0.01 < t <= janelas[j - 1][0] + 0.01]
                if v and mean(v) > RECEBE_MBPS:
                    achados.append((ue, j - k, any(x and not x[0] for x in s[max(0, k - 4):k])))
            k = max(j, k + 1)
    return achados, total


def resume(execucoes):
    """{(cenário, braço): lista de (achados, total)} -> tabela por cenário e braço."""
    out = {}
    for (cenario, braco), v in sorted(execucoes.items()):
        out[f"{cenario} {braco}"] = {
            "execucoes": len(v), "atingidas": sum(bool(a) for a, _ in v),
            "ues_por_execucao": round(mean(len({x[0] for x in a}) for a, _ in v), 1),
            "medidas_zeradas_pct": round(100 * mean(sum(x[1] for x in a) / max(1, n) for a, n in v), 1)}
    todos = [x for v in execucoes.values() for a, _ in v for x in a]
    return {"execucoes": sum(map(len, execucoes.values())), "trechos": len(todos),
            "trechos_depois_de_desconectar": sum(x[2] for x in todos), "por_cenario": out}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("execucoes", nargs="+")
    p.add_argument("--json")
    a = p.parse_args()
    vistos, por = set(), defaultdict(list)
    for run in map(Path, a.execucoes):
        m = NOME.match(run.name)
        if not m or run.name in vistos or not all((run / "raw" / f).is_file() for f in ("closed_loop_log.jsonl", "rdl_kpi_por_ue.csv")):
            continue
        janelas, real = le(run)
        if len(janelas) >= 10:
            vistos.add(run.name)
            por[m[2], m[3]].append(trechos(janelas, real))
    texto = json.dumps(resume(por), ensure_ascii=False, indent=1)
    if a.json:
        Path(a.json).write_text(texto + "\n", encoding="utf-8")
    print(texto)


if __name__ == "__main__":
    main()
