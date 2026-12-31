#!/usr/bin/env bash
# Campanha do pré-registro 33 (docs/preregistros/33_tecnicas_n2_30_sementes.md): 30 execuções N12X com sementes novas, no S6E
# com 6 a 12 xApps, para testar as técnicas da RDL-N2. Usa o motor de coleta_n12x.sh.
# Uso (Ubuntu): F2_REPO=<Fase 2 em a9498f50> bash scripts/campanha_pr33.sh <validar|coletar|contar|listar>
#   validar: S6Ex12 com as sementes 33991 e 33992, fora do teste; coletar: as 30 execuções (rodar de novo retoma)
#   FILAS=1 em máquina com uma fila só
# Registro: experiments/campanhas_nori3/pr33/
set -uo pipefail
export PLANO="S6Ex12:33001-33006 S6Ex10:33007-33014 S6Ex08:33015-33022 S6Ex06:33023-33030" RESERVA="33031-33036"
export PREFIXO=pr33 NOME=pr33 VAL=val_pr33 SEM_VAL="33991 33992" F2_COMMIT=a9498f5064e0838f963f18156093339478722c25
if [ "${1:-}" = listar ]; then
  for p in $PLANO; do s="${p#*:}"; for s in $(seq ${s/-/ }); do echo "${p%:*} N12X $s"; done; done
  exit 0
fi
exec bash "$(dirname "$0")/coleta_n12x.sh" "$@"
