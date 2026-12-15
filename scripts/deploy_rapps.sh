#!/usr/bin/env bash
# Implanta os rApps da RDL no nonrtric (chart rapps, docs/01 §B.5): rApps RO e GO, de
# governança, com o código de rapps/ num commit exato. Recusa rapps/ com alterações não commitadas.
# Uso (Ubuntu do WSL): bash scripts/deploy_rapps.sh [args extras do helm]
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
export KUBECONFIG="${KUBECONFIG:-$(systemctl is-active --quiet k3s 2>/dev/null && echo /etc/rancher/k3s/k3s.yaml || echo "$HOME/.kube/config")}"   # cluster ativo: k3s ou k8s (scripts/cluster_mode.sh)
cd "$REPO"
if [ -n "$(git -c core.autocrlf=true status --porcelain -- rapps)" ]; then
  echo "rapps/ tem alterações não commitadas; faça o commit antes de implantar:" >&2
  git -c core.autocrlf=true status --short -- rapps >&2
  exit 3
fi
# Tipos A1 no A1 Mediator: ele os guarda no dbaas (Redis sem persistência); depois de um reinício do dbaas a lista
# fica vazia, o A1-PMS deixa de ver os tipos e recusa as políticas ("Type ... not supported by RIC"). Idempotente.
A1_IP="$(kubectl -n ricplt get svc service-ricplt-a1mediator-http -o jsonpath='{.spec.clusterIP}')"
"${PYTHON:-$HOME/.venvs/xapp-rdl/bin/python}" scripts/a1/register_policy_types.py --a1-url "http://${A1_IP}:10000"
COMMIT="$(git rev-parse HEAD)"
BUNDLE="$(mktemp)"
trap 'rm -f "$BUNDLE"' EXIT
git archive "$COMMIT" rapps/ro.py rapps/go.py | gzip -9 -n | base64 -w0 > "$BUNDLE"
echo "[$(date +%H:%M:%S)] rApps com rapps/ do commit ${COMMIT}"
# Desde 15/12/2026 os rApps se chamam RO (antes, greenran-resource-optimizer e Resource_Optimizer_GR) e GO (antes,
# rdl-governance-rapp). Os serviços antigos saem do A1-PMS com as políticas deles; os novos republicam as mesmas instâncias
for antigo in greenran-resource-optimizer Resource_Optimizer_GR rdl-governance-rapp; do
  kubectl -n ricplt exec deploy/deployment-ricplt-e2mgr -- curl -s -o /dev/null -w "A1-PMS: serviço antigo $antigo: HTTP %{http_code}\n" \
    -X DELETE "http://a1pms.nonrtric:8081/a1-policy/v2/services/$antigo" || true
done
helm upgrade --install rapps deploy/helm/rapps -n nonrtric \
  --set-file rappsBundle="$BUNDLE" --set rappsCommit="$COMMIT" "$@"
for d in $(kubectl -n nonrtric get deploy -l app.kubernetes.io/part-of=rdl-rapps -o name); do
  kubectl -n nonrtric rollout status "$d" --timeout=300s
done
