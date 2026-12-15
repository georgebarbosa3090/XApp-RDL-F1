#!/usr/bin/env bash
# Autor: George Barbosa
# Vigia da campanha cl_pr11 (scripts/closed_loop/campanha_pr11.sh). Roda em segundo plano no Ubuntu do WSL e, a cada
# VIGIA_INTERVALO segundos, confere a campanha.
#
# Manutenção automática (rotina, sem risco para os dados):
#   - fila morta antes de concluir: relança só aquela fila, em segundo plano (a campanha é retomável: execuções com
#     SUCCESS são puladas e a interrompida é apagada e refeita pelo run_closed_loop_pilot.sh);
#   - port-forward ao DBaaS do RIC ausente: sobe de novo o laço de port-forward (o mesmo do campanha_pr11.sh).
#
# Alerta crítico (não mexe em nada; quem decide é o autor):
#   - DBaaS do RIC fora de Ready (reiniciar o pod pode apagar o estado da RDL e os tipos A1);
#   - execução sem progresso há mais de VIGIA_SEM_PROGRESSO_MIN minutos (matar perde o que ela já simulou);
#   - mais de VIGIA_MAX_RELANCES relançamentos de uma fila na última hora (a fila fica bloqueada até o autor liberar);
#   - porta TCP com mais de um processo em escuta (as filas misturariam mensagens; docs/07, achado 87);
#   - disco livre abaixo de VIGIA_DISCO_MIN_GB.
# Aviso (registrado, sem pedir decisão): memória disponível baixa, execução que terminou sem SUCCESS, porta do
# port-forward fechada com o laço vivo.
#
# Arquivos, na pasta de logs da campanha (experiments/campanhas/cl_pr11):
#   vigia.log           tudo o que o vigia fez
#   vigia_alertas.log   uma linha por alerta: "[data] CRITICO|AVISO chave: texto" (a mesma chave não se repete em 30 min)
#   vigia_estado.txt    resumo da última verificação
#   vigia_bloqueio_<fila>   presente = fila bloqueada; apagar para liberar
#
# Uso:
#   bash scripts/closed_loop/vigia_pr11.sh iniciar   # sobe o vigia em segundo plano (setsid)
#   bash scripts/closed_loop/vigia_pr11.sh estado    # mostra o resumo e os últimos alertas
#   bash scripts/closed_loop/vigia_pr11.sh parar     # para o vigia (não para a campanha)
set -uo pipefail
REPO="${REPO:-$(cd "$(dirname "$0")/../.." && pwd)}"
PREFIX=cl_pr11
LOGS="$REPO/experiments/campanhas/$PREFIX"
CAMP="$REPO/scripts/closed_loop/campanha_pr11.sh"
PORTA=16390
INTERVALO=${VIGIA_INTERVALO:-120}
SEM_PROGRESSO_MIN=${VIGIA_SEM_PROGRESSO_MIN:-90}
MAX_RELANCES=${VIGIA_MAX_RELANCES:-3}
DISCO_MIN_GB=${VIGIA_DISCO_MIN_GB:-20}
MEM_MIN_MB=${VIGIA_MEM_MIN_MB:-800}
export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/config}"
REG="$LOGS/vigia.log"
ALERTAS="$LOGS/vigia_alertas.log"
ESTADO="$LOGS/vigia_estado.txt"
PIDV="$LOGS/vigia.pid"

agora() { date +%F' '%H:%M:%S; }
say() { echo "[$(agora)] $*" >>"$REG"; }
alerta() {   # nível chave texto
  local nivel=$1 chave=$2 marca="$LOGS/.vigia_marca_$2"; shift 2
  if [ -f "$marca" ] && [ $(( $(date +%s) - $(stat -c %Y "$marca") )) -lt 1800 ]; then return 0; fi
  touch "$marca"
  echo "[$(agora)] $nivel $chave: $*" >>"$ALERTAS"
  say "$nivel $chave: $*"
}

fila_viva() { pgrep -f "fila $1( |'|\$)" >/dev/null 2>&1; }
fila_concluida() { grep -q "=== fila $1 concluída ===" "$LOGS/fila_$1.log" 2>/dev/null; }
run_atual() {   # última execução iniciada e não terminada na fila
  local ini fim
  ini=$(grep -o 'INÍCIO cl_pr11_[A-Za-z0-9_]*' "$LOGS/fila_$1.log" 2>/dev/null | tail -1 | cut -d' ' -f2)
  fim=$(grep -o 'FIM cl_pr11_[A-Za-z0-9_]*' "$LOGS/fila_$1.log" 2>/dev/null | tail -1 | cut -d' ' -f2)
  [ -n "$ini" ] && [ "$ini" != "$fim" ] && echo "$ini"
}

port_forward() {   # o mesmo laço do campanha_pr11.sh
  while true; do
    kubectl -n ricplt port-forward pod/statefulset-ricplt-dbaas-server-0 "$PORTA:6379" >>"$LOGS/port_forward.log" 2>&1
    echo "[$(date +%F' '%H:%M:%S)] port-forward caiu; refazendo" >>"$LOGS/port_forward.log"
    sleep 3
  done
}

relancar_fila() {   # fila
  local f=$1 hist="$LOGS/.vigia_relances_$1" n
  [ -f "$LOGS/vigia_bloqueio_$f" ] && return 0
  date +%s >>"$hist"
  n=$(awk -v t="$(( $(date +%s) - 3600 ))" '$1 >= t' "$hist" | wc -l)
  if [ "$n" -gt "$MAX_RELANCES" ]; then
    touch "$LOGS/vigia_bloqueio_$f"
    alerta CRITICO "relances_$f" "fila $f morreu $n vezes na última hora; bloqueada até o autor apagar $LOGS/vigia_bloqueio_$f"
    return 0
  fi
  setsid bash "$CAMP" fila "$f" </dev/null >/dev/null 2>&1 &
  say "manutenção: fila $f relançada (pid $!, $n.º relançamento na última hora)"
}

verificar() {
  local f run log idade ok falhas mem disco pronto disputa
  # campanha concluída: o vigia encerra
  if fila_concluida impar && fila_concluida par; then
    alerta AVISO concluida "as duas filas concluíram; vigia encerrado"
    return 1
  fi
  # port-forward
  if ! { [ -f "$LOGS/pid_port_forward" ] && kill -0 "$(cat "$LOGS/pid_port_forward")" 2>/dev/null; }; then
    setsid bash -c "$(declare -f port_forward); LOGS='$LOGS' PORTA=$PORTA KUBECONFIG='$KUBECONFIG'; port_forward" \
      </dev/null >/dev/null 2>&1 &
    echo $! >"$LOGS/pid_port_forward"
    say "manutenção: laço de port-forward ao DBaaS refeito (pid $!)"
  elif ! timeout 3 bash -c "</dev/tcp/127.0.0.1/$PORTA" 2>/dev/null; then
    alerta AVISO porta "porta $PORTA do port-forward fechada com o laço vivo (o laço refaz sozinho)"
  fi
  # DBaaS do RIC
  pronto=$(kubectl -n ricplt get pod statefulset-ricplt-dbaas-server-0 -o jsonpath='{.status.containerStatuses[0].ready}' 2>/dev/null)
  [ "$pronto" = "true" ] || alerta CRITICO dbaas "DBaaS do RIC fora de Ready (ready=${pronto:-sem resposta}); as execuções gravam no SDL dele"
  # filas
  for f in impar par; do
    fila_concluida "$f" && continue
    if ! fila_viva "$f"; then
      relancar_fila "$f"
      continue
    fi
    run=$(run_atual "$f")
    [ -n "$run" ] || continue
    log="$REPO/experiments/runs/$run/raw/closed_loop_log.jsonl"
    [ -f "$log" ] || log="$REPO/experiments/runs/$run/logs/stdout.log"
    [ -f "$log" ] || continue
    idade=$(( ($(date +%s) - $(stat -c %Y "$log")) / 60 ))
    [ "$idade" -lt "$SEM_PROGRESSO_MIN" ] || \
      alerta CRITICO "parada_$run" "$run sem gravar nada há $idade min (fila $f); matar perde o que ela já simulou"
  done
  # execuções terminadas sem SUCCESS
  for man in $(grep -L '"run_status": "SUCCESS"' "$REPO"/experiments/runs/${PREFIX}_*/execution_manifest.json 2>/dev/null); do
    alerta AVISO "falha_$(basename "$(dirname "$man")")" "$(basename "$(dirname "$man")") terminou sem SUCCESS ($man)"
  done
  # portas das duas filas
  disputa=$(python3 "$REPO/scripts/closed_loop/portas.py") || \
    alerta CRITICO portas "$disputa; as execuções simultâneas podem misturar mensagens"
  # recursos
  mem=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
  [ "$mem" -ge "$MEM_MIN_MB" ] || alerta AVISO memoria "memória disponível no WSL: $mem MB"
  disco=$(df -BG --output=avail "$REPO" | tail -1 | tr -dc 0-9)
  [ "$disco" -ge "$DISCO_MIN_GB" ] || alerta CRITICO disco "disco livre: $disco GB"
  # resumo
  ok=$(grep -l '"run_status": "SUCCESS"' "$REPO"/experiments/runs/${PREFIX}_*/execution_manifest.json 2>/dev/null | wc -l)
  falhas=$(grep -L '"run_status": "SUCCESS"' "$REPO"/experiments/runs/${PREFIX}_*/execution_manifest.json 2>/dev/null | wc -l)
  {
    echo "verificado: $(agora)"
    echo "concluídas: $ok de 340; sem SUCCESS: $falhas"
    for f in impar par; do
      echo "fila $f: $(fila_concluida "$f" && echo concluída || { fila_viva "$f" && echo viva || echo morta; }) $( [ -f "$LOGS/vigia_bloqueio_$f" ] && echo '(BLOQUEADA)') em $(run_atual "$f")"
    done
    echo "$disputa"
    echo "DBaaS ready: ${pronto:-?}; memória disponível: $mem MB; disco livre: $disco GB"
  } >"$ESTADO"
  return 0
}

laco() {
  say "vigia iniciado (intervalo ${INTERVALO}s, sem progresso ${SEM_PROGRESSO_MIN} min, máx. $MAX_RELANCES relançamentos/h)"
  while verificar; do sleep "$INTERVALO"; done
  say "vigia encerrado"
  rm -f "$PIDV"
}

case "${1:-}" in
  iniciar)
    mkdir -p "$LOGS"
    if [ -f "$PIDV" ] && kill -0 "$(cat "$PIDV")" 2>/dev/null; then echo "vigia já ativo (pid $(cat "$PIDV"))"; exit 1; fi
    setsid bash "$0" laco </dev/null >>"$REG" 2>&1 &
    echo $! >"$PIDV"
    echo "vigia iniciado (pid $!); registro em $REG, alertas em $ALERTAS"
    ;;
  laco) laco ;;
  estado) cat "$ESTADO" 2>/dev/null; echo "--- últimos alertas"; tail -5 "$ALERTAS" 2>/dev/null ;;
  parar)
    [ -f "$PIDV" ] && kill -- -"$(cat "$PIDV")" 2>/dev/null; rm -f "$PIDV"; echo "vigia parado (a campanha continua)" ;;
  *) echo "uso: $0 iniciar | estado | parar" >&2; exit 2 ;;
esac
