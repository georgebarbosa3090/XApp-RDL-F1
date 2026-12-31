#!/usr/bin/env bash
# Pré-registro 34 (docs/preregistros/34_s6_simulador_corrigido.md): S6 27008 e 27018 com o simulador original e o corrigido.
# Roda só na fila 1; a fila 2 segue com o pré-registro 26. Execução sem valor é repetida uma vez, com a mesma semente.
# Uso: ARQ=<pasta do módulo corrigido> bash scripts/campanha_pr34.sh <controle|corrigido>
# Registro: experiments/campanhas_nori3/pr34/campanha.log e estado.tsv
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
MODO="${1:-}"; [[ "$MODO" =~ ^(controle|corrigido)$ ]] || { grep '^# Uso' "$0" >&2; exit 64; }
export FILA=1 RDL_LEVEL=N1 NORI=nori3 PYTHON="${PYTHON:-python3}" KUBECONFIG="${KUBECONFIG:-$HOME/.kube/config}"
D=experiments/campanhas_nori3/pr34; mkdir -p $D/valores experiments/runs experiments/runs_failed
EST=$D/estado.tsv; [ -s $EST ] || printf 'inicio\tfim\tcenario\tbraco\tsemente\tfila\tcodigo\trun_id\tcommit\n' > $EST
COMMIT="$(git rev-parse HEAD)"
say() { echo "[$(date '+%d/%m %H:%M:%S')] $*" | tee -a $D/campanha.log; }
valida() { "$PYTHON" -c 'import json,sys; sys.exit(not json.load(open(sys.argv[1]))["valida"])' "experiments/runs/$1/ric/conferencia.json" 2>/dev/null; }
em_ordem() {
  bash scripts/bancada_ordem.sh verificar > $D/ordem.txt 2>&1 && return 0
  bash scripts/bancada_ordem.sh reparar > $D/reparo.txt 2>&1; bash scripts/bancada_ordem.sh verificar > $D/ordem.txt 2>&1
}
prepara() {
  "$PYTHON" scripts/closed_loop/valores_ric.py S6 sonda > $D/valores/S6-sonda.yaml || return 1
  "$PYTHON" scripts/closed_loop/valores_ric.py S6 xapps > $D/valores/S6-xapps.yaml || return 1
  bash scripts/deploy_kpm_probe.sh -f deploy/helm/xapp-kpm-probe/values-rdl-pods.yaml \
    -f deploy/helm/xapp-kpm-probe/values-window.yaml -f $D/valores/S6-sonda.yaml || return 1
  bash scripts/deploy_xapps.sh -f $D/valores/S6-xapps.yaml && bash scripts/deploy_rapps.sh -f deploy/helm/rapps/values-window.yaml
}
uma() {  # uma <prefixo> <regra> <semente>: até duas tentativas
  local r="$1_S6_$2_seed$3" t f ini rc
  valida "$r" && return 0
  for t in 1 2; do
    em_ordem || { say "fila 1 fora de ordem; $r não rodou"; return 1; }
    ini="$(date -u +%Y-%m-%dT%H:%M:%SZ)"; say "$r (tentativa $t)"
    bash scripts/run_nori3.sh S6 "$2" "$3" "$1" > "$D/$r.log" 2>&1; rc=$?
    printf '%s\t%s\tS6\t%s\t%s\t1\t%s\t%s\t%s\n' "$ini" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$2" "$3" "$rc" "$r" "$COMMIT" >> $EST
    say "$r terminou com código $rc"; valida "$r" && return 0
    f="${r}__$(date -u +%Y%m%dT%H%M%SZ)"; [ ! -e "experiments/runs/$r" ] || mv "experiments/runs/$r" "experiments/runs_failed/$f"
    kubectl -n ricsim exec deploy/nori3 -- sh -c "[ ! -e /workspace/runs/$r ] || mv /workspace/runs/$r /workspace/runs/$f" < /dev/null
  done
  return 1
}
if [ "$MODO" = controle ]; then PRE=pr34o; REGRAS="B3F B3FR"; else PRE=pr34c; REGRAS="B3F B3FR B2 B3FRD"; fi
say "pré-registro 34, $MODO: $REGRAS, sementes 27008 e 27018, commit ${COMMIT:0:8}"
if [ "$MODO" = controle ]; then prepara > $D/prepara.log 2>&1 || { say "a implantação falhou (prepara.log)"; exit 2; }
else bash scripts/trocar_nr.sh corrigido "$ARQ" >> $D/troca.log 2>&1 || { say "a troca do módulo falhou (troca.log)"; exit 3; }; fi
em_ordem && bash scripts/fila_nori3.sh conferir 2 > $D/isolamento_$MODO.txt 2>&1 || { say "fila fora de ordem ou sem isolamento"; exit 4; }
ruim=0; for b in $REGRAS; do for s in 27008 27018; do uma $PRE "$b" $s || { say "sem valor: ${PRE}_S6_${b}_seed$s"; ruim=1; }; done; done
say "FIM $MODO"; exit $ruim
