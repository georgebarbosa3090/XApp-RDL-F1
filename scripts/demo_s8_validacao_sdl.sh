#!/usr/bin/env bash
# Demonstração "S8 validação SDL" (docs/06, Parte A): a S8 pelo RIC real com a RDL gravando no SDL do RIC (DBaaS).
# Passos: reparo pós-reinício (docs/04 §C.9.2), espera do NORI, verificação/reparo da ordem da bancada,
# execução RC_MODE=xapps, chaves da RDL no DBaaS antes e depois e certificação da execução.
# Uso (no host do cluster, na raiz do repositório):
#   bash scripts/demo_s8_validacao_sdl.sh [semente] 2>&1 | tee /tmp/s8_validacao.log
# Saída: 0 ok; 2 NORI sem READY em 6 h; 5 bancada fora de ordem depois do reparo; outra: código do cenário.
set -uo pipefail
cd "$(dirname "$0")/.."
export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/config}"
export VENV="${VENV:-$PWD/.venv}" PYTHON="${PYTHON:-$PWD/.venv/bin/python}"
export RC_MODE=xapps
SEED="${1:-9402}"; RUN=nori_S8_B3_seed${SEED}
say() { echo "[$(date +%H:%M:%S)] $*"; }
chaves_rdl() { kubectl -n ricplt exec statefulset-ricplt-dbaas-server-0 -- redis-cli --scan --pattern '{iqos-xapp-rdl}*' 2>/dev/null | wc -l; }

say "commit da bancada: $(git log --oneline -1)"
say "1. reparo pós-reinício: tipos A1, AD/QP, rApps"
A1_IP="$(kubectl -n ricplt get svc service-ricplt-a1mediator-http -o jsonpath='{.spec.clusterIP}')"
"$PYTHON" scripts/a1/register_policy_types.py --a1-url "http://${A1_IP}:10000" 2>&1 | tail -6
kubectl -n ricxapp rollout restart deploy/xapp-ts-adqp >/dev/null && kubectl -n ricxapp rollout status deploy/xapp-ts-adqp --timeout=600s
kubectl -n nonrtric rollout restart deploy/rapp-governance deploy/rapp-resource-optimizer-gr >/dev/null
for d in rapp-governance rapp-resource-optimizer-gr; do kubectl -n nonrtric rollout status deploy/$d --timeout=300s; done

say "2. esperando o NORI (/workspace/READY), até 6 h"
t0=$(date +%s)
until kubectl -n ricsim exec deploy/nori-ns3 -- test -f /workspace/READY 2>/dev/null; do
  [ $(( $(date +%s) - t0 )) -ge 21600 ] && { say "NORI sem READY após 6 h"; exit 2; }
  sleep 60
done
say "NORI pronto após $(( ($(date +%s) - t0) / 60 )) min"
kubectl -n ricsim exec deploy/nori-ns3 -- cat /workspace/BUILD_INFO.json 2>/dev/null | head -c 500; echo

say "3. ordem da bancada"
bash scripts/bancada_ordem.sh verificar || { bash scripts/bancada_ordem.sh reparar; bash scripts/bancada_ordem.sh verificar || { say "bancada fora de ordem"; exit 5; }; }
kubectl -n ricxapp exec deploy/kpm-probe -- sh -c 'env | grep -E "^DBAAS_SERVICE_HOST"'
antes=$(chaves_rdl); say "chaves da RDL no DBaaS do RIC antes: $antes"

say "4. INÍCIO $RUN (RC_MODE=xapps, RDL-N1+N2 no SDL real)"
bash scripts/run_nori_scenario.sh S8 "$SEED"
rc=$?
depois=$(chaves_rdl)
say "FIM $RUN (código $rc); chaves da RDL no DBaaS: $antes -> $depois"
kubectl -n ricplt exec statefulset-ricplt-dbaas-server-0 -- redis-cli --scan --pattern '{iqos-xapp-rdl}*' 2>/dev/null \
  | sed -E 's/^\{iqos-xapp-rdl\},([a-z_]+).*/\1/' | sort | uniq -c

say "5. certificação"
"$PYTHON" scripts/certification/certify_chain.py --run "$RUN"
say "pronto"
exit "$rc"
