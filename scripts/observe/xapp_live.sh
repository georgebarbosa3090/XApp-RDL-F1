#!/usr/bin/env bash
# Aba xApp: subscrição, KPM decodificado por UE (fatia, PRBs), decisão do RDL-N1, RIC Control e ACK.
# Uso: bash scripts/observe/xapp_live.sh [--indications]
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
export KUBECONFIG="${KUBECONFIG:-$(systemctl is-active --quiet k3s 2>/dev/null && echo /etc/rancher/k3s/k3s.yaml || echo "$HOME/.kube/config")}"   # cluster ativo: k3s ou k8s (scripts/cluster_mode.sh)
while true; do   # reconecta se o pod da xApp for trocado
  kubectl -n ricxapp logs -f deploy/kpm-probe --since=2s 2>/dev/null | python3 -u "$REPO/scripts/observe/format_xapp_events.py" "$@"
  sleep 3
done
