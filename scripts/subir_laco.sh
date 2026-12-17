#!/usr/bin/env bash
# =============================================================================
# Sobe pelo Helm, na ordem certa, o projeto completo no laço de governança: Near-RT RIC, Non-RT RIC, RAN, RDL-N1 e
# RDL-N2, xApps do cenário e rApps RO e GO (docs/04 §7.7). Roda no Ubuntu, sem sudo.
#
#   bash scripts/subir_laco.sh <cenário>                        # RAN simulada: NORI v3.00
#   bash scripts/subir_laco.sh <cenário> --ran externa --perfil SRSRAN_PROJECT|OAI_FLEXRIC     # RAN real
#   bash scripts/subir_laco.sh <cenário> --fases rdl,xapps,ordem      # só algumas fases (trocar de cenário)
#
# Fases, na ordem: ric nonrtric nori rdl xapps rapps grafo ordem. As quatro de plataforma (ric, nonrtric, nori, grafo)
# são puladas se já estiverem no ar; REFAZER=1 aplica os charts de novo. Parado no meio, pode ser chamado de novo.
# Na RAN externa não há a fase nori, e a RDL só observa: o RIC Control exige --controlar (docs/04 §7.7).
#
# Variáveis: KUBECONFIG, F2_REPO (padrão ../XApp-RDL-F2), VENV (padrão ~/.venvs/xapp-rdl), NORI_ESPERA_MIN (padrão 30).
# =============================================================================
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
export KUBECONFIG="${KUBECONFIG:-$(systemctl is-active --quiet k3s 2>/dev/null && echo /etc/rancher/k3s/k3s.yaml || echo "$HOME/.kube/config")}"
export VENV="${VENV:-$HOME/.venvs/xapp-rdl}"; export PYTHON="${PYTHON:-$VENV/bin/python}" NORI=nori3
uso() { sed -n '3,15p' "$0"; exit 64; }
say() { echo "[$(date +%H:%M:%S)] $*"; }
[ $# -ge 1 ] && [ "${1#-}" = "$1" ] || uso
CENARIO="$1"; shift; RAN=nori; PERFIL=""; CONTROLAR=false; FASES=""
while [ $# -gt 0 ]; do case "$1" in
  --ran) RAN="${2:-}"; shift 2 ;;
  --perfil) PERFIL="${2:-}"; shift 2 ;;
  --fases) FASES="${2:-}"; shift 2 ;;
  --controlar) CONTROLAR=true; shift ;;
  *) uso ;;
esac; done
case "$RAN" in
  nori) [ -z "$PERFIL" ] || { echo "--perfil só vale com --ran externa" >&2; exit 64; }
        FASES="${FASES:-ric,nonrtric,nori,rdl,xapps,rapps,grafo,ordem}" ;;
  externa) case "$PERFIL" in SRSRAN_PROJECT|OAI_FLEXRIC) ;; *) echo "RAN externa exige --perfil SRSRAN_PROJECT ou OAI_FLEXRIC" >&2; exit 64 ;; esac
        FASES="${FASES:-ric,nonrtric,rdl,xapps,rapps,grafo,ordem}" ;;
  *) uso ;;
esac
export RAN

no_ar() {  # no_ar <namespace> <recurso>...: todos existem e estão prontos
  [ "${REFAZER:-0}" != 1 ] || return 1
  local n="$1" r; shift
  for r in "$@"; do kubectl -n "$n" rollout status "$r" --timeout=5s >/dev/null 2>&1 || return 1; done
}
C=deploy/helm; V="$(mktemp -d)"; trap 'rm -rf "$V"' EXIT
for k in sonda xapps; do "$PYTHON" scripts/closed_loop/valores_ric.py "$CENARIO" $k > "$V/$k.yaml"; done

fase_ric() {
  if no_ar ricplt statefulset/statefulset-ricplt-dbaas-server deploy/deployment-ricplt-{appmgr,rtmgr,e2mgr,e2term-alpha,submgr,a1mediator}
  then say "Near-RT RIC já no ar"; else bash scripts/implantar_servidor.sh rtmgr ric; fi
}
fase_nonrtric() { if no_ar nonrtric deploy/a1pms; then say "A1-PMS já no ar"; else bash scripts/smo/deploy_a1pms.sh; fi; }
pronto_nori() { kubectl -n ricsim exec deploy/nori3 -- test -f /workspace/READY 2>/dev/null; }
fase_nori() {
  if pronto_nori && [ "${REFAZER:-0}" != 1 ]; then say "NORI v3.00 já pronto"; return 0; fi
  helm upgrade --install nori3 $C/nori-ns3 -n ricsim --create-namespace -f $C/nori-ns3/values-v3.yaml
  say "esperando o NORI (até ${NORI_ESPERA_MIN:-30} min; a primeira compilação leva horas)"
  for _ in $(seq $((${NORI_ESPERA_MIN:-30} * 3))); do pronto_nori && return 0; sleep 20; done
  say "o NORI ainda não está pronto: acompanhe com kubectl -n ricsim logs -f deploy/nori3 e chame este roteiro de novo"; return 1
}
fase_rdl() {
  if [ "$RAN" = nori ]; then
    RDL_LEVEL=N12 bash scripts/deploy_kpm_probe.sh -f $C/xapp-kpm-probe/values-rdl-pods.yaml \
      -f $C/xapp-kpm-probe/values-window.yaml -f "$V/sonda.yaml"
  else   # sem a simulação parada à espera, a RDL decide no ritmo das propostas (rc.decision: xapps)
    RDL_LEVEL=N12 bash scripts/deploy_kpm_probe.sh -f $C/xapp-kpm-probe/values-rdl-pods.yaml \
      --set rc.backendProfile="$PERFIL" --set rc.enabled=$CONTROLAR
  fi
}
fase_xapps() {
  local extra=(); [ "$RAN" = nori ] || extra=(--set windowMarks=false --set kpm.reportingPeriodMs=1000 --set kpm.granularityPeriodMs=1000)
  bash scripts/deploy_xapps.sh -f "$V/xapps.yaml" "${extra[@]}"
}
fase_rapps() {
  local extra=(); [ "$RAN" != nori ] || extra=(-f $C/rapps/values-window.yaml)
  bash scripts/deploy_rapps.sh "${extra[@]}"
}
fase_grafo() {
  if no_ar nonrtric deploy/kg-neo4j; then say "grafo já no ar"; return 0; fi
  helm upgrade --install kg-neo4j $C/kg-neo4j -n nonrtric --create-namespace
  kubectl -n nonrtric rollout status deploy/kg-neo4j --timeout=600s
}
fase_ordem() {
  if [ "$RAN" = externa ]; then
    bash scripts/bancada_ordem.sh reparar || true          # sem nó E2 o passo 5 ainda falha
    say "agora ligue o agente E2 da RAN no endereço <IP do nó>:32222/SCTP (NodePort do E2Term); espera de 5 min"
    for _ in $(seq 30); do bash scripts/bancada_ordem.sh verificar >/dev/null 2>&1 && break; sleep 10; done
    bash scripts/bancada_ordem.sh verificar
  else bash scripts/bancada_ordem.sh reparar; fi
}

for f in ${FASES//,/ }; do declare -F "fase_$f" >/dev/null || { echo "fase desconhecida: $f" >&2; exit 64; }; done
for f in ${FASES//,/ }; do say "===== $f"; "fase_$f"; done
say "pronto: $CENARIO, RAN $RAN"
[ "$RAN" != nori ] || echo "Uma execução: bash scripts/run_nori3.sh $CENARIO N12 <semente> <prefixo>"
