#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""O ganho que a medida de feixe promete aparece no SINR? Exploração do pré-registro 35 (docs/07, achado 128).

    python scripts/closed_loop/conferir_ganho_do_feixe.py <pasta com as execuções pr35t e pr35f>

Compara os dois braços na mesma semente, UE, célula e instante, do segundo 2 ao fim, com SINR medido nos dois.
"""

import gzip
import json
import sys
from pathlib import Path
from statistics import mean, median

SEMENTES, INICIO_MS, FAIXAS = range(35001, 35006), 2000, ((0, 3), (3, 12), (12, 999))


def medidas(run: Path):
    """(instante em ms, IMSI) -> (célula, feixe em uso, {feixe: RSRP de L1}, SINR). SINR 0 é falta de medida (achado 126)."""
    out = {}
    with gzip.open(run / "ric/kpm-probe_events.jsonl.gz", "rt", encoding="utf-8") as fh:
        for linha in fh:
            if "RF.serving.BeamIndex" not in linha:
                continue
            e = json.loads(linha)
            if e["event"] != "kpm" or e["t_raw"] <= INICIO_MS:
                continue
            for u in e["ues"]:
                if "RF.serving.BeamIndex" in u and u.get("RF.serving.RSSINR"):
                    feixes = {int(k.rsplit(".", 1)[1]): v for k, v in u.items() if k.startswith("RF.L1RSRP.beam.")}
                    out[e["t_raw"], u["ue_id"]] = (e["meid"], u["RF.serving.BeamIndex"], feixes, u["RF.serving.RSSINR"])
    return out


def compara(troca, fixo):
    """Diferença de SINR (troca menos fixo) com o mesmo feixe, e (ganho prometido, ganho obtido) com feixes diferentes."""
    iguais, diferentes = [], []
    for k in troca.keys() & fixo.keys():
        (cel_t, feixe_t, l1_t, sinr_t), (cel_f, feixe_f, l1_f, sinr_f) = troca[k], fixo[k]
        if cel_t != cel_f:
            continue
        if feixe_t == feixe_f:
            iguais.append(sinr_t - sinr_f)
        else:
            diferentes.append((l1_t[feixe_t] - l1_f[feixe_f], sinr_t - sinr_f))
    return iguais, diferentes


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    iguais, diferentes, atraso = [], [], []
    for s in SEMENTES:
        t, f = (medidas(Path(sys.argv[1]) / f"pr35{b}_S6Gx06_N12_seed{s}") for b in "tf")
        i, d = compara(t, f)
        iguais += i
        diferentes += d
        atraso += [(max(l1.values()) - l1[feixe], sinr) for _, feixe, l1, sinr in f.values()]
    out = {"mesmo_feixe": {"n": len(iguais), "sinr_db": round(mean(iguais), 2)},
           "feixe_diferente": {"n": len(diferentes), "prometido_db": round(mean(p for p, _ in diferentes), 2),
                               "obtido_db": round(mean(o for _, o in diferentes), 2), "obtido_positivo": sum(o > 0 for _, o in diferentes)},
           "braco_fixo_por_atraso_do_feixe_em_uso": [
               {"db_atras_do_melhor": [a, b], "n": len(v), "sinr_mediano_db": round(median(v), 1)}
               for a, b in FAIXAS if (v := [x for p, x in atraso if a <= p < b])]}
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
