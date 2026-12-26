#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Quais KPIs cada parâmetro move, e em que sentido, segundo os registros do RIC real (docs/preregistros/23).

    python scripts/closed_loop/aprender_dependencias.py --json saida.json <execução> ...

Para cada controle isolado e confirmado, z = (depois - antes) / variação normal, com o sinal trocado quando o controle
reduz o valor. O resumo é a mediana dos controles em cada grupo (cenário e semente) e, depois, a mediana dos grupos.
Os limiares são os do pré-registro e não são opções do programa.
"""

import argparse
import gzip
import json
import re
import sys
import warnings
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.closed_loop.multicell_loop import cell_of_meid, gnb_index_of_cell
from src.core.perception import Perception

KPIS = ("DRB.UEThpDl", "RRU.PrbUsedDl", "L1M.DL-sinr", "DRB.RlcSduDelayDl")
CAMPO_UE = ("DRB.UEThpDl", "RRU.PrbUsedDl", "RF.serving.RSSINR", "DRB.RlcSduDelayDl")     # o que a RDL lê (ric_xapps.py)
SOMADO = (True, True, False, False)
FATIAS = {1: "embb", 2: "urllc", 3: "mmtc"}
# passo do KPM em ms -> janelas de antes e de depois, contadas a partir da que termina no controle
JANELAS = {200: ((-3, -2, -1, 0), (2, 3, 4, 5)), 1000: ((0,), (1,))}
INICIO_MS, ISOLA_MS, ANTES_LIVRE_MS = 2000, 1000, 2000
MIN_QUIETOS, MIN_CONTROLES, MIN_GRUPOS, MIN_ANTES, MIN_GRUPOS_CENARIO = 10, 30, 8, 15, 3
TAMANHO, CONCORDANCIA, ALFA, SORTEIOS, SEMENTE = 1.0, 0.8, 0.05, 10_000, 20
NOME = re.compile(r"_(S\d+E?)(?:x\d\d)?_(B\d)_seed(\d+)$")


def grupo_de(nome):
    m = NOME.search(nome)
    if m is None:
        raise SystemExit(f"{nome}: nome de execução inesperado")
    return m[1], int(m[3])


def ler(run: Path):
    """KPM por usuário e controles confirmados: {"passo", "n", "ues": {(gNB, UE): (fatia, matriz KPI x janela)}, "controles"}."""
    conf = json.loads((run / "ric/conferencia.json").read_text(encoding="utf-8"))
    if conf["problemas"]:
        raise SystemExit(f"{run.name}: execução inválida: {conf['problemas']}")
    cen = json.loads((run / "raw/cenario_resolvido.json").read_text(encoding="utf-8"))
    passo = round(cen["janelaDecisao"] * 1000)
    n = round(cen["simTime"] * 1000) // passo + 1
    ues, pedidos, ok = {}, [], set()
    with gzip.open(run / "ric/kpm-probe_events.jsonl.gz", "rt", encoding="utf-8") as fh:
        for linha in fh:
            e = json.loads(linha)
            if e["event"] == "kpm" and e.get("ues") and e.get("t_raw") is not None:
                g, i = gnb_index_of_cell(cell_of_meid(e["meid"])), round(e["t_raw"]) // passo
                if not 0 <= i < n:
                    continue
                for u in e["ues"]:
                    if (g, u["ue_id"]) not in ues:
                        ues[g, u["ue_id"]] = (int(u.get("DRB.NetworkSlicing.SST") or 1), np.full((len(KPIS), n), np.nan))
                    m = ues[g, u["ue_id"]][1]
                    for k, campo in enumerate(CAMPO_UE):
                        if isinstance(u.get(campo), (int, float)):
                            m[k, i] = u[campo]
            elif e["event"] == "control_request":
                pedidos.append(e)
            elif e["event"] == "control_outcome" and e.get("outcome") == "ACK":
                ok.add(e["control_seq"])
    controles = [(int(e["t_ms"]), gnb_index_of_cell(int(e["cell_id"])), e["parameter"], e.get("ue_id"), float(e["value"]))
                 for e in sorted(pedidos, key=lambda e: e["control_seq"]) if e["control_seq"] in ok]
    return {"passo": passo, "n": n, "ues": ues, "controles": controles}


def media(x, eixo):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)                  # só ausentes: a média fica ausente
        return np.nanmean(x, axis=eixo)


def mediana(x, eixo):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanmedian(x, axis=eixo)


def diferenca(serie, passo):
    """Depois menos antes em cada janela (último eixo). Falta mais da metade das janelas de um lado: ausente."""
    lados = []
    for desl in reversed(JANELAS[passo]):
        partes = []
        for d in desl:
            p = np.full(serie.shape, np.nan)
            if d > 0:
                p[..., :-d] = serie[..., d:]
            elif d < 0:
                p[..., -d:] = serie[..., :d]
            else:
                p[...] = serie
            partes.append(p)
        partes = np.stack(partes)
        poucas = np.isfinite(partes).sum(axis=0) < (len(desl) + 1) // 2
        lados.append(np.where(poucas, np.nan, media(partes, 0)))
    return lados[0] - lados[1]


def normaliza(d, quieto):
    """Diferença dividida pelo desvio padrão dela mesma nos instantes sem controle. Sem 10 deles, ou sem variação: ausente."""
    q = np.where(quieto, d, np.nan)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        s = np.nanstd(q, axis=-1, keepdims=True)
    vale = (np.isfinite(q).sum(axis=-1, keepdims=True) >= MIN_QUIETOS) & (s > 1e-9)
    return np.where(vale, d / np.where(vale, s, 1.0), np.nan)


def series_z(dados, g, quieto):
    """{(nível, fatia, KPI): z em cada janela} da célula g, ainda sem o sinal do controle."""
    passo, todos = dados["passo"], [(sst, m) for (c, _), (sst, m) in sorted(dados["ues"].items(), key=str) if c == g]
    out = {}

    def agrega(ms, k):
        x = np.stack([m[k] for m in ms])
        return np.where(np.isfinite(x).any(axis=0), np.nansum(x, axis=0), np.nan) if SOMADO[k] else media(x, 0)

    for nivel, sst in [("celula", None)] + [("fatia", s) for s in sorted({s for s, _ in todos})]:
        ms = [m for s, m in todos if sst in (None, s)]
        for k, kpi in enumerate(KPIS):
            if ms:
                out[nivel, FATIAS.get(sst, "todas"), kpi] = normaliza(diferenca(agrega(ms, k), passo), quieto)
                if sst is not None:
                    z = normaliza(diferenca(np.stack([m[k] for m in ms]), passo), quieto)
                    out["usuario", FATIAS[sst], kpi] = mediana(z, 0)
    return out


def medidas(dados):
    """[{chave, controle, sinal, z, antes, quietos}] de uma execução. ``chave``: (parâmetro, alcance, nível, fatia, KPI)."""
    passo, n, controles = dados["passo"], dados["n"], dados["controles"]
    t = np.arange(n) * passo
    instantes = defaultdict(list)
    for c in controles:
        instantes[c[1]].append(c[0])
    celulas = sorted({c for c, _ in dados["ues"]})
    cabe = (t >= INICIO_MS) & (t + 1000 <= (n - 1) * passo)
    quieto = {g: cabe & np.all([np.abs(t - x) > ISOLA_MS for x in instantes[g]] or [np.ones(n, bool)], axis=0) for g in celulas}
    z = {g: series_z(dados, g, quieto[g]) for g in celulas}
    out, vigor = [], {}
    for j, (tc, g, par, ue, valor) in enumerate(controles):
        antes, vigor[g, par, ue] = vigor.get((g, par, ue)), valor
        i, extra = tc // passo, tc % passo
        if antes is None or antes == valor or extra or i >= n or not cabe[i] or g not in quieto:
            continue
        if sum(abs(tc - x) <= ISOLA_MS for x in instantes[g]) > 1:
            continue
        sinal = 1.0 if valor > antes else -1.0
        for c in celulas:
            if c != g and not quieto[c][i]:
                continue
            livre = not any(tc - ANTES_LIVRE_MS <= x < tc for a in {g, c} for x in instantes[a])
            for (nivel, fatia, kpi), serie in z[c].items():
                if c != g and nivel == "usuario" or not np.isfinite(serie[i]):
                    continue
                q = serie[quieto[c]]
                a = serie[i - 1000 // passo] if livre else np.nan
                out.append({"chave": (par, "propria" if c == g else "vizinha", nivel, fatia, kpi), "controle": j,
                            "z": sinal * serie[i], "antes": sinal * a, "sinal": sinal, "quietos": q[np.isfinite(q)]})
    return out


def analisa(run):
    return grupo_de(run.name), run.name, medidas(ler(run))


def resumo(valores, controles, grupos):
    """Mediana das células de cada controle, dos controles de cada grupo e dos grupos. ``valores``: (medidas, sorteios)."""
    por_controle = np.stack([mediana(valores[controles == c], 0) for c in np.unique(controles)])
    g = np.array([grupos[np.flatnonzero(controles == c)[0]] for c in np.unique(controles)])
    por_grupo = np.stack([mediana(por_controle[g == x], 0) for x in np.unique(g)])
    return mediana(por_grupo, 0), por_grupo


def testa(linhas, rng):
    """Uma combinação. ``linhas``: medidas com ``grupo`` (cenário, semente) e ``execucao``."""
    ids = {k: i for i, k in enumerate(sorted({(x["execucao"], x["controle"]) for x in linhas}))}
    nomes = sorted({x["grupo"] for x in linhas})
    c = np.array([ids[x["execucao"], x["controle"]] for x in linhas])
    g = np.array([nomes.index(x["grupo"]) for x in linhas])
    r = {"controles": len(ids), "grupos": len(nomes)}
    if len(ids) < MIN_CONTROLES or len(nomes) < MIN_GRUPOS:
        return {**r, "situacao": "sem dados"}
    efeito, por_grupo = resumo(np.array([[x["z"]] for x in linhas]), c, g)
    efeito, por_grupo = float(efeito[0]), por_grupo[:, 0]
    acaso, _ = resumo(np.stack([x["sinal"] * rng.choice(x["quietos"], SORTEIOS) for x in linhas]), c, g)
    p = (1 + int((np.abs(acaso) >= abs(efeito)).sum())) / (SORTEIOS + 1)
    pre = [k for k, x in enumerate(linhas) if np.isfinite(x["antes"])]
    n_pre = len({c[k] for k in pre})
    antes = float(resumo(np.array([[linhas[k]["antes"]] for k in pre]), c[pre], g[pre])[0][0]) if pre else None
    cenarios = {s: [v for (x, _), v in zip(nomes, por_grupo) if x == s] for s in sorted({x for x, _ in nomes})}
    concordam = [s for s, v in cenarios.items() if len(v) >= MIN_GRUPOS_CENARIO and np.median(v) * efeito > 0]
    return {**r, "efeito": round(efeito, 3), "p": p, "antes": None if antes is None else round(antes, 3),
            "controles_antes": n_pre, "mesmo_sinal": round(float(np.mean(por_grupo * efeito > 0)), 3),
            "cenarios_com_o_sinal": concordam, "por_grupo": {f"{s}/{x}": round(float(v), 3) for (s, x), v in zip(nomes, por_grupo)},
            "situacao": "testada"}


def holm(res):
    """Acrescenta ``p_holm`` às combinações testadas."""
    ordem = sorted((k for k, r in res.items() if r["situacao"] == "testada"), key=lambda k: res[k]["p"])
    maior = 0.0
    for i, k in enumerate(ordem):
        maior = max(maior, min(1.0, res[k]["p"] * (len(ordem) - i)))
        res[k]["p_holm"] = round(maior, 5)


def julga(r):
    if r["situacao"] != "testada":
        return r
    cond = {"tamanho": abs(r["efeito"]) >= TAMANHO,
            "sentido": r["mesmo_sinal"] >= CONCORDANCIA and len(r["cenarios_com_o_sinal"]) >= 2,
            "acaso": r["p_holm"] <= ALFA,
            "antes": r["antes"] is not None and abs(r["antes"]) < abs(r["efeito"]) / 2}
    if r["controles_antes"] < MIN_ANTES:
        return {**r, "condicoes": cond, "situacao": "sem dados"}
    return {**r, "condicoes": cond, "situacao": "passa" if all(cond.values()) else "não passa"}


def decide(res, tabela):
    passa = {k for k, r in res.items() if r["situacao"] == "passa"}
    controle = any(k[:2] == ("TX_POWER", "propria") and k[4] == "L1M.DL-sinr" and res[k]["efeito"] > 0 for k in passa)
    na_celula = {(k[0], k[4]) for k in passa if k[1] == "propria" and k[2] == "celula"}
    finas = {(k[0], k[4]) for k in passa if k[1] == "propria" and k[2] != "celula"}
    escondidas = sorted(finas - na_celula)
    novas = sorted((p, k) for p, k in finas | na_celula if k not in tabela.get(p, ()))
    vizinhas = sorted({(k[0], k[4]) for k in passa if k[1] == "vizinha"})
    cota = {k[3]: res[k]["efeito"] for k in passa if k[:2] == ("PRB_QUOTA", "propria") and k[4] == "DRB.UEThpDl" and k[2] != "celula"}
    opostas = cota.get("embb", 0) * cota.get("urllc", 0) < 0
    if not controle:
        h1 = h2 = "sem resposta"
        d = "sem campanha: o controle do método falhou"
    else:
        h1, h2 = ("confirmada" if x else "refutada" for x in (escondidas, novas or vizinhas))
        if h2 == "confirmada":
            d = "propor a campanha do B3L"
        elif opostas and finas | na_celula <= {("PRB_QUOTA", "DRB.UEThpDl"), ("TX_POWER", "L1M.DL-sinr")}:
            d = "sem campanha: a cota por fatia já é tratada no pré-registro 18"
        elif passa:
            d = "sem campanha: passam só pares que a tabela já tem"
        else:
            d = "sem campanha: nada passa"
    return {"controle_do_metodo": controle, "H23.1 (a média da célula esconde dependências)": h1,
            "H23.2 (algo que a tabela fixa não diz)": h2, "escondidas_pela_celula": escondidas, "fora_da_tabela": novas,
            "na_vizinha": vizinhas, "decisao": d}


def compara(execucoes, tabela):
    """``execucoes``: [(grupo, nome, medidas)]. Devolve o resultado de cada combinação e a decisão."""
    por_chave = defaultdict(list)
    for g, nome, ms in execucoes:
        for m in ms:
            por_chave[m["chave"]].append({**m, "grupo": g, "execucao": nome})
    rng = np.random.default_rng(SEMENTE)
    res = {k: testa(v, rng) for k, v in sorted(por_chave.items())}
    holm(res)
    res = {k: julga(r) for k, r in res.items()}
    return res, decide(res, tabela)


def tabela_md(res):
    out = ["| Parâmetro | Onde | Nível | Fatia | KPI | Controles | Grupos | Efeito | 1 s antes | Mesmo sinal | p (Holm) | Situação |",
           "| :-- | :-- | :-- | :-- | :-- | --: | --: | --: | --: | --: | --: | :-- |"]
    for k, r in res.items():
        num = [f"{r[c]:+.2f}" if r.get(c) is not None else "–" for c in ("efeito", "antes")]
        num += [f"{r['mesmo_sinal']:.0%}" if "mesmo_sinal" in r else "–", f"{r['p_holm']:.4f}" if "p_holm" in r else "–"]
        out.append(f"| {' | '.join(k)} | {r['controles']} | {r['grupos']} | {' | '.join(num)} | {r['situacao']} |")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+", type=Path)
    ap.add_argument("--json", type=Path)
    ap.add_argument("--processos", type=int, default=4)
    a = ap.parse_args()
    runs = sorted(set(a.execucoes), key=lambda r: r.name)
    with ProcessPoolExecutor(a.processos) as p:
        lidas = list(p.map(analisa, runs, chunksize=4))
    fixa = Perception().kpi_dependency_graph
    res, decisao = compara(lidas, fixa)
    out = {"execucoes": Counter("/".join(map(str, g)) for g, _, _ in lidas), "decisao": decisao,
           "combinacoes": [{**dict(zip(("parametro", "onde", "nivel", "fatia", "kpi"), k)), **r} for k, r in res.items()]}
    if a.json:
        a.json.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(lidas)} execuções\n{tabela_md(res)}")
    print(json.dumps(decisao, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
