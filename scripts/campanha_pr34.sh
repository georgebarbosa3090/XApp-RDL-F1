#!/usr/bin/env bash
# Pré-registro 34 (docs/preregistros/34_s6_simulador_corrigido.md): S6 27008 e 27018 com o simulador original e o corrigido.
# Uso: ARQ=<pasta do módulo corrigido> bash scripts/campanha_pr34.sh
# Motor: scripts/campanha_nori3.sh, uma semente em cada fila. Registro: experiments/campanhas_nori3/pr34o e pr34c.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
export RDL_LEVEL=N1 NORI=nori3 PYTHON="${PYTHON:-python3}" KUBECONFIG="${KUBECONFIG:-$HOME/.kube/config}"
valida() { "$PYTHON" -c 'import json,sys; sys.exit(not json.load(open(sys.argv[1]))["valida"])' "experiments/runs/$1/ric/conferencia.json" 2>/dev/null; }
roda() {  # roda <prefixo> <regras...>: até duas tentativas de cada execução
  local pre=$1 b s r f; shift
  for _ in 1 2; do for b in "$@"; do
    falta=()
    for s in 27008 27018; do
      r="${pre}_S6_${b}_seed$s"; valida "$r" && continue
      if [ -e "experiments/runs/$r" ]; then
        mkdir -p experiments/runs_failed; f="${r}__$(date -u +%Y%m%dT%H%M%SZ)"; mv "experiments/runs/$r" "experiments/runs_failed/$f"
        for n in ricsim ricsim2; do kubectl -n $n exec deploy/nori3 -- sh -c "[ ! -e /workspace/runs/$r ] || mv /workspace/runs/$r /workspace/runs/$f" < /dev/null; done
      fi
      falta+=("$s")
    done
    [ ${#falta[@]} = 0 ] || bash scripts/campanha_nori3.sh "$b" "$pre" S6 "${falta[*]}" || return 1
  done; done
  for b in "$@"; do for s in 27008 27018; do valida "${pre}_S6_${b}_seed$s" || { echo "sem valor: ${pre}_S6_${b}_seed$s"; return 1; }; done; done
}
roda pr34o B3F B3FR || exit 2
bash scripts/trocar_nr.sh corrigido "$ARQ" || exit 3
roda pr34c B3F B3FR B2 B3FRD || exit 4
