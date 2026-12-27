#!/usr/bin/env bash
# Campanha do pré-registro 30 (docs/preregistros/30_encaminhamento_por_alcance.md): N12A, o encaminhamento por alcance,
# contra o N12. S6E com 8, 10 e 12 xApps, sementes 30001 a 30005: ímpares na fila 1, pares na 2. Os dois braços de uma
# semente rodam na mesma fila e na mesma implantação; o N12 vai primeiro na fila 1, e o N12A, na fila 2.
# Execução inválida vai para experiments/runs_failed e é repetida uma vez. Cinco falhas param a campanha.
# Uso (Ubuntu do WSL): bash scripts/campanha_pr30.sh <validar|rodar> [degraus]
#   validar: S6Ex10, semente 30000, fora da comparação: N12 na fila 1 e N12A na fila 2
# F2_REPO: pasta da Fase 2 no ramo campanha/pr23-treinada, com as mesmas políticas do pré-registro 23.
# Registro: experiments/campanhas_nori3/pr30/ (rodar de novo retoma de onde parou)
set -uo pipefail
MODO="${1:-}"; DEGRAUS="${2:-S6Ex08 S6Ex10 S6Ex12}"
[[ "$MODO" =~ ^(validar|rodar)$ ]] || { grep -m1 '^# Uso' "$0" >&2; exit 64; }
REPO="$(cd "$(dirname "$0")/.." && pwd)"; cd "$REPO"
export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/config}" NORI=nori3 RDL_LEVEL=N12 PYTHON="${PYTHON:-python3}"
export F2_REPO="${F2_REPO:?pasta da Fase 2 com as políticas do pré-registro 23}"
D="experiments/campanhas_nori3/pr30"; mkdir -p "$D/valores" experiments/runs experiments/runs_failed

exec 9>"$D/trava"; flock -n 9 || { echo "a campanha já está rodando" >&2; exit 75; }
say() { echo "[$(date '+%d/%m %H:%M:%S')] $*" | tee -a "$D/campanha.log"; }
para() { say "PAROU: $*"; touch "$D/parar"; exit 1; }
rm -f "$D/parar"; : > "$D/falhas"
COMMIT="$(git rev-parse HEAD)"; EST="$D/estado.tsv"
[ -z "$(git status --porcelain -- src scripts deploy)" ] || para "a Fase 1 tem alterações locais"
[ -s "$D/commit" ] || echo "$COMMIT" > "$D/commit"
[ "$(cat "$D/commit")" = "$COMMIT" ] || para "o commit mudou desde o início"
[ -z "$(git -C "$F2_REPO" status --porcelain -- cardl experiments/training)" ] || para "a Fase 2 tem alterações locais"
[ -s "$EST" ] || printf 'inicio\tfim\tfila\texecucao\tcodigo\tcommit\n' > "$EST"

sufixo() { [ "$1" = 1 ] || echo "$1"; }
no_pod() { local x; x="$(sufixo "$1")"; shift; kubectl -n "ricsim$x" exec deploy/nori3 -- "$@" < /dev/null; }
imagem() { kubectl -n "ricsim$(sufixo "$1")" get pod -l app.kubernetes.io/name=nori3 \
  -o jsonpath='{.items[0].status.containerStatuses[0].imageID}'; }
[ -n "$(imagem 1)" ] && [ "$(imagem 1)" = "$(imagem 2)" ] || para "as duas filas não usam a mesma imagem do NORI"

arquivos_submgr() { kubectl -n "ricplt$(sufixo "$1")" exec deploy/deployment-ricplt-submgr -- \
  sh -c 'ls /proc/1/fd | wc -l' 2>/dev/null | tr -d '[:space:]'; }
em_ordem() {  # em_ordem <fila>; o SubMgr perde arquivos abertos a cada execução e cai em 1024: recria antes disso
  local f=$1 t n; n="$(arquivos_submgr "$f")"
  if [ "${n:-0}" -gt 700 ]; then
    say "fila $f: SubMgr com $n arquivos abertos; recriando os componentes RMR"
    FILA=$f bash scripts/bancada_ordem.sh recriar-rmr > "$D/recriar$f.txt" 2>&1; sleep 120
  fi
  for t in 1 2 3; do
    FILA=$f bash scripts/bancada_ordem.sh verificar > "$D/ordem$f.txt" 2>&1 && return 0
    FILA=$f bash scripts/bancada_ordem.sh reparar > "$D/reparo$f.txt" 2>&1; sleep 120
  done
  FILA=$f bash scripts/bancada_ordem.sh verificar > "$D/ordem$f.txt" 2>&1
}
isoladas() { bash scripts/fila_nori3.sh conferir 2 > "$D/isolamento.txt" 2>&1; }

prepara() {  # prepara <cenário>: implanta na fila 1 e copia para a 2
  local v="$D/valores"
  "$PYTHON" scripts/closed_loop/valores_ric.py "$1" sonda > "$v/$1-sonda.yaml" || return 1
  "$PYTHON" scripts/closed_loop/valores_ric.py "$1" xapps > "$v/$1-xapps.yaml" || return 1
  bash scripts/deploy_kpm_probe.sh -f deploy/helm/xapp-kpm-probe/values-rdl-pods.yaml \
    -f deploy/helm/xapp-kpm-probe/values-window.yaml -f "$v/$1-sonda.yaml" --set rdl.familiaA=modelo || return 1
  bash scripts/deploy_xapps.sh -f "$v/$1-xapps.yaml" || return 1
  bash scripts/deploy_rapps.sh -f deploy/helm/rapps/values-window.yaml || return 1
  bash scripts/fila_nori3.sh apps 2
}
valida() { "$PYTHON" -c 'import json,sys; sys.exit(not json.load(open(sys.argv[1]))["valida"])' \
  "experiments/runs/$1/ric/conferencia.json" 2>/dev/null; }
guarda() {  # guarda <fila> <execução>: a tentativa sem valor sai do caminho, sem ser apagada
  local nome; nome="$2__$(date -u +%Y%m%dT%H%M%SZ)"
  [ -e "experiments/runs/$2" ] && mv "experiments/runs/$2" "experiments/runs_failed/$nome"
  if no_pod "$1" test -e "/workspace/runs/$2"; then no_pod "$1" mv "/workspace/runs/$2" "/workspace/runs/$nome"; fi
}
executa() {  # executa <fila> <cenário> <braço> <semente> <prefixo>
  local f=$1 sc=$2 b=$3 s=$4 pre=$5 t ini rc; local run="${pre}_${sc}_${b}_seed$s"
  for t in 1 2; do
    valida "$run" && return 0
    [ -e "$D/parar" ] && return 1
    em_ordem "$f" || para "a fila $f não ficou em ordem (ordem$f.txt)"
    if [ -e "experiments/runs/$run" ] || no_pod "$f" test -e "/workspace/runs/$run"; then guarda "$f" "$run"; fi
    ini="$(date -u +%Y-%m-%dT%H:%M:%SZ)"; say "fila $f: $run"
    FILA=$f bash scripts/run_nori3.sh "$sc" "$b" "$s" "$pre" > "$D/$run.$t.log" 2>&1 < /dev/null; rc=$?
    printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$ini" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$f" "$run" "$rc" "$COMMIT" >> "$EST"
    if [ "$rc" = 0 ] && valida "$run"; then say "fila $f: $run válida"; return 0; fi
    say "fila $f: $run sem valor (código $rc, tentativa $t)"; guarda "$f" "$run"; echo "$run" >> "$D/falhas"
    [ "$(wc -l < "$D/falhas")" -lt 5 ] || para "cinco falhas"
  done
  return 1
}
pronta() {  # pronta <cenário>
  say "$1: implantando nas duas filas"
  prepara "$1" > "$D/prepara_$1.log" 2>&1 || para "implantação do $1 (prepara_$1.log)"
  em_ordem 1 || para "fila 1 fora de ordem"; em_ordem 2 || para "fila 2 fora de ordem"
  isoladas || para "as filas não estão isoladas (isolamento.txt)"
}

say "$MODO: Fase 1 ${COMMIT:0:8}, Fase 2 $(git -C "$F2_REPO" rev-parse --short=8 HEAD), NORI $(imagem 1 | grep -o 'sha256:.\{12\}')"
if [ "$MODO" = validar ]; then
  pronta S6Ex10
  executa 1 S6Ex10 N12 30000 val_pr30 & executa 2 S6Ex10 N12A 30000 val_pr30 & wait $(jobs -p)
  for b in N12 N12A; do valida "val_pr30_S6Ex10_${b}_seed30000" || para "validação sem execução válida ($b)"; done
  isoladas || para "as filas se misturaram (isolamento.txt)"
  say "FIM validar"; exit 0
fi

ruins=0
for sc in $DEGRAUS; do
  falta=0; for s in 30001 30002 30003 30004 30005; do for b in N12 N12A; do valida "pr30_${sc}_${b}_seed$s" || falta=1; done; done
  [ "$falta" = 1 ] || continue
  pronta "$sc"
  for f in 1 2; do
    [ "$f" = 1 ] && ordem="N12 N12A" || ordem="N12A N12"
    ( for s in $(seq $((30000 + f)) 2 30005); do for b in $ordem; do
        [ -e "$D/parar" ] && exit 1
        executa "$f" "$sc" "$b" "$s" pr30
      done; done ) &
  done
  wait $(jobs -p)
  [ -e "$D/parar" ] && exit 1
  isoladas || para "as filas se misturaram no $sc (isolamento.txt)"
  n=0; for s in 30001 30002 30003 30004 30005; do for b in N12 N12A; do valida "pr30_${sc}_${b}_seed$s" && n=$((n + 1)); done; done
  say "$sc: $n de 10 execuções válidas"; [ "$n" = 10 ] || ruins=1
done
say "FIM rodar$([ "$ruins" = 0 ] || echo ", com degrau incompleto")"
