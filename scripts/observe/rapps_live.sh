#!/usr/bin/env bash
# Aba rApps (Non-RT RIC, namespace nonrtric): estado dos pods a cada troca, logs ao vivo do A1 Policy Management
# Service e dos rApps (governança, GreenRAN), com o componente de origem em cada linha, e as políticas A1 que
# chegaram à xApp RDL (evento a1_policy da kpm-probe).
# Uso (Ubuntu do WSL): bash scripts/observe/rapps_live.sh
export KUBECONFIG="${KUBECONFIG:-$(systemctl is-active --quiet k3s 2>/dev/null && echo /etc/rancher/k3s/k3s.yaml || echo "$HOME/.kube/config")}"
NS=nonrtric
trap 'kill 0' EXIT INT TERM
echo "rApps e A1 (namespace $NS). Ctrl-C encerra."
kubectl -n $NS get pods --no-headers -o custom-columns=POD:.metadata.name,PRONTO:.status.containerStatuses[0].ready,REINICIOS:.status.containerStatuses[0].restartCount,ESTADO:.status.phase
segue() {  # $1 = deployment, $2 = rótulo, $3 = cor
  while true; do
    kubectl -n $NS logs -f --since=2m "deploy/$1" 2>&1 | sed -u "s/^/\x1b[$3m[$2]\x1b[0m /"
    echo -e "\x1b[$3m[$2]\x1b[0m $(date +%T) sem log ao vivo (pod reiniciando?); $(kubectl -n $NS get pods --no-headers 2>/dev/null | grep "$1" | awk '{print $3, "reinícios:", $4}')"
    sleep 10
  done
}
segue a1pms a1pms 96 &
segue rapp-governance governanca 33 &
segue rapp-resource-optimizer-gr Resource_Optimizer_GR 32 &
while true; do
  kubectl -n ricxapp logs -f --since=10m deploy/kpm-probe 2>/dev/null | grep --line-buffered '"event": "a1_policy"\|"event": "a1_query"' \
    | sed -u 's/^/\x1b[35m[A1->RDL]\x1b[0m /'
  sleep 5
done &
wait
