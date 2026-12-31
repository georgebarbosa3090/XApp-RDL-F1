#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Quanto o defeito dos números de acesso do 5G-LENA (preambulo_ues.py) muda a satisfação (descritivo).

    python scripts/closed_loop/efeito_preambulo.py [--json saida.json] <execução> ...

A satisfação e o intervalo são os do pré-registro 17. Refeita de três formas, para os UEs que a
previsão aponta, tanto o que perde a identidade como o que entra com ela:
- provável: enquanto o UE fica em zero a partir da colisão, recebe a vazão média que tinha nos 2 s anteriores;
- alta: da colisão ao fim, o UE recebe pelo menos a vazão média que tinha nos 2 s anteriores;
- teto: o UE recebe toda a oferta dele da colisão ao fim. É mais do que a rede poderia dar, e por isso é um limite.
A alta e o teto são repetidos com a contagem de entradas errada em até 5 para mais ou para menos, e vale o maior. As
comparações usam o veredito do pré-registro 17 e também o pior caso, com a alta dada a uma regra só.
"""

import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, Path(__file__).resolve().parent):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import preambulo_ues as pu  # noqa: E402
from scripts.closed_loop import comparar_n1_bracos as n1  # noqa: E402

NOME = re.compile(r"(\w+)_(S\d)_(B\w+?)_seed(\d+)$")


def analisa(run: Path):
    with (run / "raw/rdl_kpi_por_ue.csv").open(encoding="utf-8") as f:
        linhas = list(csv.DictReader(f))
    m = NOME.search(run.name)
    cen = json.loads((run / "raw/cenario_resolvido.json").read_text(encoding="utf-8"))
    perfis = n1.ue_profiles(cen)
    de, ate = n1.INTERVALO_S.get(m[2], (2.0, float(cen["simTime"])))
    ues = sorted({int(r["imsi"]) for r in linhas})
    oferta = {u: n1.profile_mbps(p) for u, p in zip(ues, perfis)}
    fatia = {u: n1.FATIAS[int(p.get("sst", 1))] for u, p in zip(ues, perfis)}
    ue, ho = pu.ler(run)

    def nota(troca):
        novas = [{**r, "throughput_mbps": troca.get((round(10 * float(r["t_end_s"])), int(r["imsi"])), r["throughput_mbps"])}
                 for r in linhas]
        return n1.servico(novas, perfis, de, ate)["satisfacao"]

    def atingidos(desvio=0):
        perde, entra, _ = pu.prever(ue, ho, desvio)
        return {u: min(x[u] for x in (perde, entra) if u in x) for u in {*perde, *entra}
                if min(x[u] for x in (perde, entra) if u in x) < ate}

    def teto(at):
        return nota({(t, u): max(oferta[u], ue[t, u][1]) for u, t0 in at.items()
                     for t in range(round(10 * t0), round(10 * ate) + 1) if (t, u) in ue})

    def media_antes(u, t0):
        return mean(ue[t, u][1] for t in range(max(1, round(10 * t0) - 20), round(10 * t0)))

    def alta(at):
        return nota({(t, u): max(media_antes(u, t0), ue[t, u][1]) for u, t0 in at.items()
                     for t in range(round(10 * t0), round(10 * ate) + 1) if (t, u) in ue})

    at, provavel, pausa = atingidos(), {}, {}
    for u, t0 in at.items():
        antes, t0 = media_antes(u, t0), round(10 * t0)
        ini = next((t for t in range(t0, t0 + 6) if ue.get((t, u), (0, 1))[1] == 0), None)
        fim = ini
        while fim is not None and fim <= round(10 * ate) and ue.get((fim, u), (0, 1))[1] == 0:
            provavel[fim, u] = antes
            fim += 1
        pausa[u] = 0 if ini is None else (fim - ini) / 10
    listas = [atingidos(d) for d in range(-5, 6)]
    return {"execucao": run.name, "campanha": m[1], "cenario": m[2], "braco": m[3], "semente": int(m[4]), "satisfacao": nota({}),
            "provavel": nota(provavel), "alta": max(map(alta, listas)), "teto": max(map(teto, listas)),
            "atingidos": [{"ue": u, "fatia": fatia[u], "t_s": t, "sem_dados_s": pausa[u]} for u, t in sorted(at.items())]}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+", type=Path)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    L = [analisa(r) for r in a.execucoes]
    por, comp = defaultdict(dict), {}
    for x in L:
        por[x["campanha"] + " " + x["cenario"], x["braco"]][x["semente"]] = x
    for (camp, rdl) in [k for k in por if k[1] in ("B3", "B3F")]:
        for (c, outro) in [k for k in por if k[0] == camp and k[1] != rdl]:
            s = sorted(set(por[camp, rdl]) & set(por[c, outro]))

            def dif(kr, ko):
                d = [round(por[camp, rdl][i][kr] - por[c, outro][i][ko], 4) for i in s]  # noqa: B023
                return {"diferencas": d, "media": round(mean(d), 4), "veredito": n1.veredito_satisfacao(d)}
            comp[f"{camp}: {rdl} menos {outro}"] = {
                "publicada": dif("satisfacao", "satisfacao"), "provavel": dif("provavel", "provavel"), "alta": dif("alta", "alta"), "teto": dif("teto", "teto"),
                f"alta só no {rdl}": dif("alta", "satisfacao"), f"alta só no {outro}": dif("satisfacao", "alta")}
    for (camp, b), v in sorted(por.items()):
        v = v.values()
        print(camp, b, len(v), *(f"{k} {mean(x[k] for x in v):.4f}" for k in ("satisfacao", "provavel", "alta", "teto")), "maior aumento", *(f"{k} {max(x[k] - x['satisfacao'] for x in v):.4f}" for k in ("provavel", "alta", "teto")))
    for k, v in comp.items():
        print(k, {q: (z["media"], z["veredito"]) for q, z in v.items()})
    if a.json:
        a.json.write_text(json.dumps({"execucoes": L, "comparacoes": comp}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
