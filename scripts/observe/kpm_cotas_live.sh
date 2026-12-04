#!/usr/bin/env bash
# Aba KPM e cotas: medidas KPM do nó e de cada UE (todas as do patch 0005) e as cotas de PRB em vigor na RAN,
# redesenhadas a cada 2 s, a partir do stdout da xApp kpm-probe.
# Uso (Ubuntu do WSL): bash scripts/observe/kpm_cotas_live.sh [--cada 2]
export KUBECONFIG="${KUBECONFIG:-$(systemctl is-active --quiet k3s 2>/dev/null && echo /etc/rancher/k3s/k3s.yaml || echo "$HOME/.kube/config")}"
AQUI="$(cd "$(dirname "$0")" && pwd)"
while true; do
  kubectl -n ricxapp logs -f --since=30s deploy/kpm-probe 2>/dev/null | python3 -u "$AQUI/painel_kpm_cotas.py" "$@"
  echo "[$(date +%T)] fluxo da kpm-probe interrompido; reconectando em 3 s"; sleep 3
done
