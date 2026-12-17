#!/usr/bin/env bash
# Implanta a xApp kpm-probe com o src/ do repositório num commit exato (codec E2 v3, ponte RDL-N1 e
# o próprio RDL-N1). O pacote é o "git archive" desse commit, em base64 no ConfigMap kpm-probe-bundle-src
# (fora da release do Helm; a release só leva o commit e o sha256, que o pod confere ao subir); o commit vai
# para o evento start e para cada decisão registrada pela xApp.
# Recusa src/ com alterações não commitadas: o que roda no cluster tem de corresponder a um commit.
# Uso (Ubuntu do WSL): bash scripts/deploy_kpm_probe.sh [args extras do helm, ex.: -f valores.yaml]
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
export KUBECONFIG="${KUBECONFIG:-$(systemctl is-active --quiet k3s 2>/dev/null && echo /etc/rancher/k3s/k3s.yaml || echo "$HOME/.kube/config")}"   # cluster ativo: k3s ou k8s (scripts/cluster_mode.sh)
cd "$REPO"
# reference-xapps/common: transporte RMR das proponentes; simulations/: catálogo, topologias da malha fechada e cenários do
# NORI (quantos gNBs esperar e se a célula divide os PRBs entre fatias); configs/testbed_ufpa/backends: perfis da RAN real
SRC_PATHS=(src simulations/ns3/conflicts/catalog.json simulations/ns3/conflicts/closed_loop.json
           simulations/nori/cenarios reference-xapps/common configs/testbed_ufpa/backends)
# core.autocrlf=true: no checkout do Windows a cópia de trabalho tem CRLF e o índice LF; sem isso,
# o git do WSL veria todos os arquivos como modificados. O pacote sai do commit (LF).
# O pacote sai sempre do commit HEAD. HEAD_ONLY=1 implanta o HEAD mesmo com alterações não commitadas no checkout
# (de outra frente de trabalho); elas não entram no pod e ficam listadas na saída.
if [ -n "$(git -c core.autocrlf=true status --porcelain -- "${SRC_PATHS[@]}")" ]; then
  git -c core.autocrlf=true status --short -- "${SRC_PATHS[@]}" >&2
  if [ "${HEAD_ONLY:-0}" != 1 ]; then
    echo "src/ ou o catálogo têm alterações não commitadas; faça o commit antes de implantar (ou HEAD_ONLY=1)" >&2
    exit 3
  fi
  echo "HEAD_ONLY=1: as alterações acima não entram no pod" >&2
fi
COMMIT="$(git rev-parse HEAD)"
BUNDLE="$(mktemp)"
trap 'rm -f "$BUNDLE"' EXIT
git archive "$COMMIT" "${SRC_PATHS[@]}" | gzip -9 -n | base64 -w0 > "$BUNDLE"
SRC_SHA="$(sha256sum "$BUNDLE" | cut -d' ' -f1)"
echo "[$(date +%H:%M:%S)] kpm-probe com src/ do commit ${COMMIT} ($(wc -c < "$BUNDLE") B em base64, sha256 ${SRC_SHA:0:12})"

# Os pacotes vão em ConfigMaps fora da release do Helm (docs/04 §7.4; scripts/lib_pacote.sh)
source "$REPO/scripts/lib_pacote.sh"
aplica_pacote ricxapp kpm-probe-bundle-src src.tar.gz.b64 "$BUNDLE" "$COMMIT" "$SRC_SHA" kpm-probe
# RDL_LEVEL=N12 (docs/01 §B.5): a RDL do pod leva a RDL-N2 da Fase 2. O pacote é o git archive de um commit do
# XApp-RDL-F2 (F2_REPO, padrão ../XApp-RDL-F2) com cardl/, a seleção do modelo e os checkpoints; recusa alterações.
F2_ARGS=()
if [ "${RDL_LEVEL:-N1}" = "N12" ]; then
  F2_REPO="${F2_REPO:-$REPO/../XApp-RDL-F2}"
  # Só o checkpoint selecionado (selection.json, "selected"); o pacote vai no ConfigMap kpm-probe-bundle-f2, fora
  # da release, e um ConfigMap tem limite de 1 MiB
  F2_PATHS=(cardl experiments/training/selection.json)
  SELECTED="$(git -C "$F2_REPO" show HEAD:experiments/training/selection.json | python3 -c 'import json,sys; s=json.load(sys.stdin).get("selected"); print(s["checkpoint"] if s else "")')"
  [ -n "$SELECTED" ] && F2_PATHS+=("$SELECTED")
  # Políticas das famílias, quando houver (docs/07 §8 da Fase 2): a seleção e os checkpoints escolhidos
  FAM=experiments/training/familias/selection.json
  if git -C "$F2_REPO" cat-file -e "HEAD:$FAM" 2>/dev/null; then
    mapfile -t FAM_CKPT < <(git -C "$F2_REPO" show "HEAD:$FAM" | python3 -c 'import json,sys
for f in (json.load(sys.stdin).get("families") or {}).values():
    if f.get("selected"): print(f["selected"]["checkpoint"])')
    F2_PATHS+=("$FAM" "${FAM_CKPT[@]}")
  fi
  if [ -n "$(git -C "$F2_REPO" -c core.autocrlf=true status --porcelain -- "${F2_PATHS[@]}")" ]; then
    echo "XApp-RDL-F2 tem alterações não commitadas em ${F2_PATHS[*]}; faça o commit antes de implantar" >&2
    exit 3
  fi
  F2_COMMIT="$(git -C "$F2_REPO" rev-parse HEAD)"
  F2_BUNDLE="$(mktemp)"
  trap 'rm -f "$BUNDLE" "$F2_BUNDLE"' EXIT
  git -C "$F2_REPO" archive "$F2_COMMIT" "${F2_PATHS[@]}" | gzip -9 -n | base64 -w0 > "$F2_BUNDLE"
  F2_SHA="$(sha256sum "$F2_BUNDLE" | cut -d' ' -f1)"
  echo "[$(date +%H:%M:%S)] RDL-N2 da Fase 2 no commit ${F2_COMMIT} ($(wc -c < "$F2_BUNDLE") B em base64)"
  aplica_pacote ricxapp kpm-probe-bundle-f2 f2.tar.gz.b64 "$F2_BUNDLE" "$F2_COMMIT" "$F2_SHA" kpm-probe
  F2_ARGS=(--set rdl.level=N12 --set rdl.f2Commit="$F2_COMMIT" --set rdl.f2Sha256="$F2_SHA")
fi
helm upgrade --install kpm-probe deploy/helm/xapp-kpm-probe -n ricxapp \
  --set srcCommit="$COMMIT" --set srcSha256="$SRC_SHA" "${F2_ARGS[@]}" "$@"
tamanho_release ricxapp kpm-probe
kubectl -n ricxapp rollout status deploy/kpm-probe --timeout=600s
