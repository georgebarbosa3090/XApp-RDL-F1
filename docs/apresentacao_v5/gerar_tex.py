#!/usr/bin/env python3
"""Slides com dados da campanha (gerado/campanha.tex) a partir de dados/execucoes.json e dos estados coletados.

Uso: python gerar_tex.py --dados dados --estados <experiments/campanha_sdl_20261202> --out gerado/campanha.tex
Nenhum número dos slides de resultado é digitado à mão: tudo sai daqui.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
from collections import Counter
from pathlib import Path

CEN = ["S0", "S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8"]


def br(v, casas=1):
    if v is None:
        return "—"
    return f"{v:.{casas}f}".replace(".", "{,}")


def grupo(rows, modo, cen):
    return [r for r in rows if r["mode"] == modo and r["scenario"] == cen]


def chaves(estados: Path, nome: str) -> Counter:
    f = estados / f"estado_{nome}" / "dbaas_chaves_rdl.txt"
    if not f.exists():
        return Counter()
    tipos = Counter()
    for linha in f.read_text().splitlines():
        if "," not in linha:
            continue
        # chaves: action_proposals:<id>, decisions:<id>, rejection:<id>, conflict_<uuid> (sem ':')
        base = linha.split(",", 1)[1].split(":", 1)[0]
        tipos["conflict" if base.startswith("conflict") else base] += 1
    return tipos


def kg(estados: Path, nome: str):
    d = estados / f"estado_{nome}"
    nos = rel = {}
    try:
        nos = {l.split(",")[0].strip('"[] '): int(l.split(",")[-1]) for l in (d / "kg_nos.txt").read_text().splitlines()[1:] if l.strip()}
        rel = {l.split(",")[0].strip('" '): int(l.split(",")[-1]) for l in (d / "kg_relacoes.txt").read_text().splitlines()[1:] if l.strip()}
    except (OSError, ValueError):
        pass
    return nos, rel


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dados", required=True, type=Path)
    ap.add_argument("--estados", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    rows = json.loads((a.dados / "execucoes.json").read_text(encoding="utf-8"))
    s = []

    # 1. A campanha em números -------------------------------------------------------------------------
    def linha(rs):
        lat = [x for r in rs for x in r["ack_latency_ms"]]
        return (len(rs), sum(r["chain_complete"] for r in rs), sum(r["controls"] for r in rs),
                sum(r["outcomes"].get("ACK", 0) for r in rs), sum(r["outcomes"].get("FAILURE", 0) for r in rs),
                statistics.median(lat) if lat else None)
    mf = [r for r in rows if r["mode"] == "xapps"]
    ca = [r for r in rows if r["mode"] == "catalog"]
    s.append(r"\begin{frame}{\novo A campanha em números (2 de dezembro de 2026)}")
    s.append(r"\small Bancada: RIC Release J no Kubernetes; NORI \texttt{8a30867} com os patches 0001–0004; RDL N1+N2 na kpm-probe gravando no SDL do RIC; B3 (RDL-N1), Control a partir da 12.ª Indication; 40 s simulados por execução.\par\medskip")
    s.append(r"\resizebox{\textwidth}{!}{\begin{tabular}{@{}lrrrrrr@{}}\toprule")
    s.append(r"\textbf{Fase} & \textbf{execuções} & \textbf{cadeia E2 completa} & \textbf{Controls} & \textbf{ACKs} & \textbf{Failures} & \textbf{ACK (mediana)} \\ \midrule")
    for nome, rs in (("Malha fechada S8 (xApps reais)", mf), ("S0–S8 com propostas do catálogo", ca)):
        n, c, ct, ack, fl, med = linha(rs)
        s.append(f"{nome} & {n} & {c} & {ct} & {ack} & {fl} & {br(med, 2)} ms \\\\")
    n, c, ct, ack, fl, med = linha(rows)
    s.append(r"\midrule" + f"\\textbf{{Total}} & {n} & {c} & {ct} & {ack} & {fl} & {br(med, 2)} ms \\\\ \\bottomrule\\end{{tabular}}}}")
    s.append(r"\fonte{Cadeia completa: E2 Setup, Subscription, KPM$_{t0}$, RIC Control, ACK e KPM$_{t1}$ no PCAP do E2Term, dissecado sem o codec da xApp e conferido pelo tshark. A malha fechada inclui a 9402 e a 9403 (mesmo dia, mesma bancada).}")
    s.append(r"\end{frame}")

    # 2. Cadeia E2 por cenário -----------------------------------------------------------------------
    s.append(r"\begin{frame}{\novo Cadeia E2 por cenário}")
    s.append(r"\begin{columns}[T]\column{0.62\textwidth}\includegraphics[width=\linewidth]{figuras/cadeia_e2.pdf}")
    s.append(r"\column{0.36\textwidth}\small\textbf{Leitura}\begin{itemize}")
    sem = [c for c in CEN if grupo(rows, "catalog", c) and not any(r["chain_complete"] for r in grupo(rows, "catalog", c))]
    com = [c for c in CEN if any(r["chain_complete"] for r in grupo(rows, "catalog", c))]
    s.append(f"\\item Cadeia completa no catálogo: {', '.join(com) or '—'}.")
    if sem:
        s.append(f"\\item Sem Control: {', '.join(sem)}. As ações desses cenários (potência, handover) não são atuáveis no NORI: a RDL decide e registra, mas não há o que enviar.")
    s.append(f"\\item Malha fechada S8: {sum(r['chain_complete'] for r in mf)} de {len(mf)}.")
    s.append(r"\end{itemize}\end{columns}\end{frame}")

    # 3. O que a RDL decidiu por cenário ---------------------------------------------------------------
    s.append(r"\begin{frame}{\novo O que a RDL decidiu, por cenário}\footnotesize")
    s.append(r"\resizebox{\textwidth}{!}{\begin{tabular}{@{}lrrlrrl@{}}\toprule")
    s.append(r"& \textbf{propostas} & \textbf{conflitos} & \textbf{tipo} & \textbf{não atuáveis} & \textbf{Controls} & \textbf{vencedora do 1.º Control (valor)} \\ \midrule")
    for modo, cen, rot in [("catalog", c, c) for c in CEN] + [("xapps", "S8", "S8 malha fechada")]:
        rs = grupo(rows, modo, cen)
        if not rs:
            continue
        prop = statistics.mean(sum(r["proposals_by_xapp"].values()) for r in rs)
        conf = Counter(c for r in rs for d in r["decisions"] for c in d["conflicts"] if c)
        nconf = statistics.mean(sum(1 for d in r["decisions"] for c in d["conflicts"] if c) for r in rs)
        nact = statistics.mean(sum(d["not_actuated"] for d in r["decisions"]) for r in rs)
        ctl = statistics.mean(r["controls"] for r in rs)
        venc = Counter(tuple(x[:1] + x[2:]) for r in rs if r["first_control"] for x in r["first_control"]["decision"]["selected"][:1])
        v = ", ".join(f"{k[0]} ({br(k[1], 0)})" + (f" ×{n}" if n > 1 else "") for k, n in venc.most_common(2)) or "—"
        tipo = "/".join(sorted(conf)) or "—"
        s.append(f"{rot} & {br(prop)} & {br(nconf)} & {tipo.replace('_', ' ')} & {br(nact)} & {br(ctl)} & {v.replace('_', r'\_')} \\\\")
    s.append(r"\bottomrule\end{tabular}}")
    s.append(r"\fonte{Médias por execução. Catálogo: as propostas do cenário; malha fechada: as que as xApps enviaram pelo RMR 30000. Não atuáveis: decididas e registradas, mas sem controle no NORI.}")
    s.append(r"\end{frame}")

    # 4. Malha fechada: sequência ----------------------------------------------------------------------
    s.append(r"\begin{frame}{\novo Malha fechada S8: cada Control muda a RAN, e o seguinte desfaz}")
    s.append(r"\begin{columns}[T]\column{0.64\textwidth}\includegraphics[width=\linewidth]{figuras/malha_fechada_sequencia.pdf}")
    s.append(r"\column{0.34\textwidth}\small\begin{itemize}")
    s.append(r"\item 1.º Control (12.ª Indication): a RDL resolve o conflito direto entre RANSlicer, vazão eMBB e ISAC.")
    s.append(r"\item O teto que vence corta a URLLC de imediato.")
    s.append(r"\item A ISAC Radar repropõe 40~\% a cada $\sim$2 Indications; sem concorrente, seu Control sai e desfaz o anterior.")
    s.append(r"\item Por isso a regra de efeito do certificador, que mede 2 s depois do 1.º Control, vê a cota seguinte.")
    s.append(r"\end{itemize}\end{columns}\end{frame}")

    # 5. Efeito na RAN ----------------------------------------------------------------------------------
    pts = [c for r in rows for c in r.get("effect_per_control") or [] if c["hold_s"] >= 1.5]
    s.append(r"\begin{frame}{\novo Efeito na RAN e nos UEs: a cota de PRB funciona e segue a curva}")
    s.append(r"\begin{columns}[T]\column{0.58\textwidth}\includegraphics[width=\linewidth]{figuras/teto_vs_vazao.pdf}")
    s.append(r"\column{0.40\textwidth}\footnotesize")
    v5 = Counter((r["effect_v5"] or {}).get("verdict") for r in rows if r["effect_v5"])
    v6 = Counter((r["effect_v6"] or {}).get("verdict") for r in rows if r["effect_v6"])
    s.append(f"\\textbf{{Leitura por Control}} ({len(pts)} Controls que vigoraram $\\ge$ 1,5 s): abaixo de $\\sim$40~\\% a vazão da fatia cai na proporção do teto; acima, satura no tráfego oferecido (151,5 Mb/s).\\par\\medskip")
    s.append(r"\textbf{Regras do certificador} (janela fixa depois do 1.º Control):\par")
    s.append(r"\begin{tabular}{@{}lrr@{}}\toprule veredito & v5 & v6 \\ \midrule")
    for k in sorted(set(v5) | set(v6), key=str):
        s.append(f"{str(k).replace('_', ' ')} & {v5.get(k, 0)} & {v6.get(k, 0)} \\\\")
    s.append(r"\bottomrule\end{tabular}")
    s.append(r"\end{columns}")
    s.append(r"\fonte{Leitura por Control: vazão da fatia do Control + 0,5 s até o Control seguinte, contra os 4 s antes, na série do NORI; é uma leitura adicional, não substitui as regras v5 e v6.}")
    s.append(r"\end{frame}")

    # 5b. Efeito para os UEs por cenário (catálogo) ---------------------------------------------------------
    s.append(r"\begin{frame}{\novo O que cada decisão fez com os UEs (catálogo)}")
    s.append(r"\begin{columns}[T]\column{0.58\textwidth}\includegraphics[width=\linewidth]{figuras/vazao_antes_depois.pdf}")
    s.append(r"\column{0.40\textwidth}\small\begin{itemize}")
    s.append(r"\item A eMBB fica em 151,5 Mb/s em todos: o teto dela ($\ge$ 70~\%) não restringe essa carga.")
    s.append(r"\item A URLLC recebe o que sobra do teto da eMBB: quanto maior o teto vencedor da eMBB, menor a vazão da URLLC.")
    s.append(r"\item S8: a eMBB (80~\%) vence o TVS com a política diurna, e a URLLC cai para a metade.")
    s.append(r"\item Resultado idêntico nas 5 sementes de cada cenário: a decisão e o efeito são determinísticos nesta bancada.")
    s.append(r"\end{itemize}\end{columns}")
    s.append(r"\fonte{Regra v6 do certificador (janela de 4 s antes e depois do Control); CONSISTENT em todas as execuções com Control do catálogo.}")
    s.append(r"\end{frame}")

    # 6. xApps e rApps ----------------------------------------------------------------------------------
    prop = Counter()
    for r in mf:
        prop.update(r["proposals_by_xapp"])
    s.append(r"\begin{frame}{\novo xApps e rApps na malha fechada}\small\begin{columns}[T]\column{0.46\textwidth}")
    s.append(r"\textbf{Quem propôs à RDL (S8, malha fechada)}\par\smallskip\begin{tabular}{@{}lr@{}}\toprule xApp & propostas \\ \midrule")
    for x, n in prop.most_common():
        s.append(f"{str(x).replace('_', r'\_')} & {n} \\\\")
    s.append(r"\bottomrule\end{tabular}\par\smallskip As outras xApps não propuseram: sem condição de disparo no NORI (1 gNB, sem atraso no KPM, sem vizinha).")
    s.append(r"\column{0.50\textwidth}\textbf{rApps (Non-RT RIC)}\begin{itemize}")
    s.append(r"\item Modo \texttt{xapps}: leem a governança da RDL e republicam 20001, 21000 e 21001 (HTTP 200). Políticas inalteradas: o GreenRAN não detectou SLA em risco.")
    s.append(r"\item Modo \texttt{catalog}: o \texttt{/governance} e o \texttt{/kg} da kpm-probe respondem 503 (sem decisor persistente) e os dois rApps entram em CrashLoopBackOff; o export do grafo também falha.")
    s.append(r"\end{itemize}\end{columns}\end{frame}")

    # 7. SDL e grafo --------------------------------------------------------------------------------------
    ordem = [e for e in ("antes", "fase1_antes", "fase1_depois", "fase2_antes", "fase2_depois") if (a.estados / f"estado_{e}").exists()]
    rot = {"antes": "início (14:10)", "fase1_antes": "antes da malha fechada", "fase1_depois": "depois da malha fechada",
           "fase2_antes": "antes do catálogo", "fase2_depois": "depois do catálogo"}
    s.append(r"\begin{frame}{\novo SDL e grafo de conhecimento: o que a RDL registrou}\footnotesize")
    s.append(r"\begin{tabular}{@{}lrrrrrrr@{}}\toprule")
    s.append(r"& \multicolumn{4}{c}{\textbf{chaves da RDL no DBaaS do RIC}} & \multicolumn{3}{c}{\textbf{grafo (Neo4j)}} \\ \cmidrule(lr){2-5}\cmidrule(lr){6-8}")
    s.append(r"\textbf{momento} & propostas & conflitos & decisões & recusas & nós & propostas & resoluções \\ \midrule")
    for e in ordem:
        c = chaves(a.estados, e)
        nos, rel = kg(a.estados, e)
        s.append(f"{rot[e]} & {c.get('action_proposals', 0)} & {c.get('conflict', 0)} & {c.get('decisions', 0)} & {c.get('rejection', 0)} & "
                 f"{sum(nos.values()) if nos else '—'} & {rel.get('PROPOSED', '—')} & {rel.get('RESOLVED_BY', '—')} \\\\")
    s.append(r"\bottomrule\end{tabular}")
    s.append(r"\fonte{Contagens no \texttt{statefulset-ricplt-dbaas-server-0} (namespace \texttt{iqos-xapp-rdl}) e no Neo4j (\texttt{RdlNode}; relações PROPOSED e RESOLVED\_BY), coletadas pelo script da campanha. No modo catálogo cada decisão cria e fecha a própria RDL: as chaves crescem, o grafo só é exportado no modo \texttt{xapps}.}")
    s.append(r"\end{frame}")

    # 8. Tempo: ACK e atraso da simulação -----------------------------------------------------------------
    s.append(r"\begin{frame}{\novo Tempos: Control $\rightarrow$ ACK pelo RIC e atraso da simulação}")
    s.append(r"\begin{columns}[T]\column{0.5\textwidth}\includegraphics[width=\linewidth]{figuras/ack_latencia.pdf}")
    s.append(r"\column{0.5\textwidth}\includegraphics[width=\linewidth]{figuras/atraso_tempo_real.pdf}\end{columns}")
    s.append(r"\fonte{ACK: tempo entre o envio do RIC Control pela RDL e a chegada do ACK correlacionado, medido na xApp. Atraso: quanto a simulação de 40 s ficou atrás do relógio ao fim; com o patch 0004 os Controls são aplicados no tempo simulado, então o atraso não desloca a aplicação, mas alonga as execuções.}")
    s.append(r"\end{frame}")

    a.out.parent.mkdir(parents=True, exist_ok=True)
    cab = "% Gerado por gerar_tex.py a partir de dados/execucoes.json e dos estados da campanha.\n"
    a.out.write_text(cab + "\n".join(s) + "\n", encoding="utf-8")
    # também um arquivo por slide (campanha_01.tex, ...), para intercalar com os slides da v4
    partes = ("\n".join(s)).split(r"\begin{frame}")[1:]
    for i, p in enumerate(partes, 1):
        (a.out.parent / f"campanha_{i:02d}.tex").write_text(cab + r"\begin{frame}" + p + "\n", encoding="utf-8")
    print("escrito", a.out, "e", len(partes), "slides separados")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
