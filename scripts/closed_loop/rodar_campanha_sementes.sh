#!/usr/bin/env bash
# Autor: George Barbosa
# Campanha em malha fechada com várias sementes (regra do autor de 2026-11-21: 5 sementes, só no modo multinível, com
# todos os componentes, e o painel do docs/16 §10.4 por semente). Roda scripts/run_closed_loop_pilot.sh uma vez por
# semente, em sequência e em primeiro plano; é retomável (o executor pula as execuções já concluídas com SUCCESS).
#
# Uso (Ubuntu do WSL):
#   bash scripts/closed_loop/rodar_campanha_sementes.sh --scenarios "S2 S4 S5" --baselines "N12" \
#        --seeds "16801 16802 16803 16804 16805" --prefix aq_adqp
#   bash scripts/closed_loop/rodar_campanha_sementes.sh --scenarios "S9 S10 S11 S12 S13 S14 S15" \
#        --baselines "N12 B3 B0" --seeds "16911 16912 16913 16914 16915" --prefix cl_s9s15
set -u
SCENARIOS=""; BASELINES="N12 B3 B0"; SEEDS=""; PREFIX=""
while [ $# -gt 0 ]; do
  case "$1" in
    --scenarios) SCENARIOS="$2"; shift 2 ;;
    --baselines) BASELINES="$2"; shift 2 ;;
    --seeds) SEEDS="$2"; shift 2 ;;
    --prefix) PREFIX="$2"; shift 2 ;;
    *) echo "opção desconhecida: $1" >&2; exit 2 ;;
  esac
done
[ -n "$SCENARIOS" ] && [ -n "$SEEDS" ] && [ -n "$PREFIX" ] || { echo "faltam --scenarios, --seeds ou --prefix" >&2; exit 2; }
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
say() { echo "[$(date +%H:%M:%S)] $*"; }
n=0
for s in $SEEDS; do
  n=$((n + 1))
  say "=== semente $s ($n de $(echo $SEEDS | wc -w)): cenários $SCENARIOS, braços $BASELINES, prefixo $PREFIX ==="
  bash "$REPO/scripts/run_closed_loop_pilot.sh" --scenarios "$SCENARIOS" --baselines "$BASELINES" --seed "$s" --prefix "$PREFIX"
done
say "=== campanha $PREFIX concluída: sementes $SEEDS ==="
