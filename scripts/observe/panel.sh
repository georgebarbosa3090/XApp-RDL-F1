#!/usr/bin/env bash
# Painel de observação ao vivo (tmux): uma janela por aba (catálogo em scripts/observe/abas.sh).
#   0 campanha   terminal livre para rodar a campanha ou um cenário (comandos sugeridos já digitados)
#   1-6 padrão   nori, rdl, kpm, ric, rapps, e2ap (as 6 abas do painel padrão)
# Uso (Ubuntu do WSL):
#   bash scripts/observe/panel.sh                 # painel padrão (6 abas)
#   bash scripts/observe/panel.sh completo        # padrão + todas as avulsas (influx e grafana só com o monitoramento)
#   bash scripts/observe/panel.sh rdl kpm k8s     # só as abas escolhidas
# Navegação: Ctrl-b <número>; sair sem parar: Ctrl-b d; encerrar: tmux kill-session -t rdl
set -euo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
O="$REPO/scripts/observe"
S="${SESSION:-rdl}"
command -v tmux >/dev/null || { echo "tmux não instalado (sudo apt-get install -y tmux)" >&2; exit 3; }
tmux has-session -t "$S" 2>/dev/null && exec tmux attach -t "$S"
export KUBECONFIG="${KUBECONFIG:-$(systemctl is-active --quiet k3s 2>/dev/null && echo /etc/rancher/k3s/k3s.yaml || echo "$HOME/.kube/config")}"   # cluster ativo: k3s ou k8s (scripts/cluster_mode.sh)
if [ $# -eq 0 ]; then
  mapfile -t ABAS < <(bash "$O/abas.sh" padrao)
elif [ "$1" = completo ]; then
  mapfile -t ABAS < <(bash "$O/abas.sh" padrao; bash "$O/abas.sh" avulsas)
  if ! kubectl -n monitoring get svc influxdb2 grafana >/dev/null 2>&1; then
    mapfile -t ABAS < <(printf '%s\n' "${ABAS[@]}" | grep -v -x -E 'influx|grafana')
  fi
else
  ABAS=("$@")
fi
tmux new-session -d -s "$S" -n campanha -c "$REPO"
tmux send-keys -t "$S:campanha" "# S8 pelo RIC real:                              RC_MODE=xapps bash scripts/run_nori_scenario.sh S8 9707" C-m
tmux send-keys -t "$S:campanha" "# Bancada em ordem antes de cada execução:       bash scripts/bancada_ordem.sh verificar" C-m
tmux send-keys -t "$S:campanha" "# Campanha NORI (S0–S8 × 5 sementes, E2 real):  bash scripts/run_nori_campaign.sh" C-m
for a in "${ABAS[@]}"; do
  tmux new-window -t "$S" -n "$a" -c "$REPO" "bash $O/abas.sh $a"
done
tmux select-window -t "$S:campanha"
exec tmux attach -t "$S"
