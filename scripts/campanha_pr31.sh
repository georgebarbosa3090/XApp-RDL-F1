#!/usr/bin/env bash
# Campanha do pré-registro 31 (docs/preregistros/31_s6e_20_e_30_xapps.md): B2 contra B3F no S6E com 20 e 30 xApps, em
# malha fechada, no NORI v3.00 com o RIC real. Uma fila só: as xApps da fila 2 ficam em 0 réplicas até o fim.
# Usa o motor de campanha_pr18.sh.
# Uso: bash scripts/campanha_pr31.sh <validar|comparar|listar> ["<cenários>"]
#   validar: semente 31000, fora da comparação, B3F com 20 e 30 xApps; comparar: as 20 execuções; listar: só a ordem
# Registro: experiments/campanhas_nori3/pr31/
PRE=pr31 CENARIOS_COMPARAR="S6Ex20 S6Ex30" CENARIOS_VALIDAR="S6Ex20 S6Ex30"
plano() {
  [ "$MODO" = validar ] && { echo "B3F 31000"; return 0; }
  local s
  for s in 31001 31002 31003 31004 31005; do
    if [ $((s % 2)) = 1 ]; then echo "B2 $s"; echo "B3F $s"; else echo "B3F $s"; echo "B2 $s"; fi
  done
}

fila2() {  # fila2 <réplicas>: xApps da fila 2; a kpm-probe dela fica, para a conferência das filas
  kubectl get ns ricxapp2 > /dev/null 2>&1 || return 0
  kubectl -n ricxapp2 scale deploy -l app.kubernetes.io/part-of=xapps-proponentes --replicas="$1"
}
ao_comecar() {
  if kubectl -n ricsim2 exec deploy/nori3 -- pgrep -f '[n]ori-nli' > /dev/null 2>&1 < /dev/null; then
    say "há simulação na fila 2; campanha parada"; exit 8
  fi
  trap 'fila2 1 > "$D/fila2.txt" 2>&1' EXIT
  fila2 0 > "$D/fila2.txt" 2>&1 || { say "a fila 2 não foi desligada (fila2.txt); campanha parada"; exit 8; }
  kubectl -n ricxapp2 wait --for=delete pod -l app.kubernetes.io/part-of=xapps-proponentes --timeout=180s >> "$D/fila2.txt" 2>&1
  return 0
}
antes_de_cada() {  # <cenário>: o SubMgr guarda arquivos abertos a cada execução e cai em 1024
  local n limite; limite=$((1000 - 12 * $("$PYTHON" scripts/closed_loop/valores_ric.py "$1" assinaturas)))
  n="$(kubectl -n ricplt exec deploy/deployment-ricplt-submgr -- sh -c 'ls /proc/1/fd | wc -l' < /dev/null 2> /dev/null | tr -dc 0-9)"
  say "SubMgr com ${n:-?} arquivos abertos (limite $limite)"
  [ "${n:-0}" -gt "$limite" ] || return 0
  say "recriando os componentes RMR"
  bash scripts/bancada_ordem.sh recriar-rmr > "$D/recriar.txt" 2>&1; sleep 120
}
# shellcheck source=scripts/campanha_pr18.sh
source "$(dirname "$0")/campanha_pr18.sh"
