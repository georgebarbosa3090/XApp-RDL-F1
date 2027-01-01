#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""S6G com e sem a troca de feixe, com o canal e a medida de feixe corrigidos (docs/preregistros/36).

    python scripts/closed_loop/comparar_pr36.py --plano
    python scripts/closed_loop/comparar_pr36.py [--json saida.json] <execução> ...

A conta, as margens e a decisão são as do pré-registro 35 (``comparar_pr35.py``), com outras sementes e os prefixos ``pr36t``
(troca) e ``pr36f`` (fixo). Duas diferenças: a execução só vale com os patches 0014 e 0015 no NORI e o canal refeito a cada 100 ms, e o resultado informa se
os dois braços tiveram o mesmo canal e quanto do ganho prometido pela medida de feixe apareceu no SINR.
"""

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.closed_loop import conferir_ganho_do_feixe as ganho

# cópia própria da conta do 35: trocar as constantes aqui não muda a análise daquela campanha
_spec = importlib.util.spec_from_file_location("conta_pr35_para_o_36", Path(__file__).with_name("comparar_pr35.py"))
conta = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(conta)
conta.SEMENTES = range(36001, 36006)
conta.PREFIXO = {"troca": "pr36t", "fixo": "pr36f"}
conta.NOME = re.compile(r"^pr36([tf])_(S6G)x06_N12_seed(\d+)$")

CANAL_MS, MESMO_CANAL_DB, PATCHES = 100, 0.1, {"0014", "0015"}
plano, da_campanha = conta.plano, conta.da_campanha


def analisa(run: Path):
    r = conta.analisa(run)
    if not r["valida"]:
        return r
    cen = json.loads((run / "raw/cenario_resolvido.json").read_text(encoding="utf-8"))
    ms = cen["radio"].get("atualizacaoCanalMs")
    manifesto = json.loads((run / "execution_manifest.json").read_text(encoding="utf-8"))
    faltam = sorted(PATCHES - {p["file"][:4] for p in manifesto.get("nori_patches") or []})
    problemas = [f"canal refeito a cada {ms} ms, e não a cada {CANAL_MS}"] if ms != CANAL_MS else []
    problemas += [f"NORI sem os patches {', '.join(faltam)}"] if faltam else []
    return {**r, "valida": False, "problemas": problemas} if problemas else r


def mesmo_canal(troca, fixo):
    """(amostras com o mesmo canal nos dois braços, amostras comparáveis), no mesmo UE, célula e instante.

    A potência da célula soma o mesmo valor a todos os feixes. Com o mesmo canal, a diferença entre os braços é, portanto,
    igual em todos os feixes medidos nos dois."""
    iguais = total = 0
    for k in troca.keys() & fixo.keys():
        (cel_t, _, l1_t, _), (cel_f, _, l1_f, _) = troca[k], fixo[k]
        d = [l1_t[b] - l1_f[b] for b in l1_t.keys() & l1_f.keys()]
        if cel_t == cel_f and len(d) > 1:
            total += 1
            iguais += max(d) - min(d) <= MESMO_CANAL_DB
    return iguais, total


def confere_canal(medidas):
    """``medidas``: semente -> (braço troca, braço fixo), de ``conferir_ganho_do_feixe.medidas``. Informa; não decide nada."""
    out = {}
    for s, (t, f) in sorted(medidas.items()):
        iguais, total = mesmo_canal(t, f)
        _, dif = ganho.compara(t, f)
        out[s] = {"amostras": total, "mesmo_canal": round(iguais / total, 3) if total else None, "feixes_diferentes": len(dif),
                  "prometido_db": round(mean(p for p, _ in dif), 2) if dif else None,
                  "obtido_db": round(mean(o for _, o in dif), 2) if dif else None}
    return out


def decide(linhas):
    return {k.replace("H35.", "H36."): v for k, v in conta.decide(linhas).items()}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="*")
    ap.add_argument("--plano", action="store_true")
    ap.add_argument("--json")
    a = ap.parse_args()
    if a.plano:
        print("\n".join(f"{conta.PREFIXO[b]} {conta.CENARIO} {conta.RDL} {s}" for b, s in plano()))
        return
    pastas = [Path(x) for x in a.execucoes if da_campanha(Path(x).name)]
    linhas = sorted((analisa(p) for p in pastas), key=lambda r: (r["semente"], r["braco"]))
    if not linhas:
        ap.error("nenhuma execução da campanha")
    v = {(r["braco"], r["semente"]): p for p in pastas for r in linhas if r["execucao"] == p.name and r["valida"]}
    pares = {s: tuple(ganho.medidas(v[b, s]) for b in ("troca", "fixo")) for s in conta.SEMENTES if ("troca", s) in v and ("fixo", s) in v}
    out = {"commits": sorted({r["commit"] for r in linhas if r.get("commit")}), "criterio": decide(linhas), "canal": confere_canal(pares),
           "execucoes": [{k: x for k, x in r.items() if k not in ("sinr", "kpi")} for r in linhas]}
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for r in linhas:
        if not r["valida"]:
            print(f"fora da comparação: {r['execucao']}: {'; '.join(r['problemas'])}")
    if len(out["commits"]) > 1:
        print(f"ATENÇÃO: execuções de commits diferentes: {', '.join(out['commits'])}")
    print(json.dumps({k: out[k] for k in ("criterio", "canal")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
