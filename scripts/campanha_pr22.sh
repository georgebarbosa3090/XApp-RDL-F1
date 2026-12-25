#!/usr/bin/env bash
# Pré-registro 22 (docs/preregistros/22_termo_sla_medido.md): B2, B3 e B3F nas cinco cargas do S8, no NORI v3.00.
# Usa o motor de campanha_pr18.sh: retomada, uma repetição da execução inválida e bancada conferida.
# Uso (Ubuntu do WSL): bash scripts/campanha_pr22.sh <validar|comparar|listar>
#   validar: semente 18500, fora da comparação; comparar: as 75 execuções; listar: só mostra a ordem delas
# Registro: experiments/campanhas_nori3/pr22/
PRE=pr22 CENARIOS_COMPARAR="S8 S8Ex04 S8Cx04 S8Dx04 S8Bx04" CENARIOS_VALIDAR="S8 S8Ex04"
plano() {
  local s i b=(B2 B3 B3F)
  [ "${MODO:-}" = validar ] && { echo "B3F 18500"; return; }
  for s in 18501 18502 18503 18504 18505; do
    for i in 0 1 2; do echo "${b[$(((s - 18501 + i) % 3))]} $s"; done
  done
}
# shellcheck source=scripts/campanha_pr18.sh
source "$(dirname "$0")/campanha_pr18.sh"
