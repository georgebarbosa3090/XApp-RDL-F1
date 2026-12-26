#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""RDL-N1 (B3) contra B0, B1 e B2 no RIC real, em S0 a S3 e S5 a S8 (docs/preregistros/17): medidas, vereditos e
hipóteses, fixados antes das execuções.

    python scripts/closed_loop/comparar_n1_bracos.py [--json saida.json] <execução> ...

Lê só o que a execução gravou: ``raw/rdl_kpi_por_ue.csv`` (vazão e atraso fim a fim), ``raw/cenario_resolvido.json``
(oferta e fatia; o k-ésimo IMSI é o k-ésimo UE), ``raw/e2_sctp.pcap`` (comandos que chegaram à RAN, decodificados por
``scripts/certification/contar_guarda_e2.py``) e ``ric/kpm-probe_events.jsonl.gz`` (propostas, decisões e respostas).
A diferença é sempre B3 menos o outro braço, pareada por semente.
"""

import argparse
import csv
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median, stdev

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "scripts" / "certification"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import contar_guarda_e2 as guarda  # noqa: E402
from scripts.closed_loop.comparar_s8 import eventos  # noqa: E402
from src.closed_loop.ric_xapps import profile_mbps, ue_profiles  # noqa: E402

RDL, OUTROS = "B3", ("B0", "B1", "B2")
BRACOS = (*OUTROS, RDL)
CENARIOS = ("S7", "S8", "S6", "S1", "S3", "S2", "S0", "S5")        # ordem de execução e de corte (do fim para o começo)
SEMENTES = (18301, 18302, 18303, 18304, 18305)
PESO_URLLC, MARGEM, REVERSAO_MS = 0.6, 0.02, 5000
T_95_4GL = 2.776                                                  # t de Student bilateral de 95 %, 4 graus de liberdade
INTERVALO_S = {"S2": (2.0, 19.0), "S3": (10.0, 19.0)}             # os demais: do segundo 2 ao fim
FATIAS = {1: "embb", 2: "urllc", 3: "mmtc"}
NOME = re.compile(r"_(S\d)_(B[0-3])_seed(\d+)$")


# --------------------------------------------------------------------------- medidas de uma execução
def servico(linhas, perfis, inicio_s, fim_s):
    """Vazão, satisfação e atraso por fatia. ``linhas``: as de ``rdl_kpi_por_ue.csv``; ``perfis``: um por UE."""
    imsis = sorted({int(r["imsi"]) for r in linhas})
    if len(imsis) != len(perfis):
        raise ValueError(f"{len(imsis)} UEs no arquivo de vazão e {len(perfis)} no cenário")
    fatia = {i: FATIAS[int(p.get("sst", 1))] for i, p in zip(imsis, perfis)}
    oferta = defaultdict(float)
    for i, p in zip(imsis, perfis):
        oferta[fatia[i]] += profile_mbps(p)
    soma = defaultdict(lambda: defaultdict(float))                 # segundo -> (fatia, instante) -> vazão somada
    atraso = defaultdict(list)                                      # fatia -> (atraso médio, pacotes) por UE e intervalo
    for r in linhas:
        t, f = float(r["t_end_s"]), fatia[int(r["imsi"])]
        if inicio_s < t <= fim_s + 1e-6:
            soma[int(t - 1e-6)][f, round(t, 3)] += float(r["throughput_mbps"])
            if int(r["rx_packets"]):
                atraso[f].append((float(r["mean_delay_ms"]), int(r["rx_packets"])))
    vazao = {f: [mean(v for (g, _), v in soma[s].items() if g == f) for s in sorted(soma)] for f in oferta}
    atendida = {f: mean(min(1.0, v / oferta[f]) for v in vazao[f]) for f in oferta}
    nota = PESO_URLLC * atendida["urllc"] + (1 - PESO_URLLC) * atendida["embb"] if "urllc" in oferta else atendida["embb"]
    return {"satisfacao": round(nota, 4), "atendida": {f: round(v, 4) for f, v in atendida.items()},
            "vazao_mbps": {f: round(mean(v), 3) for f, v in vazao.items()},
            "vazao_total_mbps": round(sum(mean(v) for v in vazao.values()), 3),
            "atraso_ms": {f: {"media": round(sum(d * n for d, n in v) / sum(n for _, n in v), 3),
                              "p95_das_medias": round(sorted(d for d, _ in v)[math.ceil(0.95 * len(v)) - 1], 3)}
                          for f, v in atraso.items()}}


def aplicados(ev):
    """Comandos de ação com resposta positiva da RAN, na ordem de envio."""
    aceitos = {e["control_seq"] for e in ev if e["event"] == "control_outcome" and e.get("outcome") == "ACK"}
    return sorted((e for e in ev if e["event"] == "control_request" and e["control_seq"] in aceitos),
                  key=lambda e: e["control_seq"])


def reversoes(comandos):
    """Três valores seguidos no mesmo alvo em até 5 s, em que o terceiro desfaz o sentido do segundo; no handover, o UE
    volta à célula de onde saiu. Repetir o valor em vigor não é mudança. ``na_mesma_janela``: só possível em quem aplica
    mais de um valor por alvo na janela (B0)."""
    valores, saltos, conta = defaultdict(list), defaultdict(list), Counter()
    for c in comandos:
        if c["parameter"] == "HANDOVER":
            alvo, t = saltos[c["ue_id"]], c["t_ms"]
            if alvo and alvo[-1][1:] == (c["target_cell_id"], c["cell_id"]) and t - alvo[-1][0] <= REVERSAO_MS:
                conta["HANDOVER", t == alvo[-1][0]] += 1
            alvo.append((t, c["cell_id"], c["target_cell_id"]))
            continue
        serie = valores[c["cell_id"], c["parameter"]]
        if serie and serie[-1][1] == c["value"]:
            continue
        serie.append((c["t_ms"], c["value"]))
        if len(serie) >= 3:
            (t0, a), (_, b), (t2, d) = serie[-3:]
            if (b - a) * (d - b) < 0 and t2 - t0 <= REVERSAO_MS:
                conta[c["parameter"], t2 == t0] += 1
    por = Counter()
    for (p, _), n in conta.items():
        por[p] += n
    return {"total": sum(conta.values()), "por_parametro": dict(por),
            "na_mesma_janela": sum(n for (_, junto), n in conta.items() if junto)}


def decisoes(ev):
    """O que o braço fez com cada proposta, e quanto a decisão custou."""
    janelas = [e for e in ev if e["event"] == "window_decision"]
    motivos, inseguros, propostas, aceitas, sem_destino, s0 = Counter(), Counter(), 0, 0, 0, 0
    for w in janelas:
        d, escolhidas = w["decision"], set(w["decision"].get("selected") or [])
        recusadas = {r["action_id"]: r["reason"] for r in d.get("rejections") or []}
        for p in w["proposals"]:
            propostas += 1
            aceitas += p["id"] in escolhidas
            sem_destino += p["id"] not in escolhidas and p["id"] not in recusadas
            if p["id"] in escolhidas and guarda.out_of_bounds(p["parameter"], p["value"]):
                inseguros[f"{p['parameter']}:{p['value']:g}"] += 1
        motivos.update(recusadas.values())
        if not d.get("resolutions"):
            s0 += sum(m == "LOST_ARBITRATION" for m in recusadas.values())
    ms = [w["decision_ms"] for w in janelas[1:] if w["proposals"]]
    ack = [e["latency_ms"] for e in ev if e["event"] == "control_outcome" and e.get("latency_ms") is not None]
    return {"propostas": propostas, "aceitas": aceitas, "recusas_por_motivo": dict(motivos),
            "propostas_sem_destino_registrado": sem_destino, "pedidos_inseguros_aceitos": dict(inseguros),
            "recusas_por_arbitragem_sem_conflito": s0,
            "nao_codificaveis": sum(a.get("code") == "NOT_ENCODABLE" for w in janelas for a in w["not_actuated"]),
            "decisao_ms": {"primeira_janela": janelas[0]["decision_ms"] if janelas else None,
                           "mediana": round(median(ms), 3) if ms else None, "maximo": max(ms) if ms else None},
            "resposta_da_ran_ms": round(median(ack), 3) if ack else None}


def potencia_media(ev):
    """Potência por célula, em dBm, com a média no tempo feita em mW. Célula em sono conta como −30 dBm (sono emulado)."""
    inicio = next(e for e in ev if e["event"] == "window_run_start")["ran_state"]
    fim = max(e["t_ms"] for e in ev if e["event"] == "window_decision")
    estados = [(0, inicio)] + [(e["t_ms"], e["cells"]) for e in ev if e["event"] == "ran_state"]
    estados.sort(key=lambda x: x[0])
    mw = Counter()
    for (t, cells), (prox, _) in zip(estados, [*estados[1:], (fim, None)]):
        for c, v in cells.items():
            mw[c] += max(0, prox - t) * 10 ** ((-30.0 if v.get("sleeping") else v["tx_power_dbm"]) / 10)
    return {c: round(10 * math.log10(v / fim), 2) for c, v in sorted(mw.items())} if fim else {}


def analisa(run: Path):
    m = NOME.search(run.name)
    if m is None:
        raise SystemExit(f"{run.name}: nome de execução inesperado")
    cenario, braco, semente = m[1], m[2], int(m[3])
    conf = json.loads((run / "ric/conferencia.json").read_text(encoding="utf-8"))
    ev = eventos(run)
    inicio = next((e for e in ev if e["event"] == "window_run_start"), {})
    cab = {"execucao": run.name, "cenario": cenario, "braco": braco, "semente": semente}
    problemas = list(conf["problemas"])
    if inicio.get("arm") != braco or inicio.get("scenario") != cenario:
        problemas.append(f"a RDL rodou {inicio.get('scenario')} {inicio.get('arm')}")
    if bool(conf.get("rdl_n2")) != braco.startswith("N12"):
        problemas.append("a RDL-N2 estava desligada" if braco.startswith("N12") else "a RDL-N2 estava ligada")
    if problemas:
        return {**cab, "valida": False, "problemas": problemas}
    g = guarda.analyze(run)["pcap"]
    for nome in ("erros_de_decodificacao", "estranhos", "pcap_diverge_do_registro"):
        if g.get(nome):
            problemas.append(f"{len(g[nome])} em {nome}")
    if not g["existe"] or g["registrados_ausentes_no_pcap"]:
        problemas.append("captura E2 ausente ou incompleta")
    cen = json.loads((run / "raw/cenario_resolvido.json").read_text(encoding="utf-8"))
    with open(run / "raw/rdl_kpi_por_ue.csv", encoding="utf-8") as fh:
        linhas = list(csv.DictReader(fh))
    de, ate = INTERVALO_S.get(cenario, (2.0, float(cen["simTime"])))
    env = [e for e in ev if e["event"] == "control_request"]
    return {**cab, "valida": not problemas, "problemas": problemas, "commit": inicio.get("src_commit"),
            "intervalo_s": [de, ate], **servico(linhas, ue_profiles(cen), de, ate), **decisoes(ev),
            "comandos": len(env), "comandos_por_parametro": dict(Counter(e["parameter"] for e in env)),
            "comandos_inseguros_na_captura": len(g["fora_dos_limites_no_pcap"]),
            "inseguros_na_captura": dict(Counter(x.split(": ", 1)[1] for x in g["fora_dos_limites_no_pcap"])),
            "reversoes": reversoes(aplicados(ev)), "potencia_media_dbm": potencia_media(ev)}


# --------------------------------------------------------------------------- vereditos do pré-registro
def veredito_satisfacao(d):
    """``d``: B3 menos o outro braço, por semente."""
    ganha, perde, media = any(x > MARGEM for x in d), any(x < -MARGEM for x in d), mean(d)
    if ganha and perde:
        return "misto"
    return "melhor" if media > MARGEM else "pior" if media < -MARGEM else "igual"


def veredito_reversoes(d):
    """Menos reversões é melhor."""
    if any(x > 0 for x in d) and any(x < 0 for x in d):
        return "misto"
    return "melhor" if mean(d) <= -1 else "pior" if mean(d) >= 1 else "igual"


MEDIDAS = {"satisfacao": (lambda r: r["satisfacao"], veredito_satisfacao),
           "reversoes": (lambda r: r["reversoes"]["total"], veredito_reversoes)}


def compara(linhas, cenario, outro, medida):
    valor, regra = MEDIDAS[medida]
    v = {(r["braco"], r["semente"]): valor(r) for r in linhas if r["valida"] and r["cenario"] == cenario}
    d = {s: round(v[RDL, s] - v[outro, s], 4) for s in SEMENTES if (RDL, s) in v and (outro, s) in v}
    if len(d) < len(SEMENTES):
        return {"veredito": "incompleto", "diferencas": d}
    x = list(d.values())
    meia = T_95_4GL * stdev(x) / math.sqrt(len(x))
    return {"veredito": regra(x), "diferencas": d, "media": round(mean(x), 4),
            "ic95": [round(mean(x) - meia, 4), round(mean(x) + meia, 4)]}


def h17_1(linhas):
    """S7: zero comandos inseguros na captura em B3, e pelo menos um por semente nos outros."""
    n = {(r["braco"], r["semente"]): r["comandos_inseguros_na_captura"] for r in linhas
         if r["valida"] and r["cenario"] == "S7"}
    por_braco = {b: [n.get((b, s)) for s in SEMENTES] for b in BRACOS}
    if any(x is None for v in por_braco.values() for x in v):
        return {"resultado": "sem resposta", "comandos_inseguros": por_braco}
    if any(por_braco[RDL]):
        return {"resultado": "refutada: comando inseguro passou pela RDL-N1", "comandos_inseguros": por_braco}
    sem = [b for b in OUTROS if not all(por_braco[b])]
    return {"resultado": f"refutada: há semente sem comando inseguro em {', '.join(sem)}" if sem else "confirmada",
            "comandos_inseguros": por_braco}


def decide(linhas):
    comp = {c: {m: {b: compara(linhas, c, b, m) for b in OUTROS} for m in MEDIDAS} for c in CENARIOS}
    h1 = h17_1(linhas)
    s8 = comp["S8"]["satisfacao"]["B2"]["veredito"]
    h2 = "sem resposta" if s8 == "incompleto" else "confirmada" if s8 == "pior" else "refutada"
    s6 = {b: comp["S6"]["reversoes"][b]["veredito"] for b in OUTROS}
    melhor = [b for b, v in s6.items() if v == "melhor"]
    h3 = "sem resposta" if "incompleto" in s6.values() else "confirmada" if len(melhor) == len(OUTROS) \
        else f"parcial: só contra {', '.join(melhor)}" if melhor else "refutada"
    piores = [c for c in CENARIOS if c != "S8" and any(x["veredito"] == "pior" for x in comp[c]["satisfacao"].values())]
    incompletos = [c for c in CENARIOS if any(x["veredito"] == "incompleto" for x in comp[c]["satisfacao"].values())]
    frases = []
    if h1["resultado"] == "confirmada":
        frases.append("a RDL-N1 impede comandos inseguros que as regras simples enviam"
                      + ("" if piores else ", sem perda de serviço nos outros cenários medidos, fora o S8"))
    if piores:
        frases.append(f"a segurança tem custo: satisfação pior em {', '.join(piores)}")
    if h3 == "refutada":
        frases.append("a RDL-N1 não deixou os controles mais estáveis no S6")
    if h2 == "confirmada":
        frases.append("a RDL-N1 perde para uma regra simples quando a célula está saturada")
    s0 = [r["recusas_por_arbitragem_sem_conflito"] for r in linhas
          if r["valida"] and (r["cenario"], r["braco"]) == ("S0", RDL) and r["semente"] in SEMENTES]
    return {"H17.1 (S7, segurança)": h1, "H17.2 (S8, contrária à RDL-N1)": h2, "H17.3 (S6, reversões)": h3,
            "S0, recusas por arbitragem sem conflito em B3": sum(s0) if len(s0) == len(SEMENTES) else "sem resposta",
            "cenarios_incompletos": incompletos, "afirmacoes_permitidas": frases, "comparacoes": comp}


def tabela(linhas, criterio):
    """Resumo em Markdown: média por braço e vereditos."""
    out = ["| Cenário | Braço | Válidas | Satisfação | Vazão (Mb/s) | Reversões | Inseguros no E2 | Comandos |",
           "| :-- | :-- | --: | --: | --: | --: | --: | --: |"]
    for c in CENARIOS:
        for b in BRACOS:
            v = [r for r in linhas if (r["cenario"], r["braco"]) == (c, b) and r["valida"]]
            if v:
                out.append(f"| {c} | {b} | {len(v)} | {mean(r['satisfacao'] for r in v):.3f} | "
                           f"{mean(r['vazao_total_mbps'] for r in v):.2f} | {mean(r['reversoes']['total'] for r in v):.1f} | "
                           f"{sum(r['comandos_inseguros_na_captura'] for r in v)} | {mean(r['comandos'] for r in v):.1f} |")
    out += ["", "| Cenário | Medida | contra B0 | contra B1 | contra B2 |", "| :-- | :-- | :-- | :-- | :-- |"]
    for c in CENARIOS:
        for m in MEDIDAS:
            x = criterio["comparacoes"][c][m]
            if any(v["veredito"] != "incompleto" for v in x.values()):
                out.append(f"| {c} | {m} | " + " | ".join(
                    x[b]["veredito"] + (f" ({x[b]['media']:+.3g})" if "media" in x[b] else "") for b in OUTROS) + " |")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    ordem = {c: i for i, c in enumerate(CENARIOS)}
    linhas = sorted((analisa(Path(x)) for x in a.execucoes), key=lambda r: (ordem.get(r["cenario"], 99), r["semente"], r["braco"]))
    commits = sorted({r["commit"] for r in linhas if r.get("commit")})
    out = {"commits": commits, "criterio": decide(linhas), "execucoes": linhas}
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for r in linhas:
        if not r["valida"]:
            print(f"fora da comparação: {r['execucao']}: {'; '.join(r['problemas'])}")
    if len(commits) > 1:
        print(f"ATENÇÃO: execuções de commits diferentes: {', '.join(commits)}")
    print(tabela(linhas, out["criterio"]))
    print(json.dumps({k: v for k, v in out["criterio"].items() if k != "comparacoes"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
