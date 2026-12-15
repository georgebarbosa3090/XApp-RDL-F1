#!/usr/bin/env python3
"""
Abas da malha fechada nativa (ns-3 + orquestrador, docs/08): seguem ao vivo as execuções em curso em
``experiments/runs/<prefixo>*`` (uma por fila da campanha), lendo o que o orquestrador grava a cada janela.
Só leem: não alteram as execuções.

  ran   RAN simulada: por célula, potência, estado, cota de PRB, ocupação, UEs e vazão; UEs sem conexão
  rdl   decisão: propostas por xApp, regra, selecionadas, recusas, resoluções, rota N1/N2, tempo e grafo
  grafo grafo de conhecimento: consultas e escritas por decisão, nível N1/N2, complexidade e motivo da rota
  ric   RIC: pods da plataforma e, no DBaaS do RIC, as chaves do SDL de cada execução (namespace cl-<run_id>)
  e2    cadeia E2 (e2_chain.jsonl): Setup, Subscription, Indications, Control, ACK/Failure e efeito no KPM
  a1    Non-RT RIC: políticas A1 entregues pela rApp, governança e mudanças de política

Uso (Ubuntu do WSL, na raiz do repositório):
  python3 scripts/observe/cl_live.py rdl [--prefixo cl_pr11_] [--cada 1.0]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "experiments" / "runs"
ATIVA_S = 30.0          # uma execução é "em curso" se o log mudou nos últimos 30 s e ainda não tem manifesto final


def rotulo(run: Path) -> str:
    """cl_pr11_S5_N12_completo_seed17001 -> S5·N12·17001"""
    partes = run.name.split("_")
    sc = next((p for p in partes if p[:1] in "SG" and p[1:].isdigit()), "?")
    bl = next((p for p in partes if p[:1] in "BN" and p[1:2].isdigit()), "?")
    seed = run.name.rsplit("seed", 1)[-1]
    return f"{sc}·{bl}·{seed}"


def fmt(v, nd=1, suf=""):
    return "–" if v is None else f"{v:.{nd}f}{suf}"


class Seguidor:
    """Segue um arquivo JSONL por execução, a partir do fim do que já existia quando a aba abriu."""

    def __init__(self, arquivo: str, prefixo: str, desde_inicio: bool):
        self.arquivo, self.prefixo, self.desde_inicio = arquivo, prefixo, desde_inicio
        self.pos: dict[Path, int] = {}
        self.fim_avisado: set[Path] = set()

    def ativas(self):
        agora = time.time()
        for d in sorted(RUNS.glob(f"{self.prefixo}*")):
            if d in self.fim_avisado:
                continue
            f = d / "raw" / self.arquivo
            if d in self.pos or (f.exists() and (agora - f.stat().st_mtime) < ATIVA_S):
                yield d, f

    def novas_linhas(self):
        for d, f in list(self.ativas()):
            if d not in self.pos:
                self.pos[d] = 0          # a execução em curso é mostrada desde a primeira janela
                print(f"\n── {rotulo(d)}: início ({d.name})", flush=True)
            try:
                with open(f, encoding="utf-8") as fh:
                    fh.seek(self.pos[d])
                    while True:
                        linha = fh.readline()
                        if not linha or not linha.endswith("\n"):
                            break
                        self.pos[d] = fh.tell()
                        try:
                            yield d, json.loads(linha)
                        except json.JSONDecodeError:
                            continue
            except FileNotFoundError:
                pass
            man = d / "execution_manifest.json"
            if man.exists() and f.exists() and (time.time() - f.stat().st_mtime) > 2:
                status = json.loads(man.read_text(encoding="utf-8")).get("run_status", "?")
                print(f"── {rotulo(d)}: fim, {status}\n", flush=True)
                self.fim_avisado.add(d)
                self.pos.pop(d, None)


def aba_ran(seg: Seguidor, cada: float):
    ultimo: dict[Path, float] = {}
    while True:
        for d, r in seg.novas_linhas():
            if r.get("type") != "window":
                continue
            t = float(r["t"])
            if t - ultimo.get(d, -1e9) < cada:
                continue
            ultimo[d] = t
            kpm = r.get("kpm") or {}
            cel = []
            for c in kpm.get("cells", []):
                estado = "zZ" if c.get("sleeping") else f"{fmt(c.get('tx_power_dbm'), 0)}dBm"
                cel.append(f"c{c.get('cell_id')}[{estado} cota {fmt(c.get('prb_quota'), 0)}% "
                           f"ocup {fmt((c.get('prb_util') or 0) * 100, 0)}% {c.get('n_ues', 0)}UE "
                           f"{fmt(c.get('thp_mbps'))}Mb/s]")
            ues = kpm.get("ues", [])
            sem = sum(1 for u in ues if not u.get("connected"))
            print(f"{rotulo(d):<16} t={t:6.1f}s  " + " ".join(cel) + (f"  sem conexão: {sem}" if sem else ""),
                  flush=True)
        time.sleep(0.5)


def aba_rdl(seg: Seguidor, _cada: float):
    while True:
        for d, r in seg.novas_linhas():
            if r.get("type") == "header":
                n2 = r.get("rdl_n2") or {}
                extra = f" N2 sha256 {str(n2.get('policy_loaded_sha256'))[:12]}…" if n2 else ""
                print(f"{rotulo(d):<16} cabeçalho: xApps {', '.join(r.get('drivers', []))}; "
                      f"SDL {r.get('sdl_namespace', '–')}{extra}", flush=True)
                continue
            if r.get("type") != "window" or not r.get("proposals"):
                continue
            dec = r.get("decision") or {}
            por_xapp = Counter(p["xapp_id"] for p in r["proposals"])
            props = ", ".join(f"{x}×{n}" for x, n in por_xapp.items())
            linha = (f"{rotulo(d):<16} t={float(r['t']):6.1f}s  propostas {len(r['proposals'])} ({props}) → "
                     f"regra {dec.get('rule')}, selecionadas {len(dec.get('selected', []))}, "
                     f"recusas {len(dec.get('rejections', []) or [])}, resoluções {len(dec.get('resolutions', []) or [])}")
            if dec.get("decision_wall_ms") is not None:
                linha += f", {dec['decision_wall_ms']:.1f} ms"
            if "kg_queries" in dec:
                linha += f", grafo c{dec.get('kg_queries')}/e{dec.get('kg_writes')}"
            print(linha, flush=True)
            for res in dec.get("resolutions", []) or []:
                campos = {k: res[k] for k in ("conflict_type", "strategy", "level", "family", "complexity",
                                               "route_reason", "fallback_reason", "winner", "reason") if k in res}
                print(f"{'':<16}   resolução: {json.dumps(campos or res, ensure_ascii=False)[:220]}", flush=True)
            motivos = Counter(str(rej.get("reason") or rej.get("code") or "?")
                              for rej in (dec.get("rejections", []) or []))
            if motivos:
                print(f"{'':<16}   recusas por motivo: " + ", ".join(f"{m}×{n}" for m, n in motivos.most_common()),
                      flush=True)
            for a in r.get("actions", [])[:6]:
                alvo = f" UE {a['ue']}" if a.get("ue", -1) >= 0 else ""
                print(f"{'':<16}   ação na RAN: {a['xapp_id']} gNB {a['gnb']} {a['parameter']}={a['value']}{alvo}",
                      flush=True)
        time.sleep(0.5)


def aba_e2(seg: Seguidor, cada: float):
    ind: Counter = Counter()
    ultimo: dict[Path, float] = {}
    while True:
        for d, r in seg.novas_linhas():
            papel, t = r.get("role"), float(r.get("t", 0.0))
            if papel == "kpm_t0":
                ind[d] += 1
                if t - ultimo.get(d, -1e9) >= max(cada, 5.0):
                    ultimo[d] = t
                    print(f"{rotulo(d):<16} t={t:6.1f}s  RIC Indication (KPM): {ind[d]} até agora", flush=True)
                continue
            if papel == "decision":
                continue
            if papel == "e2_setup_request":
                txt = f"E2 Setup Request {r['node']} (célula {r.get('cell_id')})"
            elif papel == "e2_setup":
                txt = f"E2 Setup Response {r['node']}: funções aceitas {r.get('accepted')}"
            elif papel == "subscription_request":
                txt = f"RIC Subscription Request {r.get('xapp')} → {r.get('node')}"
            elif papel == "subscription":
                txt = (f"RIC Subscription Response {r.get('xapp')} ← {r.get('node')} "
                       f"{'admitida' if r.get('admitted') else 'recusada'}")
            elif papel == "control_request":
                alvo = f" UE {r['ue']}" if r.get("ue", -1) >= 0 else ""
                txt = f"RIC Control Request {r['node']} {r['parameter']}={r.get('value')}{alvo}"
            elif papel == "control_ack":
                txt = (f"RIC Control Ack {r['node']} {r['parameter']}: {r.get('status')} ({r.get('detail', '')}), "
                       f"{fmt(r.get('control_latency_s'), 1, ' s')}")
            elif papel in ("control_failure", "control_timeout"):
                txt = f"RIC Control {'Failure' if papel == 'control_failure' else 'sem resposta'}: {json.dumps(r)[:200]}"
            elif papel == "kpm_t1":
                txt = (f"efeito no KPM {r['node']} {r['parameter']}: esperado {r.get('expected')}, observado "
                       f"{r.get('observed')} → {'ok' if r.get('effect_ok') else 'NÃO'}")
            elif papel == "chain_summary":
                txt = "resumo da cadeia: " + " ".join(f"{k}={v}" for k, v in (r.get("counts") or {}).items())
            else:
                txt = json.dumps(r, ensure_ascii=False)[:200]
            print(f"{rotulo(d):<16} t={t:6.1f}s  {txt}", flush=True)
        time.sleep(0.5)


def aba_a1(seg: Seguidor, _cada: float):
    anterior: dict[Path, dict] = {}
    while True:
        for d, r in seg.novas_linhas():
            if r.get("type") != "window" or not r.get("a1"):
                continue
            a1 = r["a1"]
            pol = a1.get("policies") or {}
            antes = anterior.get(d)
            if antes is None:
                print(f"{rotulo(d):<16} t={float(r['t']):6.1f}s  políticas iniciais: "
                      + "; ".join(f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in pol.items()), flush=True)
            else:
                for k, v in pol.items():
                    mud = {c: x for c, x in v.items() if (antes.get(k) or {}).get(c) != x}
                    if mud:
                        print(f"{rotulo(d):<16} t={float(r['t']):6.1f}s  política {k} mudou: "
                              f"{json.dumps(mud, ensure_ascii=False)}", flush=True)
            anterior[d] = pol
            kpi = a1.get("kpi") or {}
            gov = a1.get("governanca") or {}
            if a1.get("delivered") and (antes is None or a1.get("reasons")):
                print(f"{rotulo(d):<16} t={float(r['t']):6.1f}s  A1 entregue: {', '.join(a1['delivered'])}; "
                      f"motivos: {', '.join(a1.get('reasons') or []) or '–'}; KPI eMBB "
                      f"{fmt(kpi.get('embb_thp_mbps', kpi.get('camera_thp_mbps')))} Mb/s / "
                      f"{fmt(kpi.get('embb_delay_ms', kpi.get('camera_delay_ms')), 1, ' ms')}", flush=True)
            for rec in gov.get("recommendations") or []:
                print(f"{rotulo(d):<16} t={float(r['t']):6.1f}s  governança recomenda: "
                      f"{json.dumps(rec, ensure_ascii=False)[:200]}", flush=True)
        time.sleep(0.5)


def aba_grafo(seg: Seguidor, _cada: float):
    """Grafo de conhecimento: ele vive na memória da RDL; a decisão de cada janela registra as consultas e escritas
    e, nas resoluções, o nível (N1/N2), a complexidade e o motivo da rota (o critério do grafo roteia para a N2 quando
    há conflitos recorrentes no mesmo alvo; o N12G desliga esse critério)."""
    tot: dict[Path, Counter] = {}
    while True:
        for d, r in seg.novas_linhas():
            if r.get("type") == "header":
                tot[d] = Counter()
                print(f"{rotulo(d):<16} braço {r.get('baseline')}"
                      + (" (critério do grafo desligado no roteamento)" if r.get("baseline") == "N12G" else ""),
                      flush=True)
                continue
            if r.get("type") != "window":
                continue
            dec = r.get("decision") or {}
            if "kg_queries" not in dec:
                continue
            c = tot.setdefault(d, Counter())
            q, w = int(dec.get("kg_queries") or 0), int(dec.get("kg_writes") or 0)
            c["consultas"] += q
            c["escritas"] += w
            res = dec.get("resolutions", []) or []
            if not (q or w or res):
                continue
            for x in res:
                nivel = x.get("level")
                if nivel:
                    c[f"nível {nivel}"] += 1
            partes = [f"consultas {q}, escritas {w} (acumulado {c['consultas']}/{c['escritas']})"]
            # agrupa por nível, tipo e critério da rota (complexidade; complexidade + grafo, com o máximo de conflitos
            # recentes no alvo que o grafo contou)
            grupos: Counter = Counter()
            maximo: dict = {}
            for x in res:
                rota = str(x.get("route_reason") or "")
                kg = [int(m) for m in re.findall(r"grafo: (\d+) conflito", rota)]
                criterio = ("complexidade + grafo" if kg else "complexidade") if rota else ""
                chave = (x.get("level") or "N1", x.get("conflict_type") or "?", criterio)
                grupos[chave] += 1
                if kg:
                    maximo[chave] = max(maximo.get(chave, 0), *kg)
            for (nivel, tipo, criterio), n in grupos.most_common():
                extra = f", até {maximo[(nivel, tipo, criterio)]} conflitos no alvo em 5 s" \
                    if (nivel, tipo, criterio) in maximo else ""
                partes.append(f"{nivel}×{n} {tipo}" + (f" ({criterio}{extra})" if criterio else ""))
            niveis = " ".join(f"{k}={v}" for k, v in c.items() if k.startswith("nível"))
            print(f"{rotulo(d):<16} t={float(r['t']):6.1f}s  " + " | ".join(partes)
                  + (f"  [{niveis}]" if niveis else ""), flush=True)
        time.sleep(0.5)


RIC_PODS = ("dbaas", "e2term", "e2mgr", "submgr", "rtmgr", "a1mediator", "appmgr")


def _kubectl(*args: str) -> str:
    import subprocess
    try:
        return subprocess.run(["kubectl", *args], capture_output=True, text=True, timeout=15).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def aba_ric(seg: Seguidor, cada: float):
    """RIC: estado dos pods da plataforma (a cada mudança) e, no DBaaS do RIC, as chaves que cada execução em curso
    gravou no seu namespace do SDL (cl-<run_id>), por tipo."""
    estado_ant = ""
    contagem_ant: dict[str, str] = {}
    while True:
        pods = _kubectl("-n", "ricplt", "get", "pods", "--no-headers",
                        "-o", "custom-columns=N:.metadata.name,P:.status.phase,R:.status.containerStatuses[0].ready,"
                              "C:.status.containerStatuses[0].restartCount")
        linhas = [" ".join(l.split()) for l in pods.splitlines() if any(p in l for p in RIC_PODS)]
        estado = "; ".join(f"{l.split()[0].split('-ricplt-')[-1].split('-')[0]} {l.split()[1]}"
                           f"{'' if l.split()[2] == 'true' else ' (não pronto)'} reinícios {l.split()[3]}"
                           for l in linhas if len(l.split()) >= 4)
        if estado != estado_ant:
            print(f"[{time.strftime('%H:%M:%S')}] pods do RIC: {estado or 'sem resposta do kubectl'}", flush=True)
            estado_ant = estado
        ativas = [d for d, _ in seg.ativas()]
        if ativas:
            saida = _kubectl("-n", "ricplt", "exec", "statefulset-ricplt-dbaas-server-0", "--", "sh", "-c",
                             # tipo da chave: até o ':' (decisions:, rejection:, action_proposals:) ou antes do
                             # sufixo hexadecimal (conflict_<id>)
                             "redis-cli --scan --pattern '{cl-*' "
                             "| sed -E 's/^\\{([^}]*)\\},([a-z_]*[a-z])(:|_[0-9a-f]).*/\\1 \\2/' | sort | uniq -c")
            por_ns: dict[str, list] = {}
            for l in saida.splitlines():
                p = l.split()
                if len(p) == 3:
                    por_ns.setdefault(p[1], []).append(f"{p[2]} {p[0]}")
            for d in ativas:
                ns = f"cl-{d.name}"
                txt = ", ".join(sorted(por_ns.get(ns, []))) or "nenhuma chave ainda"
                if contagem_ant.get(ns) != txt:
                    print(f"[{time.strftime('%H:%M:%S')}] {rotulo(d):<16} SDL {ns}: {txt}", flush=True)
                    contagem_ant[ns] = txt
        time.sleep(max(cada, 3.0))


ABAS = {"ran": ("closed_loop_log.jsonl", aba_ran), "rdl": ("closed_loop_log.jsonl", aba_rdl),
        "grafo": ("closed_loop_log.jsonl", aba_grafo), "ric": ("closed_loop_log.jsonl", aba_ric),
        "e2": ("e2_chain.jsonl", aba_e2), "a1": ("closed_loop_log.jsonl", aba_a1)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("aba", choices=sorted(ABAS))
    ap.add_argument("--prefixo", default=os.environ.get("RDL_CL_PREFIXO", "cl_"))
    ap.add_argument("--cada", type=float, default=1.0, help="intervalo simulado entre linhas (ran, e2), em s")
    a = ap.parse_args()
    arquivo, fn = ABAS[a.aba]
    print(f"aba {a.aba}: execuções {a.prefixo}* em {RUNS} (Ctrl-C encerra)", flush=True)
    try:
        fn(Seguidor(arquivo, a.prefixo, desde_inicio=True), a.cada)
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
