#!/usr/bin/env bash
# Campanha do pré-registro 19 (docs/preregistros/19_s6e_escala_b2_b3.md): B2 contra B3 no S6E, em malha fechada, no NORI
# v3.00 com o RIC real. Parte do servidor remoto: 6 e 12 xApps. Usa o motor de campanha_pr18.sh.
# Uso: bash scripts/campanha_pr19.sh <validar|comparar|listar> ["<cenários>"]
#   validar: semente 19100, fora da comparação, em 6 e 12 xApps, mais 8 xApps, que também roda no notebook
#   comparar: as 20 execuções; listar: só mostra a ordem delas
# Registro: experiments/campanhas_nori3/pr19/
PRE=pr19 CENARIOS_COMPARAR="S6Ex06 S6Ex12" CENARIOS_VALIDAR="S6Ex06 S6Ex08 S6Ex12"
plano() {
  [ "$MODO" = validar ] && { echo "B3 19100"; return 0; }
  local s
  for s in 19101 19102 19103 19104 19105; do
    if [ $((s % 2)) = 1 ]; then echo "B2 $s"; echo "B3 $s"; else echo "B3 $s"; echo "B2 $s"; fi
  done
}
# shellcheck source=scripts/campanha_pr18.sh
source "$(dirname "$0")/campanha_pr18.sh"
