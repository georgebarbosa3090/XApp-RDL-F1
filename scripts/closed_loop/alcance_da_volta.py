#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Quantas perdas de célula gravadas a correção da volta alcança, sem simular (achado 119, docs/02 §4.4).

    python scripts/closed_loop/alcance_da_volta.py [--braco B3FRD] [--json saida.json] <execução> ...

Refaz as decisões com ``--braco``. Para cada perda (``perdas_celula``), procura nos 2,2 s anteriores a volta que o braço
aceitaria e a execução não aceitou. "sim": a célula chegaria à potência da vizinha mais forte em até 1 s do corte. "não": não
chegaria. "indefinido": antes do corte, a potência refeita já não era a gravada, e a comparação não vale.
É estimativa: depois da primeira decisão diferente, a rede e os pedidos seriam outros. Só serve para registros do ``B3FR``:
o segundo passo da volta só é pedido depois que o primeiro chega à rede. Precisa do DBaaS.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.closed_loop import perdas_celula as pc
from scripts.closed_loop.recusas_da_volta import ANTES_DA_PERDA, potencias

CURTA_S = 1.0                                                 # voltas de até 1 s nunca perderam a célula (docs/07 §4.1)


def alcance(janelas, escolhidos):
    """Por perda: instante do corte, tempo até a volta que o braço aceitaria e se ela viria em até 1 s."""
    out, pots, refeita, vigor = [], [potencias(w) for w in janelas], [], {}
    for w, ids, pot in zip(janelas, escolhidos, pots):        # potência em vigor em cada janela, pelas decisões refeitas
        refeita.append({c: vigor.get(c, p) for c, p in pot.items()})
        vigor.update({p["gnb"]: p["value"] for p in w["proposals"] if p["id"] in ids and p["parameter"] == "TX_POWER"})
    for t, g, n in pc.analisa(janelas)[0]:
        i = next(k for k, w in enumerate(janelas) if w["t"] == t)
        trecho = range(max(1, i - ANTES_DA_PERDA), i)
        cortes = [k for k in trecho if pots[k][g] < pots[k - 1][g]]
        corte = cortes[0] if cortes else None
        volta = None
        for k in range(corte if corte is not None else i, i):
            alvo = max(p for c, p in pots[k].items() if c != g)
            if any(p["id"] in escolhidos[k] and p["gnb"] == g and p["parameter"] == "TX_POWER" and p["value"] >= alvo
                   for p in janelas[k]["proposals"]):
                volta = k
                break
        em = None if volta is None else round(janelas[volta]["t"] - janelas[corte - 1]["t"], 1)
        out.append({"t_s": t, "celula": g, "ues": n, "corte_s": None if corte is None else janelas[corte - 1]["t"],
                    "volta_em_s": em, "alcancada": "indefinido" if corte is None or refeita[corte - 1][g] != pots[corte - 1][g]
                    else "sim" if em is not None and em <= CURTA_S + 1e-9 else "não"})
    return out


def main() -> None:
    from scripts.closed_loop.refazer_b3l import refaz
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--braco", default="B3FRD")
    ap.add_argument("--json")
    a = ap.parse_args()
    linhas = []
    for run in sorted(set(a.execucoes)):
        janelas, novo = refaz(Path(run), None, a.braco)
        linhas += [{"execucao": Path(run).name, **p} for p in alcance(janelas, [set(x[0]) for x in novo])]
    out = {"braco": a.braco, "perdas": len(linhas), **{r: sum(x["alcancada"] == r for x in linhas) for r in ("sim", "não", "indefinido")},
           "por_perda": linhas}
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
