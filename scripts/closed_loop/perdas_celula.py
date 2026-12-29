#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Células que perdem todos os UEs sem HANDOVER, a queda de potência que vem antes e o efeito na vazão (achado 119).

    python scripts/closed_loop/perdas_celula.py [--json saida.json] <execução> ...

Perdas e quedas saem do ``raw/closed_loop_log.jsonl``. Perda: a célula tinha UEs numa janela e nenhum na seguinte, sem HANDOVER enviado
no último segundo. Queda: a potência em vigor cai ``QUEDA_DB`` ou mais entre duas janelas, com UEs na célula; o tempo de
volta vai até a potência de antes. Quedas com HANDOVER ou com o fim da execução nos 2,8 s seguintes ficam fora. A vazão
compara cada execução da RDL com a do B2 da mesma campanha e semente, antes e depois da primeira perda ou HANDOVER. Ela
sai do ``raw/rdl_kpi_por_ue.csv``, medida fim a fim: depois de uma perda, o KPM dá vazão zero a UEs que recebem dados
(achado 122).
"""

import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path
from statistics import mean

NOME = re.compile(r"^(.+?)_(S\d+[B-E]?)(?:x\d\d)?_(\w+)_seed(\d+)$")
QUEDA_DB, HORIZONTE, INICIO_S, FOLGA_S = 6.0, 14, 1.2, 0.4
FAIXAS = ((1.0, "até 1,0 s"), (1.8, "1,2 a 1,8 s"), (float("inf"), "2,0 s ou mais"))


def le(run):
    linhas = (Path(run) / "raw/closed_loop_log.jsonl").read_text(encoding="utf-8").splitlines()
    janelas = [w for w in map(json.loads, linhas) if w["type"] == "window"]
    por_ue = Path(run) / "raw/rdl_kpi_por_ue.csv"
    if por_ue.is_file() and len(janelas) > 1:
        soma = defaultdict(float)
        with por_ue.open(encoding="utf-8") as f:
            for r in csv.DictReader(f):
                soma[float(r["t_end_s"])] += float(r["throughput_mbps"])
        passo = janelas[1]["t"] - janelas[0]["t"]
        for w in janelas:
            v = [x for t, x in soma.items() if w["t"] - passo + 1e-6 < t <= w["t"] + 1e-6]
            w["entregue_mbps"] = mean(v) if v else None
    return janelas


def analisa(janelas):
    """Perdas [(t, célula, UEs)], quedas [(tempo de volta em s, perdeu)] e instante da primeira perda ou HANDOVER."""
    passo = janelas[1]["t"] - janelas[0]["t"]
    pot = [{c["gnb"]: c.get("tx_power_dbm") for c in w["kpm"]["cells"]} for w in janelas]
    ues = [{c["gnb"]: c["n_ues"] for c in w["kpm"]["cells"]} for w in janelas]
    ho = [any(a["parameter"] == "HANDOVER" for a in w["actions"]) for w in janelas]
    recente = round(1.0 / passo)
    perdas = [(janelas[i]["t"], g, ues[i - 1][g]) for i in range(1, len(janelas)) if not any(ho[max(0, i - 1 - recente):i])
              for g in ues[i] if ues[i - 1].get(g, 0) > 0 and ues[i][g] == 0]
    quedas = []
    for i in range(1, len(janelas) - HORIZONTE + 1):
        for g, p in pot[i].items():
            antes = pot[i - 1].get(g)
            if p is None or antes is None or antes - p < QUEDA_DB or not ues[i][g] or any(ho[max(0, i - 3):i + HORIZONTE]):
                continue
            volta = next((j for j in range(i, len(janelas)) if (pot[j][g] or 0.0) >= antes), len(janelas))
            quedas.append((round((volta - i) * passo, 1), any(ues[k][g] == 0 for k in range(i, i + HORIZONTE))))
    trocas = [t for t, _, _ in perdas] + [w["t"] for w, h in zip(janelas, ho) if h]
    return perdas, quedas, min(trocas, default=None)


def faixa(volta):
    return next(nome for limite, nome in FAIXAS if volta <= limite + 1e-9)


def vazao(janelas, inicio, fim):
    v = [w["entregue_mbps"] for w in janelas if inicio <= w["t"] < fim and w.get("entregue_mbps") is not None]
    return mean(v) if v else None


def resume(execucoes):
    """``execucoes``: {(campanha, cenário, braço, semente): janelas}."""
    bracos = defaultdict(lambda: {"execucoes": 0, "com_perda": 0, "perdas": 0, "quedas": defaultdict(lambda: [0, 0])})
    pares = defaultdict(list)
    for (camp, cen, braco, semente), janelas in sorted(execucoes.items()):
        perdas, quedas, troca = analisa(janelas)
        b = bracos[f"{cen} {braco}"]
        b["execucoes"], b["com_perda"], b["perdas"] = b["execucoes"] + 1, b["com_perda"] + bool(perdas), b["perdas"] + len(perdas)
        for volta, perdeu in quedas:
            b["quedas"][faixa(volta)][0] += 1
            b["quedas"][faixa(volta)][1] += perdeu
        b2 = execucoes.get((camp, cen, "B2", semente))
        if braco.startswith("B3") and b2 and troca is not None:
            fim = min(janelas[-1]["t"], b2[-1]["t"])
            v = [vazao(x, a, z) for a, z in ((INICIO_S, troca), (troca + FOLGA_S, fim)) for x in (janelas, b2)]
            if None not in v:
                pares[cen].append(v)
    todas = defaultdict(lambda: [0, 0])
    for b in bracos.values():
        for f, (n, p) in b["quedas"].items():
            todas[f] = [todas[f][0] + n, todas[f][1] + p]
    nomes = ("rdl_antes", "b2_antes", "rdl_depois", "b2_depois")
    return {"bracos": {k: {**b, "quedas": dict(b["quedas"])} for k, b in bracos.items()}, "quedas_e_perdas": dict(todas),
            "vazao_mbps": {c: {"pares": len(v), **{n: round(mean(x[i] for x in v), 2) for i, n in enumerate(nomes)}}
                           for c, v in pares.items()}}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    dados, curtas = {}, []
    for run in sorted(set(a.execucoes)):
        m, janelas = NOME.match(Path(run).name), le(run)
        if len(janelas) <= HORIZONTE:
            curtas.append(Path(run).name)
            continue
        dados[(m[1], m[2], m[3], m[4])] = janelas
    out = {**resume(dados), "fora_por_curtas": curtas}
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
