#!/usr/bin/env python3
# Autor: George Barbosa
"""
Capturas das cinco abas da malha fechada (RAN, RDL, cadeia E2, A1 e grafo) por cenário, para conferência e
apresentações.

Cada imagem é a tela que ``cl_live.py`` mostra, refeita a partir do registro da execução real: as mesmas funções
das abas leem o mesmo arquivo e param no instante escolhido. Não é foto da tela, e isso vai escrito no rodapé, junto
com o run_id e o commit. Nada é calculado nem completado aqui, e as execuções só são lidas.

Momentos, pela janela de conflito do catálogo: 1_antes (até o início), 2_durante (até o fim dela) e 3_final (fim da
execução). Em malha fechada o conflito pode aparecer fora dessa janela: 4_primeiro_conflito é o instante em que a RDL
detectou o primeiro, quando houve. Saída, por execução com SUCCESS:

  <saida>/<cenário>/<braço>/{1_antes,2_durante,3_final,4_primeiro_conflito}_{painel,ran,rdl,e2,a1,grafo}.png
  <saida>/<cenário>/<braço>/{ran,rdl,e2,a1,grafo}.txt    a aba inteira, para conferência
  <saida>/<cenário>/RELATORIO_<cenário>.html             relatório didático (relatorio_cenarios.py)
  <saida>/index.html                                     todos os painéis, por cenário e braço

Uso (precisa do Pillow):
  python scripts/observe/capturas_cenarios.py --saida DIR [--prefixo cl_pr11_] [--semente 17001]
      [--bracos B0 B3 N12 N12G] [--runs DIR] [--acompanhar SEGUNDOS]
Retomável: execução já capturada é pulada. ``--acompanhar`` repete a busca até ser encerrado.
"""
from __future__ import annotations

import argparse
import contextlib
import html
import json
import re
import sys
import textwrap
import time
import types
from pathlib import Path
from typing import Dict, List, Tuple

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import cl_live  # noqa: E402
import relatorio_cenarios  # noqa: E402

ABAS = (("ran", "RAN simulada"), ("rdl", "RDL: decisão"), ("e2", "Cadeia E2"), ("a1", "rApps e A1"),
        ("grafo", "Grafo de conhecimento"))
MOMENTOS = (("1_antes", "antes da janela de conflito"), ("2_durante", "fim da janela de conflito"),
            ("3_final", "depois da janela, fim da execução"))
PRIMEIRO = ("4_primeiro_conflito", "primeiro conflito detectado")
FONTE = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono{}.ttf"
FUNDO, BARRA, TEXTO, FRACO = "#11151c", "#252c38", "#e2e6ec", "#98a3b3"
CORES = ((re.compile(r"^── "), "#7cc7ff"), (re.compile(r"ação na RAN|Control Request"), "#8be09a"),
         (re.compile(r"recusas por motivo|Failure|sem resposta|→ NÃO"), "#ffa48f"),
         (re.compile(r"resolução:"), "#ffd479"))


class _Fim(Exception):
    """Fim do registro: a aba ao vivo esperaria por novas linhas."""


class _UmaExecucao:
    """Faz o papel do ``cl_live.Seguidor`` para uma execução já gravada."""

    def __init__(self, run: Path, arquivo: str):
        self.run, self.arquivo, self.t = run, run / "raw" / arquivo, 0.0

    def novas_linhas(self):
        with open(self.arquivo, encoding="utf-8") as fh:
            for linha in fh:
                r = json.loads(linha)
                self.t = float(r.get("t", self.t) or 0.0)
                yield self.run, r


def linhas_da_aba(run: Path, aba: str, cada: float = 1.0) -> List[Tuple[float, str]]:
    """Linhas que a aba mostra, com o instante simulado do registro que gerou cada uma."""
    arquivo, funcao = cl_live.ABAS[aba]
    if not (run / "raw" / arquivo).exists():
        return []
    seguidor = _UmaExecucao(run, arquivo)
    linhas: List[Tuple[float, str]] = []

    class Saida:
        def write(self, texto):
            linhas.extend((seguidor.t, parte) for parte in texto.split("\n") if parte.strip())

        def flush(self):
            pass

    def parar(_s):
        raise _Fim

    original = cl_live.time
    cl_live.time = types.SimpleNamespace(sleep=parar, time=time.time, strftime=time.strftime)
    try:
        with contextlib.redirect_stdout(Saida()):
            funcao(seguidor, cada)
    except _Fim:
        pass
    finally:
        cl_live.time = original
    return linhas


def _quebrar(linhas: List[str], colunas: int) -> List[Tuple[str, str]]:
    out = []
    for linha in linhas:
        cor = next((c for padrao, c in CORES if padrao.search(linha)), TEXTO)
        partes = textwrap.wrap(linha, colunas, subsequent_indent=" " * 4, drop_whitespace=False,
                               replace_whitespace=False) or [""]
        out += [(p, cor) for p in partes]
    return out


def desenhar(titulo: str, linhas: List[str], rodape: str, colunas: int, altura: int, corpo: int = 16) -> Image.Image:
    """Uma tela: barra de título, as últimas linhas que cabem e o rodapé de proveniência."""
    fonte, negrito = ImageFont.truetype(FONTE.format(""), corpo), ImageFont.truetype(FONTE.format("-Bold"), corpo)
    pequena = ImageFont.truetype(FONTE.format(""), max(10, corpo - 4))
    passo, margem = int(corpo * 1.4), corpo
    largura = int(fonte.getlength("M") * colunas) + 2 * margem
    total = altura * passo + 2 * margem + 2 * passo + passo
    img = Image.new("RGB", (largura, total), FUNDO)
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, largura, int(passo * 1.7)), fill=BARRA)
    d.text((margem, passo * 0.35), titulo, font=negrito, fill=TEXTO)
    y = int(passo * 1.7) + margem // 2
    visiveis = _quebrar(linhas, colunas)[-altura:] or [("(a aba não mostrou nada até este instante)", FRACO)]
    for texto, cor in visiveis:
        d.text((margem, y), texto, font=fonte, fill=cor)
        y += passo
    d.text((margem, total - passo), rodape, font=pequena, fill=FRACO)
    return img


def painel(telas: List[Image.Image], info: Image.Image) -> Image.Image:
    """As cinco abas e o quadro de identificação em duas colunas e três linhas."""
    celulas, vao = [*telas, info], 12
    w, h = max(c.width for c in celulas), max(c.height for c in celulas)
    img = Image.new("RGB", (2 * w + 3 * vao, 3 * h + 4 * vao), "#05070a")
    for i, c in enumerate(celulas):
        img.paste(c, (vao + (i % 2) * (w + vao), vao + (i // 2) * (h + vao)))
    return img


def capturar(run: Path, destino: Path, spec: Dict) -> None:
    man = json.loads((run / "execution_manifest.json").read_text(encoding="utf-8"))
    with open(run / "raw" / "closed_loop_log.jsonl", encoding="utf-8") as fh:
        cab = json.loads(fh.readline())
        conflito = next((r["t"] for r in map(json.loads, fh)
                         if r.get("type") == "window" and (r["decision"].get("resolutions") or [])), None)
    abas = {a: linhas_da_aba(run, a) for a, _ in ABAS}
    c0, c1 = spec["conflict_window_s"]
    fim = max((t for ls in abas.values() for t, _ in ls), default=0.0)
    cortes = {"1_antes": float(c0), "2_durante": float(c1), "3_final": float("inf")}
    momentos = list(MOMENTOS)
    if conflito is not None:
        cortes[PRIMEIRO[0]] = float(conflito)
        momentos.append(PRIMEIRO)
    destino.mkdir(parents=True, exist_ok=True)
    for a, _ in ABAS:
        (destino / f"{a}.txt").write_text("\n".join(x for _, x in abas[a]) + "\n", encoding="utf-8")
    rotulo = cl_live.rotulo(run)
    rodape = f"Tela refeita do registro real | {run.name} | commit {str(man.get('repo_git_sha'))[:8]}"
    for momento, nome in momentos:
        ate = cortes[momento]
        quando = f"t = {fim if ate == float('inf') else ate:g} s"
        telas = []
        for a, titulo in ABAS:
            vistas = [x for t, x in abas[a] if t <= ate + 1e-9]
            cabeca = f"{titulo}  |  {rotulo}  |  {nome}, {quando}"
            desenhar(cabeca, vistas, rodape, 150, 34).save(destino / f"{momento}_{a}.png", optimize=True)
            telas.append(desenhar(f"{titulo}  |  {quando}", vistas, rodape, 112, 18))
        resumo = [f"Cenário {cab['scenario']}, braço {cab['baseline']}, semente {cab['seed']}",
                  f"Momento: {nome} ({quando})", f"Janela de conflito: {c0:g} a {c1:g} s",
                  f"Resumo: {spec.get('summary') or '–'}", f"Programa ns-3: {spec.get('ns3')}",
                  f"xApps: {', '.join(cab.get('drivers', []))}", f"Início: {man.get('started_at_utc')}",
                  f"Fim: {man.get('finished_at_utc')}", f"Status: {man.get('run_status')}",
                  "Malha fechada nativa (ns-3 simulado, sem RAN física)"]
        info = desenhar("Identificação", resumo, rodape, 112, 18)
        painel(telas, info).save(destino / f"{momento}_painel.png", optimize=True)
    # gravado por último: marca a captura como completa
    (destino / "origem.json").write_text(json.dumps(
        {"run_id": run.name, "repo_git_sha": man.get("repo_git_sha"), "conflict_window_s": [c0, c1], "fim_s": fim,
         "primeiro_conflito_s": conflito,
         "action_schedule_sha256": man.get("action_schedule_sha256"), "run_status": man.get("run_status")},
        indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _ordem(nome: str) -> Tuple[str, int]:
    return ("0" if nome[0] == "S" else "1", int(nome[1:]))


def indice(saida: Path, catalogo: Dict) -> None:
    partes = ["<!DOCTYPE html><html lang='pt-BR'><meta charset='utf-8'><title>Capturas por cenário</title>"
              "<style>body{font:15px system-ui;background:#f5f6f8;color:#1c2430;margin:24px}img{width:100%;border:1px "
              "solid #ccd}.l{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}nav a{margin-right:10px}"
              "figure{margin:0}figcaption{font-size:13px}</style><h1>Capturas por cenário</h1>"
              "<p>Telas refeitas do registro das execuções reais. Clique para ampliar.</p>"]
    cenarios = sorted({p.parent.parent.name for p in saida.glob("*/*/origem.json")}, key=_ordem)
    partes.append("<nav>" + "".join(f"<a href='#{s}'>{s}</a>" for s in cenarios) + "</nav>")
    for s in cenarios:
        partes.append(f"<h2 id='{s}'>{s}: {html.escape(str(catalogo[s].get('summary') or ''))}</h2>"
                      f"<p><a href='{s}/RELATORIO_{s}.html'>Relatório: antes, durante e depois</a></p>")
        for braco in sorted(p.parent.name for p in (saida / s).glob("*/origem.json")):
            partes.append(f"<h3>{braco}</h3><div class='l'>")
            for m, nome in MOMENTOS:
                base = f"{s}/{braco}/{m}"
                abas = " ".join(f"<a href='{base}_{a}.png'>{a}</a>" for a, _ in ABAS)
                partes.append(f"<figure><a href='{base}_painel.png'><img loading='lazy' src='{base}_painel.png' "
                              f"alt='{s} {braco} {nome}'></a><figcaption>{nome}: {abas}</figcaption></figure>")
            partes.append("</div>")
    (saida / "index.html").write_text("\n".join(partes), encoding="utf-8")


def rodada(args, catalogo: Dict) -> int:
    novas, cenarios = 0, set()
    for run in sorted(args.runs.glob(f"{args.prefixo}*_seed{args.semente}")):
        cenario, braco, _ = cl_live.rotulo(run).split("·")
        man = run / "execution_manifest.json"
        if braco not in args.bracos or cenario not in catalogo or not man.exists() or "_rep" in run.name:
            continue
        destino = args.saida / cenario / braco
        if (destino / "origem.json").exists():
            continue
        try:
            if json.loads(man.read_text(encoding="utf-8")).get("run_status") != "SUCCESS":
                continue
            capturar(run, destino, catalogo[cenario])
        except (json.JSONDecodeError, FileNotFoundError) as exc:   # execução sendo fechada: fica para a próxima
            print(f"{run.name}: adiada ({exc})", flush=True)
            continue
        novas += 1
        cenarios.add(cenario)
        print(f"[{time.strftime('%F %T')}] {cenario} {braco}: capturado", flush=True)
    if novas:
        relatorio_cenarios.gerar(args.saida, args.runs, catalogo, sorted(cenarios))
        indice(args.saida, catalogo)
    return novas


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--saida", type=Path, required=True)
    ap.add_argument("--prefixo", default="cl_pr11_")
    ap.add_argument("--semente", type=int, default=17001)
    ap.add_argument("--bracos", nargs="+", default=["B0", "B3", "N12", "N12G"])
    ap.add_argument("--runs", type=Path, default=cl_live.RUNS)
    ap.add_argument("--acompanhar", type=float, default=0.0, metavar="S", help="repete a busca a cada S segundos")
    args = ap.parse_args(argv)
    args.saida.mkdir(parents=True, exist_ok=True)
    catalogo = json.loads((ROOT / "simulations" / "ns3" / "conflicts" / "catalog.json")
                          .read_text(encoding="utf-8"))["scenarios"]
    while True:
        novas = rodada(args, catalogo)
        if args.acompanhar <= 0:
            print(f"{novas} execução(ões) capturada(s) em {args.saida}")
            return 0
        time.sleep(args.acompanhar)


if __name__ == "__main__":
    sys.exit(main())
