#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Refaz, sem simular, as decisões gravadas com a regra de cobertura do destino no HANDOVER (achado 120, docs/07 §4.2).

    python scripts/closed_loop/refazer_cobertura.py [--json saida.json] <execução da RDL-N1> ...

Refaz com o braço que gravou e, se ele repete o registro, de novo com a regra do B3FS ligada nesse mesmo braço: a
diferença é só dela. Só a primeira diferença de cada execução é exata: dali em diante a rede teria sido outra. A vazão e a
volta dos UEs barrados são o que a execução gravou, com a troca feita; não dizem o que haveria sem ela.
``erro_do_sinal_db``: diferença, em módulo, entre a RSRP do destino medida antes da troca e a medida depois, já nele (até
1 s). Onde ela é grande, o KPM não prevê a cobertura, e a regra não tem base.
Precisa do DBaaS (DBAAS_SERVICE_HOST e DBAAS_SERVICE_PORT).
"""

import argparse
import json
import statistics
import sys
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.closed_loop.refazer_b3f import NOME  # noqa: E402
from scripts.closed_loop.refazer_b3l import refaz  # noqa: E402
from scripts.closed_loop.trocas_desfeitas import LIMITE_MS  # noqa: E402

ANTES, DEPOIS = range(-4, 1), range(2, 7)       # janelas de 200 ms em torno da troca: 1 s de cada lado


def com_regra(run, braco):
    from src.core.handover_coverage import HandoverCoverage
    vistos = []

    def liga(app):
        regra = app.handover_coverage = HandoverCoverage(app.inter_cell_rules)
        original = regra.review

        def review(actions):
            out = original(actions)
            vistos.extend((a, list(b)) for a, b in regra.blocked.items())
            return out
        regra.review = review
    _, ids = refaz(run, None, braco, liga)
    return [x[0] for x in ids], dict(vistos)


def compara(run):
    run = Path(run)
    m = NOME.search(run.name)
    janelas, antes = refaz(run, None, m[2])
    antes = [x[0] for x in antes]
    out = {"execucao": run.name, "cenario": m[1], "braco": m[2],
           "repete_o_gravado": antes == [sorted(j["decision"].get("selected") or []) for j in janelas]}
    if not out["repete_o_gravado"]:
        return out
    novo, barrados = com_regra(run, m[2])
    ues = [{u["ue"]: u for u in j["kpm"]["ues"]} for j in janelas]
    movidos, casos, erros = 0, [], []
    for i, j in enumerate(janelas):
        por_id = {p["id"]: p for p in j["proposals"]}
        for x in antes[i]:
            p = por_id.get(x) or {}
            if p.get("parameter") != "HANDOVER":
                continue
            vao = [u["ue"] for u in ues[i].values() if u.get("connected") and u["gnb"] == p["gnb"] and int(p.get("ue", -1)) in (-1, u["ue"])]
            movidos += len(vao)
            celula = str(int(p["value"]) + 1)
            for ue in vao:
                la = [u[ue]["rsrp_dbm"].get(celula) for u in ues[i + 1:i + 6] if u.get(ue, {}).get("gnb") == int(p["value"])]
                previsto = ues[i][ue]["rsrp_dbm"].get(celula)
                if la and None not in (la[-1], previsto):
                    erros.append(round(abs(la[-1] - previsto), 1))
            for b in barrados.get(x, []):
                def vazao(janela):
                    v = [ues[i + k][b["ue"]]["thp_mbps"] for k in janela if 0 <= i + k < len(ues) and b["ue"] in ues[i + k]]
                    return round(sum(v) / len(v), 3) if v else None
                onde = [(janelas[k]["t"] - j["t"], ues[k][b["ue"]]["gnb"]) for k in range(i + 1, len(ues)) if b["ue"] in ues[k]
                        and (janelas[k]["t"] - j["t"]) * 1000 <= LIMITE_MS + 1]
                foi = next((n for n, (_, g) in enumerate(onde) if g == int(p["value"])), None)
                casos.append({"t_s": j["t"], "xapp": p["xapp_id"], "origem": p["gnb"], "destino": int(p["value"]), **b,
                              "ues_da_proposta": len(vao), "voltou_em_2s": foi is not None and any(g == p["gnb"] for _, g in onde[foi:]),
                              "vazao_antes": vazao(ANTES), "vazao_depois": vazao(DEPOIS)})
    muda = [i for i, (a, b) in enumerate(zip(antes, novo)) if a != b]
    return {**out, "ues_movidos": movidos, "ues_barrados": casos, "erros_db": erros, "janelas_com_outra_escolha": len(muda),
            "primeira_diferenca_s": min([janelas[i]["t"] for i in muda] + [c["t_s"] for c in casos], default=None)}


def resume(linhas):
    out = {}
    for r in linhas:
        c = out.setdefault(r["cenario"], {"execucoes": 0, "nao_repetem": 0, "com_diferenca": 0, "ues_movidos": 0,
                                          "ues_barrados": 0, "barrados_que_a_rede_devolveu": 0, "por_xapp": {}})
        c["execucoes"] += 1
        if not r["repete_o_gravado"]:
            c["nao_repetem"] += 1
            continue
        c["com_diferenca"] += r["primeira_diferenca_s"] is not None
        c["ues_movidos"] += r["ues_movidos"]
        c["ues_barrados"] += len(r["ues_barrados"])
        c["barrados_que_a_rede_devolveu"] += sum(x["voltou_em_2s"] for x in r["ues_barrados"])
        for x in r["ues_barrados"]:
            c["por_xapp"][x["xapp"]] = c["por_xapp"].get(x["xapp"], 0) + 1
    for cen, c in out.items():
        casos = [x for r in linhas if r["cenario"] == cen for x in r.get("ues_barrados") or []
                 if None not in (x["vazao_antes"], x["vazao_depois"])]
        c["vazao_dos_barrados"] = {
            "casos": len(casos), "ganharam": sum(x["vazao_depois"] > 1.1 * x["vazao_antes"] + 0.01 for x in casos),
            "perderam": sum(x["vazao_antes"] > 1.1 * x["vazao_depois"] + 0.01 for x in casos),
            **{f"media_{k}_mbps": round(statistics.mean(x[f"vazao_{k}"] for x in casos), 2) for k in ("antes", "depois")}} if casos else None
        e = sorted(x for r in linhas if r["cenario"] == cen for x in r.get("erros_db") or [])
        c["erro_do_sinal_db"] = {"trocas": len(e), "mediana": round(statistics.median(e), 1), "p90": e[int(0.9 * (len(e) - 1))]} if e else None
    return dict(sorted(out.items()))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    with Pool(3) as p:
        linhas = p.map(compara, sorted(set(a.execucoes)), chunksize=1)
    out = {"resumo": resume(linhas), "execucoes": [{k: v for k, v in r.items() if k != "erros_db"} for r in linhas if not r["repete_o_gravado"] or r["primeira_diferenca_s"] is not None]}
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out["resumo"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
