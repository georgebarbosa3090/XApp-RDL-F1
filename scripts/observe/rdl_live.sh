#!/usr/bin/env bash
# Aba RDL: pipeline de decisão da RDL ao vivo (percepção, propostas, conflitos, Safety Guard, refinamento,
# decisão, cortes, RIC Control na RAN e ACK, com o tempo percepção→ação), lido do stdout da xApp kpm-probe.
# Uso (Ubuntu do WSL): bash scripts/observe/rdl_live.sh [--kpm-cada 1.0]
export KUBECONFIG="${KUBECONFIG:-$(systemctl is-active --quiet k3s 2>/dev/null && echo /etc/rancher/k3s/k3s.yaml || echo "$HOME/.kube/config")}"
AQUI="$(cd "$(dirname "$0")" && pwd)"
echo "RDL — pipeline de decisão (kpm-probe, ricxapp). Ctrl-C encerra."
while true; do
  kubectl -n ricxapp logs -f --since=5s deploy/kpm-probe 2>/dev/null | python3 -u "$AQUI/format_rdl_pipeline.py" "$@"
  echo "[$(date +%T)] fluxo da kpm-probe interrompido; reconectando em 3 s"; sleep 3
done
