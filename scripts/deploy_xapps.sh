#!/usr/bin/env bash
# Implanta as xApps proponentes, uma por pod (chart xapps-proponentes, docs/01 §B.5), com o src/ do repositório num
# commit exato, como a kpm-probe (scripts/deploy_kpm_probe.sh). Recusa src/ com alterações não commitadas.
# A kpm-probe (RDL) precisa estar implantada antes: os pods usam o venv e o RMR do volume dela.
# Uso (Ubuntu do WSL): bash scripts/deploy_xapps.sh [args extras do helm, ex.: --set xapps[3].enabled=false]
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
export KUBECONFIG="${KUBECONFIG:-$(systemctl is-active --quiet k3s 2>/dev/null && echo /etc/rancher/k3s/k3s.yaml || echo "$HOME/.kube/config")}"   # cluster ativo: k3s ou k8s (scripts/cluster_mode.sh)
cd "$REPO"
# O pacote sai sempre do commit HEAD. HEAD_ONLY=1 implanta o HEAD mesmo com alterações não commitadas no checkout
# (de outra sessão, por exemplo); elas não entram no pod e ficam listadas na saída.
if [ -n "$(git -c core.autocrlf=true status --porcelain -- src reference-xapps/common)" ]; then
  git -c core.autocrlf=true status --short -- src reference-xapps/common >&2
  if [ "${HEAD_ONLY:-0}" != 1 ]; then
    echo "src/ tem alterações não commitadas; faça o commit antes de implantar (ou HEAD_ONLY=1)" >&2
    exit 3
  fi
  echo "HEAD_ONLY=1: as alterações acima não entram no pod" >&2
fi
kubectl -n ricxapp get pvc kpm-probe-data >/dev/null || { echo "volume kpm-probe-data ausente: implante a kpm-probe antes" >&2; exit 3; }
COMMIT="$(git rev-parse HEAD)"
BUNDLE="$(mktemp)"
trap 'rm -f "$BUNDLE"' EXIT
# reference-xapps/common: rdl_transport, importado por src/greenran/common.py
git archive "$COMMIT" src reference-xapps/common | gzip -9 -n | base64 -w0 > "$BUNDLE"
SRC_SHA="$(sha256sum "$BUNDLE" | cut -d' ' -f1)"
echo "[$(date +%H:%M:%S)] xapps-proponentes com src/ do commit ${COMMIT} ($(wc -c < "$BUNDLE") B em base64)"
# o pacote fica num ConfigMap fora da release do Helm (docs/04 §7.4)
source "$REPO/scripts/lib_pacote.sh"
aplica_pacote ricxapp xapps-proponentes-bundle-src src.tar.gz.b64 "$BUNDLE" "$COMMIT" "$SRC_SHA" xapps-proponentes
# a imagem (versão do Python) é a da kpm-probe implantada: o venv do volume é o dela
IMAGE="$(kubectl -n ricxapp get deploy kpm-probe -o jsonpath='{.spec.template.spec.containers[0].image}')"
helm upgrade --install xapps-proponentes deploy/helm/xapps-proponentes -n ricxapp --set image="$IMAGE" \
  --set srcCommit="$COMMIT" --set srcSha256="$SRC_SHA" "$@"
tamanho_release ricxapp xapps-proponentes
for d in $(kubectl -n ricxapp get deploy -l app.kubernetes.io/part-of=xapps-proponentes -o name); do
  kubectl -n ricxapp rollout status "$d" --timeout=600s
done
