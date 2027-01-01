#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Resume o teste do canal sem o RIC (docs/07, achado 128; docs/08 §4.4).

    python comparar.py <pasta com as saídas do rodar.sh>

Braços: par (canal parado), atr (só o atributo do ns-3), nov (patch 0014); _f sem troca de feixe, _t com a regra da
Beamformer dentro do simulador; F_ é o S6F. Ganhos em dB sobre um elemento da antena. Amostras a partir do segundo 2.
"""

import csv
import json
import sys
from pathlib import Path
from statistics import mean, median

INICIO_S = 2.0


def ler(pasta: Path):
    with open(pasta / "sonda.csv", encoding="utf-8") as fh:
        linhas = [{k: float(v) if v else None for k, v in r.items()} for r in csv.DictReader(fh)]
    return [r for r in linhas if r["t"] > INICIO_S]


def resumo(linhas):
    """O feixe que a medida aponta é o melhor no canal? Separado por visada direta."""
    if not linhas:
        return None
    out = {"n": len(linhas), "canal_refeito_pelo_ue_pct": round(100 * mean(r["rev"] for r in linhas), 1)}
    for nome, los in (("com_visada", 1), ("sem_visada", 0)):
        v = [r for r in linhas if r["los"] == los]
        if not v:
            continue
        out[nome] = {"n": len(v), "ganho_prometido_db": round(mean(r["prom_uso"] for r in v), 2),
                     "ganho_no_canal_db": round(mean(r["real_uso"] for r in v), 2)}
        if v[0]["feixe"] >= 0:
            perda = [r["real_max"] - r["real_med"] for r in v]
            out[nome] |= {"feixe_medido_e_o_melhor_pct": round(100 * mean(r["med"] == r["melhor"] for r in v), 1),
                          "perda_media_db": round(mean(perda), 2), "perda_mediana_db": round(median(perda), 2)}
    return out


def diferencas(troca, fixo):
    """(ganho prometido, ganho no canal, SINR, visada), troca menos fixo: mesmo UE, célula e instante, feixes diferentes."""
    ref = {(r["t"], r["imsi"]): r for r in fixo}
    return [(a["prom_uso"] - b["prom_uso"], a["real_uso"] - b["real_uso"], a["sinr"] - b["sinr"], a["los"])
            for a in troca if (b := ref.get((a["t"], a["imsi"]))) and a["cell"] == b["cell"] and a["feixe"] != b["feixe"]
            and a["sinr"] is not None and b["sinr"] is not None]


def medias(v):
    return {"n": len(v), "prometido_db": round(mean(x[0] for x in v), 2), "no_canal_db": round(mean(x[1] for x in v), 2),
            "sinr_db": round(mean(x[2] for x in v), 2), "sinr_maior_pct": round(100 * mean(x[2] > 0 for x in v), 1)} if v else None


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    dados = {}
    for pasta in sorted(Path(sys.argv[1]).iterdir()):
        braco, _, semente = pasta.name.rpartition("_")
        if braco and semente.isdigit():
            dados.setdefault(braco, {})[int(semente)] = ler(pasta)
    out = {b: resumo([r for s in d.values() for r in s]) for b, d in dados.items()}
    for canal in ("par", "nov"):
        t, f = dados.get(f"{canal}_t", {}), dados.get(f"{canal}_f", {})
        por_semente = {s: diferencas(t[s], f[s]) for s in sorted(t.keys() & f.keys())}
        v = [x for d in por_semente.values() for x in d]
        out[f"troca_menos_fixo_{canal}"] = {
            "todas": medias(v), "com_visada": medias([x for x in v if x[3]]), "sem_visada": medias([x for x in v if not x[3]]),
            "sinr_db_por_semente": {s: round(mean(x[2] for x in d), 2) if d else None for s, d in por_semente.items()}}
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
