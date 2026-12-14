#!/usr/bin/env bash
# Autor: George Barbosa
# Campanha em malha fechada do pré-registro 11 (docs/preregistros/11_campanha_malha_fechada_s0_s15.md), parte nativa:
# S0–S7, S9–S15, G1 e G2 × B0, B3, N12 e N12G × sementes 17001–17005, prefixo cl_pr11. Compila uma vez o programa
# ns-3 de cada cenário e roda duas filas em paralelo (sementes ímpares e pares), cada uma em sequência. O SDL é o
# do RIC (DBaaS do ricplt) por port-forward, refeito se cair; cada execução grava num namespace próprio
# (orchestrator.py, cl-<run_id>). Retomável: execuções concluídas com SUCCESS são puladas.
#
# Uso (Ubuntu do WSL, a partir do clone do F1, com a Fase 2 em ../XApp-RDL-F2 no commit do pré-registro):
#   bash scripts/closed_loop/campanha_pr11.sh iniciar     # compila e sobe as filas em segundo plano
#   bash scripts/closed_loop/campanha_pr11.sh estado      # execuções concluídas e em curso
#   bash scripts/closed_loop/campanha_pr11.sh parar       # para as filas e o port-forward
set -uo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$REPO"
PREFIX=cl_pr11
SCENARIOS="S0 S1 S2 S3 S4 S5 S6 S7 S9 S10 S11 S12 S13 S14 S15 G1 G2"
BASELINES="B0 B3 N12 N12G"
FILA_IMPAR="17001 17003 17005"
FILA_PAR="17002 17004"
PORTA=16390
LOGS="$REPO/experiments/campanhas/$PREFIX"
NS3_DIR="${NS3_DIR:-$HOME/ns3-oran-workspace/ns-3-oran}"
export VENV="${VENV:-$HOME/XApp-RDL-F2/.venv}"
export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/config}"
say() { echo "[$(date +%F' '%H:%M:%S)] $*"; }

compilar() {
  # shellcheck disable=SC1091
  source "$VENV/bin/activate" || { say "venv ausente: $VENV"; exit 3; }
  local progs
  progs=$(python -c "import json,sys; c=json.load(open('simulations/ns3/conflicts/catalog.json',encoding='utf-8'))['scenarios']; print(' '.join(sorted({c[s]['ns3'] for s in sys.argv[1:]})))" $SCENARIOS) || exit 3
  cp -f simulations/ns3/*.h "$NS3_DIR/scratch/"
  for prog in $progs; do
    cp -f "simulations/ns3/${prog}.cc" "$NS3_DIR/scratch/"
    say "compila $prog"
    (cd "$NS3_DIR" && ./ns3 build "scratch/${prog}" 2>&1 | tail -2) || { say "falha ao compilar $prog"; exit 70; }
  done
}

port_forward() {   # refaz o port-forward ao DBaaS do RIC sempre que cair
  while true; do
    kubectl -n ricplt port-forward pod/statefulset-ricplt-dbaas-server-0 "$PORTA:6379" >>"$LOGS/port_forward.log" 2>&1
    echo "[$(date +%F' '%H:%M:%S)] port-forward caiu; refazendo" >>"$LOGS/port_forward.log"
    sleep 3
  done
}

fila() {   # nome sementes
  export DBAAS_SERVICE_HOST=127.0.0.1 DBAAS_SERVICE_PORT=$PORTA RDL_SEM_COMPILAR=1
  for s in $2; do
    say "=== fila $1: semente $s ==="
    bash scripts/run_closed_loop_pilot.sh --scenarios "$SCENARIOS" --baselines "$BASELINES" --seed "$s" --prefix "$PREFIX"
  done
  say "=== fila $1 concluída ==="
}

preparar() {   # proveniência, compilação única e port-forward ao DBaaS do RIC (em segundo plano, refeito se cair)
  mkdir -p "$LOGS"
  {
    echo "preparo: $(date -Is)"
    echo "f1_commit: $(git rev-parse HEAD)"
    echo "f2_commit: $(git -C ../XApp-RDL-F2 rev-parse HEAD 2>/dev/null)"
    echo "ns3_commit: $(git -C "$NS3_DIR" rev-parse HEAD 2>/dev/null)"
    echo "nr_commit: $(git -C "$NS3_DIR/contrib/nr" rev-parse HEAD 2>/dev/null)"
  } >>"$LOGS/proveniencia.txt"
  compilar 2>&1 | tee -a "$LOGS/compilacao.log"
  [ "${PIPESTATUS[0]}" = 0 ] || exit 70
  if [ -f "$LOGS/pid_port_forward" ] && kill -0 "$(cat "$LOGS/pid_port_forward")" 2>/dev/null; then
    say "port-forward já ativo (porta $PORTA)"
  else
    setsid bash -c "$(declare -f say port_forward); LOGS='$LOGS' PORTA=$PORTA KUBECONFIG='$KUBECONFIG'; port_forward" \
      </dev/null >/dev/null 2>&1 &
    echo $! >"$LOGS/pid_port_forward"
    sleep 4
    say "port-forward ao DBaaS do RIC na porta $PORTA (pid $(cat "$LOGS/pid_port_forward"))"
  fi
}

case "${1:-}" in
  preparar) preparar ;;
  fila)      # fila impar|par: roda a fila NESTE terminal, em primeiro plano (Ctrl-C para; a campanha é retomável)
    [ -f "$LOGS/pid_port_forward" ] && kill -0 "$(cat "$LOGS/pid_port_forward")" 2>/dev/null \
      || { say "rode antes: bash $0 preparar"; exit 3; }
    case "${2:-}" in impar) sem=$FILA_IMPAR ;; par) sem=$FILA_PAR ;; *) echo "fila impar | fila par" >&2; exit 2 ;; esac
    printf '\033]0;%s\007' "Fila $2"
    fila "$2" "$sem" 2>&1 | tee -a "$LOGS/fila_$2.log"
    ;;
  iniciar)   # as duas filas em segundo plano (sem acompanhamento em primeiro plano)
    [ -f "$LOGS/pids" ] && kill -0 $(cat "$LOGS/pids") 2>/dev/null && { say "filas já em curso"; exit 1; }
    preparar
    : >"$LOGS/pids"
    for f in impar par; do
      sem=$FILA_IMPAR; [ $f = par ] && sem=$FILA_PAR
      setsid bash -c "$(declare -f say fila); cd '$REPO'; SCENARIOS='$SCENARIOS' BASELINES='$BASELINES' PREFIX=$PREFIX PORTA=$PORTA; fila $f '$sem'" \
        </dev/null >>"$LOGS/fila_$f.log" 2>&1 &
      echo $! >>"$LOGS/pids"
    done
    say "filas iniciadas (pids $(tr '\n' ' ' <"$LOGS/pids")); logs em $LOGS"
    ;;
  estado)
    total=$(( $(echo $SCENARIOS | wc -w) * $(echo $BASELINES | wc -w) * 5 ))
    ok=$(grep -l '"run_status": "SUCCESS"' experiments/runs/${PREFIX}_*/execution_manifest.json 2>/dev/null | wc -l)
    falha=$(grep -L '"run_status": "SUCCESS"' experiments/runs/${PREFIX}_*/execution_manifest.json 2>/dev/null | wc -l)
    say "concluídas $ok de $total; manifestos sem SUCCESS: $falha"
    for f in impar par; do echo "fila $f: $(grep -E 'INÍCIO|FIM|concluída' "$LOGS/fila_$f.log" 2>/dev/null | tail -1)"; done
    ;;
  parar)     # para as filas em segundo plano e o port-forward (as de primeiro plano param com Ctrl-C na aba)
    for p in $(cat "$LOGS/pids" "$LOGS/pid_port_forward" 2>/dev/null); do kill -- -"$p" 2>/dev/null; done
    rm -f "$LOGS/pids" "$LOGS/pid_port_forward"; say "filas em segundo plano e port-forward parados"
    ;;
  *) echo "uso: $0 preparar | fila impar|par | iniciar | estado | parar" >&2; exit 2 ;;
esac
