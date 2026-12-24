#!/usr/bin/env bash
# Pré-registro 20 (docs/preregistros/20_repeticao_s11_ric_real.md): o S11 com o B3, duas vezes por semente, no NORI v3.00.
# Usa o motor de campanha_pr18.sh: retomada, uma repetição da execução inválida e bancada conferida.
# Uso (Ubuntu do WSL): bash scripts/campanha_pr20.sh <comparar|listar>
# Registro: experiments/campanhas_nori3/pr20/
[ "${1:-}" = validar ] && { echo "o pré-registro 20 não tem validação" >&2; exit 64; }
PRE=pr20 CENARIOS_COMPARAR="S11"
plano() { local s; for s in 18001 18002 18003 18004 18005; do echo "B3 $s r1"; echo "B3 $s r2"; done; }
# shellcheck source=scripts/campanha_pr18.sh
source "$(dirname "$0")/campanha_pr18.sh"
