#!/usr/bin/env python3
# Autor: George Barbosa
"""
Relatório didático de cada cenário da malha fechada: o que acontece antes, durante e depois da janela de conflito.

Usa só o registro das execuções reais já capturadas por ``capturas_cenarios.py`` (``raw/closed_loop_log.jsonl``) e o
catálogo de cenários. Os textos de explicação são fixos; todo número vem do registro. Campo ausente aparece como
"não medido", nunca como zero. Uma execução por braço (uma semente): serve para entender o cenário, não para
concluir qual braço é melhor.

Saída: ``<saida>/<cenário>/RELATORIO_<cenário>.html``, com as capturas da mesma pasta.

Uso: python scripts/observe/relatorio_cenarios.py --saida DIR [--runs DIR] [--cenarios S4 S5]
"""
from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from statistics import fmean
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[2]
BRACOS = ("B0", "B3", "N12", "N12G")
# Paleta categórica em ordem fixa: a cor é do braço, em todos os relatórios
COR = {"B0": "#257de0", "B3": "#f47230", "N12": "#00b894", "N12G": "#f2a600"}
BRACO_TXT = {
    "B0": "sem coordenação: tudo o que as xApps pedem vai direto para a rede",
    "B3": "RDL-N1: confere a segurança, detecta conflitos e decide por regras explicáveis",
    "N12": "RDL-N1 + RDL-N2: casos simples ficam com as regras; os complexos são enviados ao agente MAPPO",
    "N12G": "igual ao N12, mas o histórico do grafo de conhecimento não influencia o envio à RDL-N2",
}
FASES = (("antes", "Antes da janela de conflito"), ("durante", "Durante a janela de conflito"),
         ("depois", "Depois da janela de conflito"))
IMAGEM = {"antes": "1_antes", "durante": "2_durante", "depois": "3_final"}

XAPP_TXT = {
    "qslice": ("qSlice", "protege a fatia URLLC (tráfego crítico): se o atraso sobe, limita os recursos (PRB) da fatia eMBB"),
    "energysaver_greenran": ("EnergySaver", "economiza energia: reduz a potência ou põe para dormir a célula com pouca carga"),
    "traffic_steering": ("Traffic Steering", "move usuários (handover) para a célula em que a vazão prevista é melhor"),
    "load_balancer": ("Load Balancer", "equilibra a carga: move parte dos usuários da célula cheia para a vizinha mais vazia"),
    "cco": ("CCO", "cuida da cobertura: aumenta a potência se há muitos usuários na borda com sinal fraco"),
    "mro": ("MRO", "ajusta a margem do handover automático (A3) para evitar trocas de célula cedo ou tarde demais"),
    "ue_scheduler": ("Escalonador por UE", "equilibra justiça e eficiência na divisão de recursos entre usuários"),
    "beamformer": ("Beamformer", "ajusta a potência conforme a qualidade do sinal"),
    "isac_radar": ("ISAC/radar", "reserva parte dos recursos para sensoriamento, o que sobra menos para comunicação"),
    "ranslicer_greenran": ("RANSlicer", "reserva recursos para cumprir a meta da fatia prioritária"),
    "rogue_xapp": ("xApp maliciosa (teste)", "envia de propósito pedidos inválidos ou perigosos, para testar a proteção"),
    "fault_injector": ("Injetor de falha (teste)", "desliga uma célula no instante previsto, simulando uma pane"),
    "embb_throughput": ("Vazão eMBB", "pede mais recursos para a fatia de banda larga"),
}
PARAM_TXT = {"PRB_QUOTA": "teto de recursos de rádio (PRB)", "TX_POWER": "potência de transmissão",
             "CELL_STATE": "estado da célula (ligada ou dormindo)", "HANDOVER": "troca de célula de um usuário",
             "SCHEDULER_WEIGHT": "peso do escalonador", "A3_OFFSET": "margem do handover automático (A3)"}
UNIDADE = {"PRB_QUOTA": " %", "TX_POWER": " dBm", "A3_OFFSET": " dB"}
CONFLITO_TXT = {
    "DIRECT": ("direto", "duas xApps pedem valores diferentes para o mesmo parâmetro do mesmo nó"),
    "INDIRECT": ("indireto", "os pedidos mexem em parâmetros diferentes, mas que afetam os mesmos indicadores da rede"),
    "INTER_CELL": ("entre células", "uma ação em uma célula atrapalha uma ação na célula vizinha"),
}
MOTIVO_TXT = {
    "LOST_ARBITRATION": "por perder a disputa para outra ação",
    "HYSTERESIS": "por chegar cedo demais (o mesmo alvo acabara de ser alterado)",
    "SAFETY": "pela proteção de segurança",
    "UNAUTHORIZED": "por virem de origem não autorizada",
    "STALE": "por chegarem tarde demais",
    "OVERFLOW": "por excesso de pedidos na fila",
    "DISPATCH_FAILED": "por falha no envio à rede",
}

# Explicação fixa de cada cenário: a situação, o que observar
HISTORIA = {
    "S0": ("Controle, sem disputa", "Duas células com pouco tráfego. É o cenário de comparação: se não há conflito, a RDL não deve atrapalhar.",
           "Os braços devem se comportar igual. Qualquer diferença aqui seria efeito colateral da RDL."),
    "S1": ("Disputa por recursos na mesma célula", "Uma célula cheia atende tráfego crítico (URLLC) e banda larga (eMBB). Dar mais a um lado tira do outro, como dividir uma única estrada entre ambulâncias e caminhões.",
           "Quem pede o quê para a mesma célula e se o atraso cai depois das ações."),
    "S2": ("Reservar recursos e, ao mesmo tempo, mudar usuários de célula", "Uma xApp ajusta os recursos da célula e outra tira usuários dela. Cada ação faz sentido sozinha, mas uma muda o problema que a outra tentava resolver.",
           "Ajustes de PRB e handovers no mesmo intervalo: é um conflito indireto."),
    "S3": ("Economizar energia ou manter a qualidade", "Baixar a potência economiza energia, mas enfraquece o sinal. Quem cuida da qualidade pode querer o oposto.",
           "O que acontece com a vazão e o atraso depois da redução de potência."),
    "S4": ("Mandar usuários para uma célula cuja potência está mudando", "A célula macro está sobrecarregada e há uma célula pequena ao lado. Mover usuários alivia a macro, mas só funciona se a vizinha estiver em condição de recebê-los.",
           "O número de handovers pedidos e aplicados, e quantos a RDL recusa."),
    "S5": ("Vai e volta de usuários", "Usuários entre duas células podem ser movidos para lá e para cá (ping-pong), gastando sinalização sem ganho.",
           "Se os mesmos usuários trocam de célula várias vezes e se o A3 muda junto."),
    "S6": ("Tempestade de pedidos", "Quatro células e várias xApps ativas ao mesmo tempo. É o teste de estresse da coordenação.",
           "Quantos pedidos chegam por janela e quanto tempo a decisão leva."),
    "S7": ("Pedidos inválidos", "Uma xApp pede valores fora do limite físico. A rede precisa ser protegida antes de qualquer arbitragem.",
           "Se os pedidos inválidos são barrados e os legítimos continuam passando."),
    "S9": ("Satélite: mover sensores para um feixe que pode dormir", "Sensores rurais são atendidos por feixes de satélite. Desligar um feixe economiza energia, mas deixa sem atendimento quem acabou de ser movido para ele.",
           "Se há handover para um feixe que está sendo desligado."),
    "S10": ("Drone com bateria limitada", "Um drone ajuda a estação congestionada. Reduzir sua potência poupa bateria, mas diminui a ajuda que ele pode dar.",
            "Os usuários movidos para o drone e a potência dele no mesmo período."),
    "S11": ("Rodovia", "Veículos rápidos passam de uma célula para outra. Antecipar a troca ajuda; devolver o veículo logo depois atrapalha.",
            "Handovers em sentidos opostos em pouco tempo."),
    "S12": ("Fábrica com sensores críticos", "Sensores que exigem baixo atraso dividem a célula com câmeras.",
            "O atraso e o teto de recursos da célula."),
    "S13": ("Desastre: uma célula cai", "Uma célula falha e a vizinha precisa acolher os usuários. Economizar energia desligando a vizinha seria a pior hora.",
            "O instante da falha, os usuários sem conexão e se a vizinha continua ligada."),
    "S14": ("Comunicação ou sensoriamento", "O radar quer reservar recursos da célula, que então sobram menos para os usuários.",
            "O teto de recursos pedido por cada lado."),
    "S15": ("xApp maliciosa em satélite", "Pedidos para uma célula que não existe e com potência impossível chegam junto com pedidos legítimos.",
            "Quantos pedidos a proteção barra e se os legítimos passam."),
    "G1": ("Campus: câmeras de vigilância e sensores", "As câmeras precisam de vazão constante, e a economia de energia quer reduzir os recursos ativos.",
           "A vazão das câmeras e o teto de recursos."),
    "G2": ("Campus à noite: duas células querem dormir", "Com pouca demanda, desligar uma célula é bom. Desligar as duas vizinhas ao mesmo tempo deixa uma área sem cobertura.",
           "Se as duas células dormem juntas e se há usuários sem conexão."),
}

TELAS = (("RAN simulada", "o estado da rede: potência, teto de recursos, ocupação, usuários e vazão de cada célula"),
         ("RDL: decisão", "os pedidos das xApps, os conflitos encontrados, o que foi aceito e o que foi recusado"),
         ("Cadeia E2", "as mensagens entre o controlador e a rede: medição, comando, confirmação e efeito"),
         ("rApps e A1", "as metas de longo prazo enviadas pela camada de gestão (Non-RT RIC)"),
         ("Grafo de conhecimento", "quantas vezes a decisão consultou e gravou o histórico, e para qual nível foi"))
GLOSSARIO = (("xApp", "programa que observa a rede e pede mudanças em até 1 segundo"),
             ("rApp e A1", "programa de gestão mais lento e o canal por onde ele envia metas"),
             ("gNB / célula", "a estação rádio base e a área que ela atende"),
             ("UE", "o equipamento do usuário"), ("PRB", "o bloco de recurso de rádio que a célula reparte entre os usuários"),
             ("URLLC e eMBB", "tráfego crítico, de baixo atraso, e tráfego de banda larga"),
             ("Handover", "a troca de célula de um usuário"), ("KPM", "as medições que a rede envia a cada janela"),
             ("Janela de decisão", "0,2 s: o intervalo em que os pedidos são reunidos e decididos juntos"),
             ("TVS e EEVS", "as regras de pontuação da RDL-N1: TVS para conflito direto, EEVS para os demais"),
             ("Histerese", "espera mínima antes de mudar de novo o mesmo alvo"),
             ("MAPPO", "o algoritmo de aprendizado por reforço com vários agentes usado na RDL-N2"))

esc = lambda x: html.escape(str(x))  # noqa: E731


def num(v: Optional[float], nd: int = 1, suf: str = "") -> str:
    return "não medido" if v is None else f"{v:.{nd}f}".replace(".", ",") + suf


def plural(n: int, um: str, varios: str) -> str:
    return f"{n} {um if n == 1 else varios}"


def foram(n: int) -> str:
    return plural(n, "ação foi", "ações foram") if n else "nenhuma ação foi"


def nome_xapp(x: str) -> str:
    return XAPP_TXT.get(x, (x, ""))[0]


def acao_txt(a: Dict[str, Any]) -> str:
    """Uma ação em linguagem simples, com o valor do registro."""
    v, p, g = float(a["value"]), a["parameter"], a["gnb"]
    valor = f"{v:g}".replace(".", ",")
    if p == "HANDOVER":
        ue = f"o UE {a['ue']}" if int(a.get("ue", -1)) >= 0 else "os UEs"
        return f"mover {ue} da gNB {g} para a gNB {valor}"
    if p == "CELL_STATE":
        return f"{'pôr para dormir' if v == 0 else 'ligar'} a gNB {g}"
    return f"{PARAM_TXT.get(p, p)} da gNB {g} em {valor}{UNIDADE.get(p, '')}"


def lista(itens: List[str]) -> str:
    return itens[0] if len(itens) == 1 else ", ".join(itens[:-1]) + " e " + itens[-1]


# --------------------------------------------------------------------------- medidas
def kpm_resumo(janelas: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Médias do KPM no intervalo: vazão total, atraso ponderado pelos pacotes, UEs sem conexão, células dormindo."""
    vaz, peso, soma, sem, dorm = [], 0, 0.0, 0, 0
    for w in janelas:
        k = w["kpm"]
        medidas = [c["thp_mbps"] for c in k["cells"] if c.get("thp_mbps") is not None]
        if medidas:
            vaz.append(sum(medidas))
        for u in k.get("ues", []):
            if u.get("delay_ms") is not None and u.get("rx_packets"):
                peso += u["rx_packets"]
                soma += u["delay_ms"] * u["rx_packets"]
        sem = max(sem, sum(1 for u in k.get("ues", []) if not u.get("connected")))
        dorm = max(dorm, sum(1 for c in k["cells"] if c.get("sleeping")))
    return {"vazao": fmean(vaz) if vaz else None, "atraso": soma / peso if peso else None, "sem": sem, "dorm": dorm}


def medir(janelas: List[Dict[str, Any]]) -> Dict[str, Any]:
    m = kpm_resumo(janelas)
    props = [p for w in janelas for p in w["proposals"]]
    acoes = [a for w in janelas for a in w["actions"]]
    res = [r for w in janelas for r in (w["decision"].get("resolutions") or [])]
    rec = [r for w in janelas for r in (w["decision"].get("rejections") or [])]
    tempos = [w["decision"]["decision_wall_ms"] for w in janelas if w["decision"].get("decision_wall_ms") is not None]
    n2 = [r for r in res if r.get("level") == "N2"]
    m.update(props=len(props), por_xapp=Counter((p["xapp_id"], p["parameter"]) for p in props), acoes=len(acoes),
             por_param=Counter(a["parameter"] for a in acoes), conflitos=len(res),
             tipos=Counter(r["conflict_type"] for r in res), recusas=len(rec),
             motivos=Counter(r["reason"] for r in rec), n2=len(n2),
             n2_mappo=sum(1 for r in n2 if not r.get("fallback_reason")),
             tempo=fmean(tempos) if tempos else None)
    return m


def _periodo_ts(run: Path) -> Optional[Tuple[str, str, str]]:
    """(porta, início, fim) da execução com o Traffic Steering; None sem ele."""
    log = run / "logs" / "xapp_traffic_steering.log"
    if not log.exists():
        return None
    with open(log, encoding="utf-8", errors="replace") as fh:
        inicio_log = "".join(x for _, x in zip(range(50), fh))
    achou = re.search(r"porta RMR em uso: (\d+)", inicio_log) or re.search(r"listening on port (\d+)", inicio_log)
    porta = achou.group(1) if achou else ""
    man = run / "execution_manifest.json"
    if man.exists():
        m = json.loads(man.read_text(encoding="utf-8"))
        return porta, m["started_at_utc"][:19], m["finished_at_utc"][:19]
    inicio = min(f.stat().st_mtime for f in run.rglob("*") if f.is_file())
    return porta, datetime.fromtimestamp(inicio, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"), "9999"


def mesma_porta(run: Path) -> List[str]:
    """Execuções que rodaram ao mesmo tempo com o Traffic Steering na mesma porta RMR: as mensagens se misturam."""
    eu = _periodo_ts(run)
    if eu is None:
        return []
    prefixo = run.name.split("_S")[0].split("_G")[0]
    out = []
    for o in run.parent.glob(prefixo + "_*"):
        p = _periodo_ts(o) if o != run else None
        if p and p[0] == eu[0] and p[1] < eu[2] and eu[1] < p[2]:
            out.append(o.name)
    return sorted(out)


def carregar(run: Path) -> Dict[str, Any]:
    with open(run / "raw" / "closed_loop_log.jsonl", encoding="utf-8") as fh:
        linhas = [json.loads(x) for x in fh]
    return {"mistura": mesma_porta(run), "cab": linhas[0], "janelas": [x for x in linhas if x.get("type") == "window"]}


def dividir(janelas: List[Dict[str, Any]], c0: float, c1: float) -> Dict[str, List[Dict[str, Any]]]:
    return {"antes": [w for w in janelas if w["t"] <= c0 + 1e-9],
            "durante": [w for w in janelas if c0 + 1e-9 < w["t"] <= c1 + 1e-9],
            "depois": [w for w in janelas if w["t"] > c1 + 1e-9]}


# --------------------------------------------------------------------------- textos
def descrever(braco: str, m: Dict[str, Any], ant: Optional[Dict[str, Any]]) -> str:
    f = []
    if not m["props"]:
        f.append("Nenhuma xApp pediu mudança nesta fase.")
    else:
        pedidos = [f"{nome_xapp(x)} pediu {plural(n, 'vez', 'vezes')} {PARAM_TXT.get(p, p)}"
                   for (x, p), n in m["por_xapp"].most_common()]
        f.append(f"As xApps fizeram {plural(m['props'], 'pedido', 'pedidos')}: {lista(pedidos)}.")
        if braco == "B0":
            f.append("Sem coordenação, ninguém verifica se os pedidos se contradizem; "
                     f"{foram(m['acoes'])} para a rede.")
        else:
            if m["conflitos"]:
                tipos = [f"{n} do tipo {CONFLITO_TXT.get(t, (t, ''))[0]}" for t, n in m["tipos"].most_common()]
                f.append(f"A RDL encontrou {plural(m['conflitos'], 'conflito', 'conflitos')} ({lista(tipos)}).")
            else:
                f.append("A RDL não encontrou conflito entre eles.")
            f.append(f"{foram(m['acoes']).capitalize()} para a rede"
                     + (f" e {plural(m['recusas'], 'pedido foi recusado', 'pedidos foram recusados')}: "
                        + lista([f"{n} {MOTIVO_TXT.get(r, r)}" for r, n in m["motivos"].most_common()])
                        if m["recusas"] else "") + ".")
            if m["n2"]:
                volta = m["n2"] - m["n2_mappo"]
                f.append(f"Dos conflitos, {m['n2']} " + ("foi enviado" if m["n2"] == 1 else "foram enviados")
                         + f" à RDL-N2: o MAPPO decidiu {m['n2_mappo']} e {volta} "
                         + ("voltou" if volta == 1 else "voltaram") + " para as regras da RDL-N1.")
    f.append(f"Na rede, a vazão total média foi {num(m['vazao'], 1, ' Mb/s')} e o atraso médio, {num(m['atraso'], 1, ' ms')}.")
    if ant and ant["vazao"] and m["vazao"] is not None and ant["atraso"] and m["atraso"] is not None:
        var = lambda a, b: (b - a) / a * 100  # noqa: E731
        sinal = lambda x: ("ficou praticamente igual" if abs(x) < 2 else  # noqa: E731
                           f"{'subiu' if x > 0 else 'caiu'} {num(abs(x), 0, ' %')}")
        f.append(f"Em relação à fase anterior, a vazão {sinal(var(ant['vazao'], m['vazao']))} e o atraso "
                 f"{sinal(var(ant['atraso'], m['atraso']))}.")
    if m["sem"]:
        f.append(f"No pior instante, {plural(m['sem'], 'usuário ficou', 'usuários ficaram')} sem conexão.")
    if m["dorm"]:
        f.append(f"Até {plural(m['dorm'], 'célula dormiu', 'células dormiram')} nesta fase.")
    return " ".join(f)


def tabela(med: Dict[str, Dict[str, Any]]) -> str:
    linhas = (("Pedidos das xApps", lambda b, m: m["props"]),
              ("Conflitos detectados", lambda b, m: "não detecta" if b == "B0" else m["conflitos"]),
              ("Pedidos recusados", lambda b, m: "não recusa" if b == "B0" else m["recusas"]),
              ("Ações aplicadas", lambda b, m: m["acoes"]), ("Handovers aplicados", lambda b, m: m["por_param"]["HANDOVER"]),
              ("Vazão total média (Mb/s)", lambda b, m: num(m["vazao"])), ("Atraso médio (ms)", lambda b, m: num(m["atraso"])),
              ("Máximo de UEs sem conexão", lambda b, m: m["sem"]), ("Máximo de células dormindo", lambda b, m: m["dorm"]),
              ("Tempo médio da decisão (ms)", lambda b, m: "–" if b == "B0" else num(m["tempo"])))
    out = "<table><tr><th>Medida</th>" + "".join(f"<th class='n'><i style='background:{COR[b]}'></i>{b}</th>" for b in med) + "</tr>"
    for nome, fn in linhas:
        out += f"<tr><td>{nome}</td>" + "".join(f"<td class='n'>{fn(b, m)}</td>" for b, m in med.items()) + "</tr>"
    return out + "</table>"


def passo_a_passo(braco: str, janelas: List[Dict[str, Any]], c0: float, c1: float, cen: str, pasta: Path) -> str:
    """O primeiro conflito do braço, com os pedidos, o motivo, a decisão e o que o KPM mostrou em volta."""
    i = next((k for k, w in enumerate(janelas) if w["decision"].get("resolutions")), None)
    if i is None:
        return ""
    w = janelas[i]
    r = w["decision"]["resolutions"][0]
    por_id = {p["id"]: p for x in janelas[:i + 1] for p in x["proposals"]}
    agora = {p["id"] for p in w["proposals"]}
    tipo, expl = CONFLITO_TXT.get(r["conflict_type"], (r["conflict_type"], ""))
    venc = set(r["winners"])
    onde = "antes da janela prevista" if w["t"] <= c0 else "dentro da janela prevista" if w["t"] <= c1 else "depois da janela prevista"
    lados = []
    for a in r["involved"]:
        p = por_id.get(a)
        if p is None:
            lados.append(f"<li>{esc(a)} (ação anterior, sem detalhe nesta execução)</li>")
            continue
        estado = "pedido novo" if a in agora else f"ação já em vigor, pedida em t = {num(p['t'])} s"
        lados.append(f"<li><b>{esc(nome_xapp(p['xapp_id']))}</b>: {esc(acao_txt(p))} (prioridade {p['priority']:g}; {estado}). "
                     f"{'Aceita' if a in venc else 'Não aceita'} nesta análise.</li>")
    todas = all(a in venc for a in r["involved"])
    por_que = ("A regra concluiu que as ações podem conviver e manteve todas. Detectar um conflito não obriga a recusar: "
               "às vezes a melhor saída é aceitar os dois lados." if todas else
               "A regra concluiu que as ações não deviam valer juntas e ficou com o conjunto de maior pontuação.")
    if r.get("level") == "N2":
        rota = f"Foi enviado à RDL-N2 (motivo registrado: <code>{esc(r.get('route_reason'))}</code>). "
        rota += (f"O MAPPO não decidiu (<code>{esc(r['fallback_reason'])}</code>), e a decisão voltou para a regra "
                 f"{esc(r['strategy'])} da RDL-N1." if r.get("fallback_reason") else "O MAPPO decidiu este caso.")
    else:
        rota = f"Foi decidido pela regra {esc(r['strategy'])} da RDL-N1."
    antes, depois = kpm_resumo(janelas[max(0, i - 4):i + 1]), kpm_resumo(janelas[i + 1:i + 6])
    caiu = [x for x in w["decision"].get("rejections") or [] if x["action_id"] in venc & agora]
    nota = (" O pedido passou nesta análise, mas foi recusado em outra etapa da mesma janela: "
            + lista(sorted({MOTIVO_TXT.get(x["reason"], x["reason"]) for x in caiu})) + ".") if caiu else ""
    aplicadas = [acao_txt(a) for a in w["actions"]]
    img = f"{braco}/4_primeiro_conflito_rdl.png"
    return (f"<h3>Braço {braco}: primeiro conflito, em t = {num(w['t'])} s ({onde})</h3><ol class='passos'>"
            f"<li><b>Os pedidos.</b><ul>{''.join(lados)}</ul></li>"
            f"<li><b>Por que é conflito.</b> É um conflito <b>{tipo}</b>: {expl}.</li>"
            f"<li><b>Quem decide.</b> {rota}</li><li><b>A decisão.</b> {por_que}</li>"
            f"<li><b>O que foi para a rede nesta janela.</b> "
            f"{esc(lista(aplicadas[:6])) + (f' e mais {len(aplicadas) - 6}' if len(aplicadas) > 6 else '') if aplicadas else 'Nada'}.{nota}</li>"
            f"<li><b>O que a rede mostrou em volta.</b> Vazão total de {num(antes['vazao'], 1, ' Mb/s')} (até 1 s antes) para "
            f"{num(depois['vazao'], 1, ' Mb/s')} (1 s depois), e atraso de {num(antes['atraso'], 1, ' ms')} para "
            f"{num(depois['atraso'], 1, ' ms')}. Isso mostra a sequência, não prova que a decisão causou a mudança.</li></ol>"
            + (f"<a href='{img}'><img src='{img}' alt='Tela da decisão do {braco} no primeiro conflito'></a>"
               if (pasta / img).exists() else ""))


# --------------------------------------------------------------------------- gráfico
def serie(janelas: List[Dict[str, Any]], campo: str) -> List[Tuple[float, float]]:
    """Média de cada segundo simulado."""
    grupos: Dict[int, List[Dict[str, Any]]] = {}
    for w in janelas:
        grupos.setdefault(int((w["t"] - 1e-6) // 1), []).append(w)
    pts = [(k + 1.0, kpm_resumo(g)[campo]) for k, g in sorted(grupos.items())]
    return [(t, v) for t, v in pts if v is not None]


def grafico(ident: str, titulo: str, unidade: str, series: Dict[str, List[Tuple[float, float]]], c0: float, c1: float) -> str:
    L, A, e, d, t, b = 900, 250, 62, 70, 12, 36
    pts = [p for s in series.values() for p in s]
    if not pts:
        return ""
    xm, ym = max(p[0] for p in pts), max(p[1] for p in pts) * 1.08 or 1.0
    passo_y = next(m * 10 ** k for k in range(-3, 7) for m in (1, 2, 5) if m * 10 ** k * 5 >= ym)
    ym = passo_y * math.ceil(ym / passo_y)
    X = lambda x: e + x / xm * (L - e - d)  # noqa: E731
    Y = lambda y: A - b - y / ym * (A - b - t)  # noqa: E731
    s = [f"<rect x='{X(c0):.1f}' y='{t}' width='{X(c1) - X(c0):.1f}' height='{A - b - t}' fill='#efefef'/>"
         f"<text x='{(X(c0) + X(c1)) / 2:.1f}' y='{t + 13}' text-anchor='middle'>janela de conflito</text>"]
    for i in range(round(ym / passo_y) + 1):
        y = passo_y * i
        s.append(f"<line x1='{e}' x2='{L - d}' y1='{Y(y):.1f}' y2='{Y(y):.1f}' stroke='#e2e2e2'/>"
                 f"<text x='{e - 8}' y='{Y(y) + 4:.1f}' text-anchor='end'>{num(y, 0 if passo_y >= 1 else 1)}</text>")
    passo = 5 if xm <= 40 else 10
    for x in range(0, int(xm) + 1, passo):
        s.append(f"<text x='{X(x):.1f}' y='{A - 16}' text-anchor='middle'>{x}</text>")
    s.append(f"<text x='{(e + L - d) / 2}' y='{A - 1}' text-anchor='middle'>tempo simulado (s)</text>")
    for br, pp in series.items():
        if pp:
            s.append(f"<polyline fill='none' stroke='{COR[br]}' stroke-width='2' stroke-linejoin='round' stroke-linecap='round' "
                     f"points='{' '.join(f'{X(x):.1f},{Y(y):.1f}' for x, y in pp)}'/>")
    leg = "".join(f"<span><i style='background:{COR[b_]}'></i>{b_}</span>" for b_ in series)
    dados = json.dumps({k: v for k, v in series.items()})
    return (f"<figure class='g'><figcaption><b>{titulo}</b> ({unidade}), média de cada segundo <span class='leg'>{leg}</span></figcaption>"
            f"<svg id='{ident}' viewBox='0 0 {L} {A}' role='img' aria-label='{titulo} por braço ao longo do tempo'>{''.join(s)}"
            f"<line class='cur' y1='{t}' y2='{A - b}' stroke='#666' visibility='hidden'/></svg><div class='dica' hidden></div>"
            f"<script>dica('{ident}',{dados},{e},{L - d},{xm},{L},'{unidade}')</script></figure>")


# --------------------------------------------------------------------------- página
CSS = """body{font:16px/1.6 system-ui,'Segoe UI',sans-serif;color:#191919;background:#fff;max-width:1040px;margin:0 auto;padding:28px}
h1{font-size:28px;line-height:1.25;margin:0 0 6px}h2{font-size:22px;margin:38px 0 8px;padding-top:14px;border-top:1px solid #ddd}h3{font-size:17px;margin:24px 0 6px}
.sub{color:#666}table{border-collapse:collapse;width:100%;font-size:14.5px;margin:12px 0}td,th{padding:6px 9px;border-bottom:1px solid #e2e2e2;text-align:left;vertical-align:top}
.n{text-align:right;font-variant-numeric:tabular-nums}th i,.leg i{display:inline-block;width:14px;height:4px;border-radius:2px;margin-right:6px;vertical-align:middle}
.caixa{background:#f4f6f9;padding:14px 18px;margin:16px 0}.aviso{background:#fff6e0;padding:12px 18px;margin:16px 0}.erro{background:#fde8e6;border-left:5px solid #c62828;padding:12px 18px;margin:16px 0}img{width:100%;height:auto;border:1px solid #ccc}
figure{margin:18px 0;position:relative}figcaption{font-size:14px;color:#444}.leg span{margin-left:12px}svg{width:100%;height:auto}svg text{font-size:12px;fill:#666}
.dica{position:absolute;background:#fff;border:1px solid #bbb;padding:6px 10px;font-size:13px;pointer-events:none;box-shadow:0 2px 6px #0002}
.passos>li{margin:8px 0}code{background:#f0f0f0;padding:1px 4px;font-size:13px;overflow-wrap:anywhere}dt{font-weight:600}dd{margin:0 0 8px}
@media print{h2{break-after:avoid}figure,table,img{break-inside:avoid}a{color:inherit;text-decoration:none}}"""
JS = """function dica(id,s,e,d,xm,L,u){const g=document.getElementById(id),q=g.nextElementSibling,c=g.querySelector('.cur');
g.addEventListener('pointermove',v=>{const r=g.getBoundingClientRect(),px=(v.clientX-r.left)*L/r.width,t=Math.round((px-e)/(d-e)*xm);if(t<1||t>xm){sair();return}
const x=e+t/xm*(d-e);c.setAttribute('x1',x);c.setAttribute('x2',x);c.setAttribute('visibility','visible');q.hidden=false;
q.textContent='t = '+t+' s  |  '+Object.keys(s).map(b=>{const p=s[b].find(a=>a[0]==t);return b+': '+(p?p[1].toFixed(1).replace('.',','):'não medido')}).join('  |  ')+' '+u;
q.style.left=Math.min(v.clientX-r.left+12,r.width-330)+'px';q.style.top=(v.clientY-r.top+34)+'px'});function sair(){c.setAttribute('visibility','hidden');q.hidden=true}g.addEventListener('pointerleave',sair)}"""


def grupos_iguais(dados: Dict[str, Any]) -> List[List[str]]:
    """Braços com as mesmas medições da rede em todas as janelas."""
    grupos: List[List[str]] = []
    for b, x in dados.items():
        kpm = [w["kpm"] for w in x["janelas"]]
        g = next((g for g in grupos if [w["kpm"] for w in dados[g[0]]["janelas"]] == kpm), None)
        g.append(b) if g else grupos.append([b])
    return [g for g in grupos if len(g) > 1]


def texto_iguais(dados: Dict[str, Any], total: Dict[str, Dict[str, Any]]) -> str:
    out = []
    for g in grupos_iguais(dados):
        if not any(total[b]["props"] for b in g):
            motivo = "nenhuma xApp pediu mudança, então não havia o que decidir"
        elif not any(total[b]["recusas"] for b in g):
            motivo = "todos os pedidos foram aceitos, então a rede recebeu as mesmas ações"
        else:
            motivo = "as decisões diferentes não chegaram a mudar o que a rede mediu"
        out.append(f"<li><b>{lista(g)} tiveram medições idênticas</b> em todas as janelas: {motivo}. Com a mesma semente e as "
                   "mesmas ações, a simulação se repete. Entre eles, este cenário não mostra efeito da RDL.</li>")
    return "".join(out)


def resumo(dados: Dict[str, Any], total: Dict[str, Dict[str, Any]], c0: float, c1: float) -> str:
    it = []
    if not any(m["props"] for m in total.values()):
        it.append("Nenhuma xApp pediu mudança em nenhum braço. O conflito previsto no roteiro não surgiu, porque em malha "
                  "fechada as xApps só agem quando as medições da rede pedem.")
    else:
        it.append("Pedidos das xApps: " + "; ".join(f"{b}, {m['props']}" for b, m in total.items())
                  + (". A diferença entre os braços não pode ser atribuída à RDL: veja o alerta acima."
                     if any(x["mistura"] for x in dados.values()) else
                     ". Os números podem diferir porque cada decisão muda a rede, e a rede muda o próximo pedido."))
        com = [(b, m) for b, m in total.items() if b != "B0"]
        if com:
            it.append("Conflitos detectados: " + "; ".join(f"{b}, {m['conflitos']}" for b, m in com)
                      + ". O B0 não tem quem os detecte.")
        ts = [(b, [w["t"] for w in x["janelas"] if w["decision"].get("resolutions")]) for b, x in dados.items()]
        fora = [f"{b}, {sum(1 for t in v if t <= c0)} de {len(v)}" for b, v in ts if any(t <= c0 for t in v)]
        if fora:
            it.append(f"Janelas com conflito antes de t = {c0:g} s: {'; '.join(fora)}. A disputa começou antes do horário do roteiro.")
        it.append("Ações que chegaram à rede: " + "; ".join(f"{b}, {m['acoes']}" for b, m in total.items()) + ".")
    for nome, campo, u in (("Vazão total média", "vazao", " Mb/s"), ("Atraso médio", "atraso", " ms")):
        it.append(f"{nome} na execução inteira: " + "; ".join(f"{b}, {num(m[campo], 1, u)}" for b, m in total.items()) + ".")
    return "<ul>" + texto_iguais(dados, total) + "".join(f"<li>{x}</li>" for x in it) + "</ul>"


def relatorio(cen: str, spec: Dict[str, Any], dados: Dict[str, Any], pasta: Path) -> str:
    c0, c1 = spec["conflict_window_s"]
    titulo, historia, observar = HISTORIA[cen]
    partes = {b: dividir(x["janelas"], c0, c1) for b, x in dados.items()}
    med = {b: {f: medir(w) for f, w in p.items()} for b, p in partes.items()}
    total = {b: medir(x["janelas"]) for b, x in dados.items()}
    fim = max(x["janelas"][-1]["t"] for x in dados.values())
    semente = next(iter(dados.values()))["cab"]["seed"]
    drivers = sorted({d.split(":", 1)[-1] for x in dados.values() for d in x["cab"].get("drivers", [])}
                     | {p["xapp_id"] for x in dados.values() for w in x["janelas"] for p in w["proposals"]})
    falta = [b for b in BRACOS if b not in dados]
    principal = "N12" if "N12" in dados else next(reversed(dados))
    mist = {b: x["mistura"] for b, x in dados.items() if x["mistura"]}
    alerta = "" if not mist else (
        "<div class='erro'><b>Não use estes números para comparar os braços.</b> Nas execuções "
        f"{lista(list(mist))}, o Traffic Steering rodou ao mesmo tempo que o de outra execução, na mesma porta de rede. As mensagens "
        "de uma simulação podiam chegar à outra, e parte dos handovers pode ter vindo de dados de outra rede, ou deixado de "
        "acontecer. O relatório mostra como ler o cenário, mas as diferenças entre braços não são efeito comprovado da RDL."
        "<details><summary>Execuções simultâneas</summary>"
        + "".join(f"<p>{b}: {', '.join(v)}</p>" for b, v in mist.items()) + "</details></div>")
    h = [f"<!DOCTYPE html><html lang='pt-BR'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
         f"<title>{cen}: {titulo}</title><style>{CSS}</style><script>{JS}</script></head><body>"
         f"<h1>{cen}: {titulo}</h1><p class='sub'>O que acontece antes, durante e depois da janela de conflito. Campanha cl_pr11, "
         f"semente {semente}, {num(fim)} s simulados, braços {lista(list(dados))}.</p>", alerta,
         f"<div class='caixa'><b>O que aconteceu, em resumo</b>{resumo(dados, total, c0, c1)}</div>",
         "<div class='aviso'><b>Como usar este relatório.</b> Ele descreve uma execução real por braço, em rede simulada (ns-3). "
         "Serve para entender o cenário e conferir a evolução. Não diz qual braço é melhor: isso depende das 5 sementes e da "
         "análise definida no pré-registro 11, feita só no fim da campanha."
         + (f" Ainda sem execução concluída: {lista(falta)}." if falta else "") + "</div>",
         f"<h2>1. A situação</h2><p>{historia}</p><p><b>O que observar:</b> {observar}</p>"
         f"<p class='sub'>Descrição técnica do catálogo: {esc(spec.get('summary'))}</p>"
         "<p>O catálogo foi escrito para a malha aberta, em que os pedidos têm hora marcada. Aqui a malha é fechada: as xApps leem as "
         "medições e decidem sozinhas quando pedir. Por isso os pedidos podem diferir do texto do catálogo, e o conflito pode aparecer "
         f"em outro momento. A janela de {c0:g} a {c1:g} s é mantida como referência para comparar os braços no mesmo intervalo.</p>",
         "<h2>2. Quem participa</h2><table><tr><th>xApp</th><th>O que ela quer</th></tr>"
         + "".join(f"<tr><td>{esc(nome_xapp(d))}</td><td>{esc(XAPP_TXT.get(d, ('', 'sem descrição'))[1])}</td></tr>" for d in drivers)
         + "</table><table><tr><th>Braço</th><th>Como as decisões são tomadas</th></tr>"
         + "".join(f"<tr><td>{b}</td><td>{BRACO_TXT[b]}</td></tr>" for b in dados) + "</table>",
         "<h2>3. A evolução no tempo</h2><p>A faixa cinza é a janela de conflito. Passe o cursor para ver os valores. "
         "Onde só se vê uma linha, os braços tiveram o mesmo resultado e as linhas estão sobrepostas.</p>",
         grafico("gv", "Vazão total da rede", "Mb/s", {b: serie(x["janelas"], "vazao") for b, x in dados.items()}, c0, c1),
         grafico("ga", "Atraso médio dos pacotes", "ms", {b: serie(x["janelas"], "atraso") for b, x in dados.items()}, c0, c1),
         "<h3>Como ler as cinco telas</h3><table>" + "".join(f"<tr><td><b>{a}</b></td><td>{b}</td></tr>" for a, b in TELAS)
         + "</table><p>As telas foram refeitas do registro da execução pelo mesmo programa dos terminais ao vivo. O rodapé traz o nome da "
         "execução e o commit, para conferência.</p>"]
    limites = {"antes": f"t = 0 a {c0:g} s", "durante": f"t = {c0:g} a {c1:g} s", "depois": f"t = {c1:g} a {num(fim)} s"}
    intro = {"antes": "É a referência: como a rede funciona antes do período de comparação. O primeiro segundo inclui a subida do tráfego.",
             "durante": "É o intervalo em que o roteiro do cenário concentra a disputa, e o usado nas comparações da campanha.",
             "depois": "Mostra o que ficou: se a rede voltou ao que era, melhorou ou continuou afetada pelas ações."}
    for i, (f, nome) in enumerate(FASES):
        h.append(f"<h2>{4 + i}. {nome} ({limites[f]})</h2><p>{intro[f]}</p>")
        fase = {b: m[f] for b, m in med.items()}
        ant = {"antes": None, "durante": "antes", "depois": "durante"}[f]
        h += [f"<p><b>{b}.</b> {descrever(b, m, med[b][ant] if ant else None)}</p>" for b, m in fase.items()]
        h.append(tabela(fase))
        img = f"{principal}/{IMAGEM[f]}_painel.png"
        outros = [f"<a href='{b}/{IMAGEM[f]}_painel.png'>{b}</a>" for b in dados if b != principal]
        h.append(f"<figure><a href='{img}'><img src='{img}' alt='Cinco telas do braço {principal}, {nome.lower()}'></a><figcaption>"
                 f"As cinco telas do {principal} no fim desta fase. Outros braços: {', '.join(outros) or 'nenhum'}.</figcaption></figure>")
    passos = [passo_a_passo(b, x["janelas"], c0, c1, cen, pasta) for b, x in dados.items() if b != "B0"]
    h.append("<h2>7. Um conflito, passo a passo</h2>" + ("".join(passos) if any(passos) else
             "<p>Nenhum conflito foi detectado nas execuções deste cenário, então não há caso a detalhar.</p>"))
    h.append("<h2>8. Comparação das três fases</h2><table><tr><th>Braço</th><th class='n'>Vazão antes</th><th class='n'>durante</th>"
             "<th class='n'>depois</th><th class='n'>Atraso antes</th><th class='n'>durante</th><th class='n'>depois</th></tr>"
             + "".join(f"<tr><td>{b}</td>" + "".join(f"<td class='n'>{num(m[f][c])}</td>" for c in ("vazao", "atraso") for f, _ in FASES)
                       + "</tr>" for b, m in med.items()) + "</table><p class='sub'>Vazão em Mb/s e atraso em ms, do KPM de cada janela. "
             "O atraso é ponderado pelos pacotes recebidos: pacote perdido não entra na conta.</p>")
    h.append("<h2>9. Cuidados ao apresentar</h2><ul><li>É uma semente por braço. Uma diferença aqui pode não se repetir nas outras.</li>"
             "<li>A rede é simulada; não há rádio físico, e a cadeia E2 desta malha é reproduzida pelo orquestrador.</li>"
             "<li>Conflito detectado não é erro da rede: é um pedido que precisou ser analisado.</li>"
             "<li>Menos ações ou menos conflitos não significa, sozinho, um resultado melhor. Veja também a vazão, o atraso e os usuários sem conexão.</li></ul>")
    h.append("<h2>10. Glossário</h2><dl>" + "".join(f"<dt>{a}</dt><dd>{b}</dd>" for a, b in GLOSSARIO) + "</dl>")
    h.append("<h2>11. Origem dos dados</h2><table><tr><th>Braço</th><th>Execução</th><th>Commit</th></tr>")
    for b in dados:
        o = json.loads((pasta / b / "origem.json").read_text(encoding="utf-8"))
        h.append(f"<tr><td>{b}</td><td><code>{esc(o['run_id'])}</code></td><td><code>{esc(str(o['repo_git_sha'])[:8])}</code></td></tr>")
    h.append("</table></body></html>")
    return "\n".join(h)


def gerar(saida: Path, runs: Path, catalogo: Dict[str, Any], cenarios: Optional[List[str]] = None) -> List[Path]:
    feitos = []
    for pasta in sorted(p for p in saida.iterdir() if p.is_dir() and p.name in HISTORIA):
        if cenarios and pasta.name not in cenarios:
            continue
        dados = {}
        for b in BRACOS:
            o = pasta / b / "origem.json"
            if o.exists():
                dados[b] = carregar(runs / json.loads(o.read_text(encoding="utf-8"))["run_id"])
        if not dados:
            continue
        destino = pasta / f"RELATORIO_{pasta.name}.html"
        destino.write_text(relatorio(pasta.name, catalogo[pasta.name], dados, pasta), encoding="utf-8")
        feitos.append(destino)
    return feitos


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--saida", type=Path, required=True)
    ap.add_argument("--runs", type=Path, default=ROOT / "experiments" / "runs")
    ap.add_argument("--cenarios", nargs="+")
    args = ap.parse_args(argv)
    catalogo = json.loads((ROOT / "simulations/ns3/conflicts/catalog.json").read_text(encoding="utf-8"))["scenarios"]
    for p in gerar(args.saida, args.runs, catalogo, args.cenarios):
        print(p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
