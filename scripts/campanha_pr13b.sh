#!/usr/bin/env bash
# Parte B do pré-registro 13 (docs/preregistros/13_ablacao_conhecimento_rdl_n1.md, emenda 2): B3 contra B3C, em malha
# fechada, no NORI v3.00 com o RIC real. Usa o motor de campanha_pr18.sh: retomada, uma repetição e bancada conferida.
# Uso (Ubuntu do WSL): bash scripts/campanha_pr13b.sh <validar|comparar|listar> ["<cenários>"]
#   validar: semente 18000, fora da comparação; comparar: as 30 execuções; listar: só mostra a ordem delas
# Registro: experiments/campanhas_nori3/pr13b/
PRE=pr13b CENARIOS_COMPARAR="G2 S13 S11" CENARIOS_VALIDAR="G2 S13 S11"
plano() {
  [ "$MODO" = validar ] && { echo "B3 18000"; [ "$1" = G2 ] && echo "B3C 18000"; return 0; }
  local s
  for s in 18001 18002 18003 18004 18005; do
    if [ $((s % 2)) = 1 ]; then echo "B3 $s"; echo "B3C $s"; else echo "B3C $s"; echo "B3 $s"; fi
  done
}
# shellcheck source=scripts/campanha_pr18.sh
source "$(dirname "$0")/campanha_pr18.sh"
