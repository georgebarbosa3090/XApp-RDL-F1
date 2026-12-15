#!/usr/bin/env bash
# Memória ocupada por pod (memory.current do cgroup v2 do pod, em MB) e o limite de cada um, mais o disponível no
# WSL (docs/01 §B.7). Lê /sys/fs/cgroup/kubepods.slice; não usa o metrics-server.
# Uso (Ubuntu do WSL): bash scripts/observe/pods_memory.sh [--json] [namespace ...]
#   sem namespace: todos menos kube-system
set -euo pipefail
export KUBECONFIG="${KUBECONFIG:-$(systemctl is-active --quiet k3s 2>/dev/null && echo /etc/rancher/k3s/k3s.yaml || echo "$HOME/.kube/config")}"   # cluster ativo: k3s ou k8s (scripts/cluster_mode.sh)
JSON=0
if [ "${1:-}" = "--json" ]; then JSON=1; shift; fi
NS_FILTER="$*"
kubectl get pods -A -o jsonpath='{range .items[*]}{.metadata.namespace}{" "}{.metadata.name}{" "}{.metadata.uid}{" "}{.status.phase}{" "}{.spec.containers[*].resources.limits.memory}{"\n"}{end}' |
while read -r ns name uid phase limit; do
  [ "$ns" = kube-system ] && continue
  if [ -n "$NS_FILTER" ] && ! grep -qw -- "$ns" <<<"$NS_FILTER"; then continue; fi
  [ "$phase" = Running ] || continue
  dir="$(find /sys/fs/cgroup/kubepods.slice -maxdepth 2 -type d -name "*pod${uid//-/_}.slice" 2>/dev/null | head -1)"
  [ -n "$dir" ] || continue
  cur=$(( $(cat "$dir/memory.current") / 1048576 ))
  echo "$ns $name $cur ${limit:--}"
done | sort -k3 -n -r | {
  if [ "$JSON" = 1 ]; then
    python3 -c "
import json, sys
rows = [l.split() for l in sys.stdin if l.strip()]
avail = [int(l.split()[1]) // 1024 for l in open('/proc/meminfo') if l.startswith('MemAvailable')][0]
print(json.dumps({'pods': [{'namespace': r[0], 'pod': r[1], 'memory_current_mb': int(r[2]), 'limit': r[3]} for r in rows],
                  'total_mb': sum(int(r[2]) for r in rows), 'wsl_available_mb': avail}, indent=1))"
  else
    total=0
    printf '%-12s %-52s %8s %10s\n' NAMESPACE POD MB LIMITE
    while read -r ns name cur limit; do
      printf '%-12s %-52s %8s %10s\n' "$ns" "$name" "$cur" "$limit"; total=$((total + cur))
    done
    echo "total dos pods: ${total} MB; disponível no WSL: $(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo) MB"
  fi
}
