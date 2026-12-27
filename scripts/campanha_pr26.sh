#!/usr/bin/env bash
# Pré-registro 26 (docs/preregistros/26_regra_ajustada_30_sementes.md): regra de SLA ajustada à rede (B3F) até 30 sementes.
# O plano das duas partes está aqui. A parte do notebook roda por este plano; a do servidor remoto roda por este roteiro.
# Uso (Ubuntu): bash scripts/campanha_pr26.sh listar <notebook|remoto>
#               bash scripts/campanha_pr26.sh <remoto|contar>
#   listar: "<cenário> <braço> <semente>" por linha, na ordem de execução, sem rodar nada
#   remoto: S8D, S8, S8B e S8C (emenda 1, primeiro) e depois S2, S5 e S4, nas duas filas. Antes, valida com a semente 26000.
#           Espera a campanha que estiver rodando terminar. Rodar de novo retoma
#   contar: quantas execuções válidas há por cenário e braço da parte remota
# Motor da parte remota: scripts/campanha_nori3.sh, em blocos de 10 sementes, com os braços um depois do outro.
# Execução inválida vai para experiments/runs_failed e é repetida uma vez, com a mesma semente.
# Registro: experiments/campanhas_nori3/pr26/
set -uo pipefail
MODO="${1:-}"; PRE=pr26
uso() { grep '^# Uso' -A1 "$0" >&2; exit 64; }

sementes() {  # sementes <cenário>: quantas faltam para 30, a partir da 26001 (S4 nunca rodou nestes braços)
  case "$1" in S8*|S2|S5) seq 26001 26025 ;; S3|S6|S7) seq 26001 26020 ;; S1) seq 26001 26015 ;; S4) seq 26001 26030 ;; *) return 1 ;; esac
}
bracos() { case "$1" in S8*) echo "B2 B3 B3F" ;; *) echo "B2 B3F" ;; esac; }
cenarios() { case "$1" in notebook) echo "S7 S3 S6 S1 S8Ex04" ;; remoto) echo "S8Dx04 S8 S8Bx04 S8Cx04 S2 S5 S4" ;; *) return 1 ;; esac; }

listar() {  # braços em rodízio por semente
  local sc s i b lista; lista="$(cenarios "$1")" || uso
  for sc in $lista; do
    read -ra b <<<"$(bracos "$sc")"
    for s in $(sementes "$sc"); do for i in "${!b[@]}"; do echo "$sc ${b[$(((s - 26001 + i) % ${#b[@]}))]} $s"; done; done
  done
}
if [ "$MODO" = listar ]; then listar "${2:-}"; exit 0; fi
[[ "$MODO" =~ ^(remoto|contar)$ ]] || uso

REPO="$(cd "$(dirname "$0")/.." && pwd)"; cd "$REPO" || exit 1
D="experiments/campanhas_nori3/$PRE"; mkdir -p "$D" experiments/runs experiments/runs_failed
export RDL_LEVEL=N1 NORI=nori3 PYTHON="${PYTHON:-python3}" KUBECONFIG="${KUBECONFIG:-$HOME/.kube/config}"
say() { echo "[$(date '+%d/%m %H:%M:%S')] $*" | tee -a "$D/campanha_pr26.log"; }
valida() { "$PYTHON" -c 'import json,sys; sys.exit(not json.load(open(sys.argv[1]))["valida"])' "experiments/runs/$1/ric/conferencia.json" 2>/dev/null; }
falhas() { find experiments/runs_failed -maxdepth 1 -name "$1__*" | wc -l; }
contar() {
  local sc b s n t
  for sc in $(cenarios remoto); do for b in $(bracos "$sc"); do
    n=0; t=0; for s in $(sementes "$sc"); do t=$((t + 1)); valida "${PRE}_${sc}_${b}_seed$s" && n=$((n + 1)); done
    echo "$sc $b: $n de $t válidas"; done; done
}
if [ "$MODO" = contar ]; then contar; exit 0; fi

exec 9>"$D/trava"; flock -n 9 || { echo "a campanha $PRE já está rodando" >&2; exit 75; }
COMMIT="$(git rev-parse HEAD)"; [ -s "$D/commit" ] || echo "$COMMIT" > "$D/commit"
ANTES="$(cat "$D/commit")"
if [ "$ANTES" != "$COMMIT" ]; then       # o plano pode mudar por emenda; o que decide, simula e confere, não
  git diff --quiet "$ANTES" "$COMMIT" -- src deploy reference-xapps rapps simulations scripts \
    ':!scripts/campanha_pr26.sh' ':!scripts/closed_loop/comparar_pr26.py' || { say "o código mudou desde o início da campanha; parada"; exit 3; }
  say "commit ${ANTES:0:8} -> ${COMMIT:0:8}: só mudaram o plano, a análise e os documentos"; echo "$COMMIT" > "$D/commit"
fi
outra() { pgrep -af "scripts/(coleta_[a-z0-9_]+|run_nori3|campanha_[a-z0-9_]+)\.sh" | grep -v "campanha_pr26\.sh" | head -1 | cut -c1-120; }
n=0; while [ -n "$(outra)" ]; do
  [ $((n++ % 12)) = 0 ] && say "outra campanha está rodando ($(outra)); esperando terminar"; sleep 300; done

guarda() {  # guarda <execução>: a tentativa sem valor sai do caminho, aqui e no pod da fila que a rodou, sem ser apagada
  local nome f; nome="$1__$(date -u +%Y%m%dT%H%M%SZ)"
  if [ -e "experiments/runs/$1" ]; then mv "experiments/runs/$1" "experiments/runs_failed/$nome"; else mkdir -p "experiments/runs_failed/$nome"; fi
  for f in "" 2; do kubectl -n "ricsim$f" exec deploy/nori3 -- sh -c "[ ! -e /workspace/runs/$1 ] || mv /workspace/runs/$1 /workspace/runs/$nome" < /dev/null; done
  say "$1 sem valor: guardada em runs_failed/$nome"
}
no_pod() { local f; for f in "" 2; do kubectl -n "ricsim$f" exec deploy/nori3 -- test -e "/workspace/runs/$1" < /dev/null 2>/dev/null && return 0; done; return 1; }
folga_submgr() {  # o SubMgr perde arquivos abertos a cada execução e cai em 1024: recria antes disso (visto na coleta N12X)
  local f n
  for f in 1 2; do
    n="$(kubectl -n "ricplt${f#1}" exec deploy/deployment-ricplt-submgr -- sh -c "ls /proc/1/fd | wc -l" < /dev/null 2>/dev/null | tr -dc 0-9)"
    [ "${n:-0}" -gt 700 ] || continue
    say "fila $f: SubMgr com $n arquivos abertos; recriando os componentes RMR"
    FILA=$f bash scripts/bancada_ordem.sh recriar-rmr > "$D/recriar$f.txt" 2>&1; sleep 120
  done
}
bloco() {  # bloco <cenário> <sementes...>: até duas tentativas de cada execução
  local sc="$1" b s run volta falta; shift
  for volta in 1 2; do for b in $(bracos "$sc"); do
    falta=()
    for s in "$@"; do
      run="${PRE}_${sc}_${b}_seed$s"; valida "$run" && continue
      # resto de uma tentativa que não valeu ou foi interrompida
      if [ -e "experiments/runs/$run" ] || no_pod "$run"; then guarda "$run"; fi
      [ "$(falhas "$run")" -lt 2 ] && falta+=("$s")
    done
    [ "${#falta[@]}" -gt 0 ] || continue
    folga_submgr
    say "$sc $b, volta $volta: ${falta[*]}"
    bash scripts/campanha_nori3.sh "$b" "$PRE" "$sc" "${falta[*]}" 9>&- || { say "o motor parou (código $?); campanha parada"; exit 6; }
  done; done
}
validar() {  # emenda 1: S8D com o B3F, semente 26000, fora da comparação; só a validade, em até duas tentativas
  local run="${PRE}_S8Dx04_B3F_seed26000"
  while ! valida "$run"; do
    if [ -e "experiments/runs/$run" ] || no_pod "$run"; then guarda "$run"; fi
    [ "$(falhas "$run")" -lt 2 ] || { say "validação sem valor em duas tentativas; campanha parada"; exit 7; }
    folga_submgr; say "validação: $run"
    bash scripts/campanha_nori3.sh B3F "$PRE" S8Dx04 26000 9>&- || { say "o motor parou (código $?); campanha parada"; exit 6; }
    [ -e "experiments/runs/$run" ] || no_pod "$run" || { say "a validação não começou; confira $D/campanha.log"; exit 7; }
  done
  say "validação ok"
}
say "parte remota: $(cenarios remoto), commit ${COMMIT:0:8}"
validar
for sc in $(cenarios remoto); do sementes "$sc" | xargs -n 10 > "$D/blocos_$sc"
  while read -ra b10 <&3; do bloco "$sc" "${b10[@]}"; done 3< "$D/blocos_$sc"; done
contar | tee -a "$D/campanha_pr26.log"; say "FIM da parte remota"
