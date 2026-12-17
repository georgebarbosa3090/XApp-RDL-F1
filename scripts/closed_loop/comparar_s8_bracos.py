#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""S8 com três braços e três cargas, mais a S8D (emenda 1), no NORI v3.00 (docs/preregistros/15): medidas e critério fixados antes das execuções.

    python scripts/closed_loop/comparar_s8_bracos.py [--json saida.json] <execução> ...

Medida principal, do segundo 2 ao fim: satisfação ponderada = 0,6 × URLLC + 0,4 × eMBB, com a satisfação de cada fatia =
vazão / oferta, no máximo 1, por segundo. A vazão vem de ``raw/rdl_kpi_por_ue.csv``; a oferta e a fatia de cada UE, de
``raw/cenario_resolvido.json`` (o k-ésimo IMSI é o k-ésimo UE do cenário).

Um braço é melhor que o outro numa carga se a diferença tem o mesmo sinal nas cinco sementes e a média dela passa de 0,02.
"""

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.closed_loop.comparar_s8 import INICIO_S, eventos  # noqa: E402
from src.closed_loop.ric_xapps import profile_mbps, ue_profiles  # noqa: E402

PESO_URLLC, MARGEM, SEMENTES = 0.6, 0.02, 5
BRACOS, CARGAS, COMPLEMENTO = ("B3", "N12R", "N12"), ("S8", "S8B", "S8C"), "S8D"
FONTE_N2 = {"N12": "MAPPO", "N12R": "REGRA_KPM"}


def analisa(run: Path):
    perfis = ue_profiles(json.loads((run / "raw/cenario_resolvido.json").read_text(encoding="utf-8")))
    oferta = {"embb": 0.0, "urllc": 0.0}
    fatia = {}
    for imsi, p in enumerate(perfis, start=1):
        fatia[imsi] = "embb" if int(p.get("sst", 1)) == 1 else "urllc"
        oferta[fatia[imsi]] += profile_mbps(p)
    por_s = defaultdict(lambda: defaultdict(list))                       # segundo -> (fatia, instante) -> vazões dos UEs
    for r in csv.DictReader((run / "raw/rdl_kpi_por_ue.csv").open(encoding="utf-8")):
        t = float(r["t_end_s"])
        if t > INICIO_S:
            por_s[int(t - 1e-6)][fatia[int(r["imsi"])], t].append(float(r["throughput_mbps"]))
    vazao = {f: [mean(sum(v) for (g, _), v in por_s[s].items() if g == f) for s in sorted(por_s)] for f in oferta}
    sat = {f: [min(1.0, v / oferta[f]) for v in vazao[f]] for f in oferta}
    nota = [PESO_URLLC * u + (1 - PESO_URLLC) * e for u, e in zip(sat["urllc"], sat["embb"])]
    ev = eventos(run)
    n2 = next((e.get("rdl_n2") for e in ev if e["event"] == "window_run_start"), None) or {}
    enviados = [e for e in ev if e["event"] == "control_request"]
    aceitos = {e["t_ms"] for e in ev if e["event"] == "control_outcome" and e["outcome"] == "ACK"}
    fontes, motivos = Counter(), Counter()
    teto, em_vigor = Counter(), None
    por_janela = {e["t_ms"]: e["value"] for e in enviados if e["t_ms"] in aceitos}
    for w in (e for e in ev if e["event"] == "window_decision"):
        for r in w["decision"].get("resolutions") or []:
            if r["conflict_type"] == "DIRECT":
                fontes[r.get("source") or "H_RDL"] += 1
                if r.get("level") == "N2" and r.get("fallback_reason"):
                    motivos[r["fallback_reason"]] += 1
        em_vigor = por_janela.get(w["t_ms"], em_vigor)
        if em_vigor is not None and w["t_ms"] >= 1000 * INICIO_S:
            teto[f"{em_vigor:g}"] += 1
    m = re.search(r"_(S8[BCDE]?)(?:x\d\d)?_(\w+)_seed(\d+)$", run.name)
    if m is None:
        raise SystemExit(f"{run.name}: nome de execução inesperado")
    conf = json.loads((run / "ric/conferencia.json").read_text(encoding="utf-8"))
    return {"execucao": run.name, "carga": m[1], "braco": m[2], "semente": int(m[3]), "valida": conf["valida"],
            "familia_a": n2.get("family_a"), "modelo": (n2.get("policy_loaded_sha256") or "")[:8] or None,
            "satisfacao_ponderada": round(mean(nota), 4),
            **{f"{f}_mbps": round(mean(vazao[f]), 2) for f in oferta}, "total_mbps": round(sum(mean(v) for v in vazao.values()), 2),
            **{f"{f}_atendida": round(mean(sat[f]), 4) for f in oferta},
            "segundos_por_teto": dict(teto), "controles": len(enviados), "disputas_por_fonte": dict(fontes),
            "voltas_a_rdl_n1": dict(motivos)}


def compara(linhas, x, y, carga):
    """Diferença pareada por semente, x − y. Sem as cinco sementes válidas nos dois braços, não há veredito."""
    nota = {(r["braco"], r["semente"]): r["satisfacao_ponderada"] for r in linhas if r["carga"] == carga and r["valida"]}
    sementes = sorted(s for b, s in nota if b == x and (y, s) in nota)
    d = [nota[x, s] - nota[y, s] for s in sementes]
    if len(d) < SEMENTES:
        veredito = "incompleto"
    elif abs(mean(d)) > MARGEM and (min(d) > 0 or max(d) < 0):
        veredito = "melhor" if mean(d) > 0 else "pior"
    else:
        veredito = "igual"
    return {"diferencas": {str(s): round(v, 4) for s, v in zip(sementes, d)}, "media": round(mean(d), 4) if d else None,
            "veredito": veredito}


def decide(linhas):
    """A tabela do pré-registro sobre as três cargas e, quando ela já rodou, a S8D; sem a S8D, a conclusão é provisória."""
    tem_s8d = any(r["carga"] == COMPLEMENTO for r in linhas)
    cargas = (*CARGAS, COMPLEMENTO) if tem_s8d else CARGAS
    comp = {c: {f"{x} contra {y}": compara(linhas, x, y, c) for x, y in (("N12R", "B3"), ("N12", "B3"), ("N12", "N12R"))}
            for c in cargas}
    v = lambda par: [comp[c][par]["veredito"] for c in cargas]          # noqa: E731
    # a carga só responde se o decisor da N2 decidiu ao menos uma disputa em cada execução
    mudos = [r["execucao"] for r in linhas if r["braco"] in FONTE_N2 and not r["disputas_por_fonte"].get(FONTE_N2[r["braco"]])]
    todos = v("N12R contra B3") + v("N12 contra B3") + v("N12 contra N12R")
    ganha = lambda par: "melhor" in v(par) and "pior" not in v(par)     # noqa: E731
    if "incompleto" in todos or mudos:
        saida = "sem resposta: faltam execuções válidas ou a RDL-N2 não decidiu"
    elif ganha("N12 contra N12R") and ganha("N12 contra B3"):
        saida = "propor o modelo"
    elif ganha("N12R contra B3"):
        saida = "propor a regra fixa no lugar do modelo"
    else:
        saida = "manter o que está em uso"
    return {"comparacoes": comp, "execucoes_sem_decisao_da_n2": mudos, "conclusao": saida,
            "provisoria": not tem_s8d}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    linhas = sorted((analisa(Path(x)) for x in a.execucoes), key=lambda r: (r["carga"], r["semente"], BRACOS.index(r["braco"])))
    out = {"execucoes": linhas, "criterio": decide(linhas)}
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("\n".join(json.dumps(r, ensure_ascii=False) for r in linhas))
    print(json.dumps(out["criterio"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
