#!/usr/bin/env bash
# =============================================================================
# cluster_mode.sh — alterna a bancada entre os dois clusters instalados no WSL
#
#   k3s  — k3s nativo (scripts/install_k3s_service.sh)        KUBECONFIG=/etc/rancher/k3s/k3s.yaml
#   k8s  — Kubernetes upstream via kubeadm (scripts/install_k8s_kubeadm.sh)  KUBECONFIG=~/.kube/config
#
# Uso (Ubuntu do WSL):
#   bash scripts/cluster_mode.sh status        # qual está ativo, nós e pods (sem root)
#   sudo bash scripts/cluster_mode.sh k8s      # para o k3s e liga o k8s
#   sudo bash scripts/cluster_mode.sh k3s      # para o k8s e liga o k3s
# Do Windows, sem sudo: wsl -d Ubuntu -u root -- bash scripts/cluster_mode.sh k8s
#
# Os dois não rodam ao mesmo tempo: disputam as portas 6443/10250, os nomes de interface do
# Flannel (cni0, flannel.1, /run/flannel/subnet.env) e a memória do WSL. Cada cluster guarda as
# próprias cargas (o k3s no containerd embutido e em /var/lib/rancher/k3s; o k8s no containerd do
# sistema, no etcd e em /opt/local-path-provisioner): alternar não apaga nada, mas a bancada
# implantada num cluster não aparece no outro. Os scripts do projeto escolhem o KUBECONFIG pelo
# serviço ativo.
# =============================================================================
set -euo pipefail

CRI=unix:///run/containerd/containerd.sock
say()  { printf '\033[1;34m[modo]\033[0m %s\n' "$*"; }
die()  { printf '\033[1;31m[modo][erro]\033[0m %s\n' "$*" >&2; exit 1; }

active() {
  if systemctl is-active --quiet kubelet 2>/dev/null; then echo k8s
  elif systemctl is-active --quiet k3s 2>/dev/null; then echo k3s
  else echo nenhum; fi
}

clean_flannel_net() {   # rede do Flannel compartilhada pelos dois (mesmos nomes, sub-redes diferentes)
  ip link del cni0 2>/dev/null || true
  ip link del flannel.1 2>/dev/null || true
  rm -f /run/flannel/subnet.env
}

wait_ready() {  # wait_ready <kubeconfig>
  for _ in $(seq 1 90); do
    kubectl --kubeconfig "$1" get --raw=/readyz >/dev/null 2>&1 && break; sleep 2
  done
  kubectl --kubeconfig "$1" wait --for=condition=Ready node --all --timeout=300s
}

status() {
  local m; m=$(active)
  echo "cluster ativo: $m"
  printf '  k3s:     %s (%s)\n' "$(systemctl is-active k3s 2>/dev/null || true)" "$(systemctl is-enabled k3s 2>/dev/null || echo ausente)"
  printf '  kubelet: %s (%s)\n' "$(systemctl is-active kubelet 2>/dev/null || true)" "$(systemctl is-enabled kubelet 2>/dev/null || echo ausente)"
  case "$m" in
    k3s) export KUBECONFIG=/etc/rancher/k3s/k3s.yaml ;;
    k8s) export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/config}" ;;
    *) return 0 ;;
  esac
  echo "KUBECONFIG=$KUBECONFIG"
  kubectl get nodes -o wide || true
  kubectl get pods -A --no-headers 2>/dev/null | awk '{print $1}' | sort | uniq -c || true
}

to_k8s() {
  [[ -f /etc/kubernetes/admin.conf ]] || die "cluster k8s não instalado; rode: sudo bash scripts/install_k8s_kubeadm.sh"
  say "parando o k3s (dados preservados)"
  systemctl disable --now k3s 2>/dev/null || true
  [[ -x /usr/local/bin/k3s-killall.sh ]] && /usr/local/bin/k3s-killall.sh >/dev/null 2>&1 || true
  clean_flannel_net
  # o link crictl -> k3s fala com o containerd do k3s; no modo k8s, o crictl oficial (/usr/bin)
  [[ -L /usr/local/bin/crictl ]] && mv /usr/local/bin/crictl /usr/local/bin/crictl.k3s
  say "ligando containerd e kubelet"
  systemctl start k8s-node-ip.service 2>/dev/null || true
  systemctl enable --now containerd kubelet
  wait_ready /etc/kubernetes/admin.conf
  say "modo k8s ativo — export KUBECONFIG=\$HOME/.kube/config"
}

to_k3s() {
  [[ -x /usr/local/bin/k3s ]] || die "k3s não instalado (/usr/local/bin/k3s)"
  say "parando o kubelet e os pods do k8s (cluster preservado em /etc/kubernetes e no etcd)"
  systemctl disable --now kubelet 2>/dev/null || true
  # parar o kubelet não para os contêineres: o API server do k8s seguraria a porta 6443
  if command -v /usr/bin/crictl >/dev/null; then
    pods=$(/usr/bin/crictl -r "$CRI" pods -q 2>/dev/null || true)
    [[ -n "$pods" ]] && /usr/bin/crictl -r "$CRI" stopp $pods >/dev/null 2>&1 || true
  fi
  clean_flannel_net
  [[ -e /usr/local/bin/crictl.k3s && ! -e /usr/local/bin/crictl ]] && mv /usr/local/bin/crictl.k3s /usr/local/bin/crictl
  say "ligando o k3s"
  systemctl enable --now k3s
  wait_ready /etc/rancher/k3s/k3s.yaml
  say "modo k3s ativo — export KUBECONFIG=/etc/rancher/k3s/k3s.yaml"
}

case "${1:-status}" in
  status) status ;;
  k8s) [[ $EUID -eq 0 ]] || die "rode como root (sudo)"; to_k8s; status ;;
  k3s) [[ $EUID -eq 0 ]] || die "rode como root (sudo)"; to_k3s; status ;;
  *) die "uso: $0 {status|k8s|k3s}" ;;
esac
