#!/usr/bin/env bash
# =============================================================================
# install_k8s_kubeadm.sh — Cluster Kubernetes (kubeadm, nó único) no WSL2
#
# Substitui o k3s da bancada por um Kubernetes upstream (kubeadm + containerd
# + Flannel + kube-router para NetworkPolicy + local-path-provisioner +
# metrics-server), mantendo o que os charts do projeto
# esperam: StorageClass padrão "local-path", namespaces criados pelos scripts,
# NodePorts no intervalo padrão (E2Term SCTP em 32222) e SCTP habilitado.
#
# Uso (Ubuntu 24.04 no WSL2 com systemd=true em /etc/wsl.conf):
#   sudo bash scripts/install_k8s_kubeadm.sh            # instala ou confere
#   sudo bash scripts/install_k8s_kubeadm.sh --status   # só mostra o estado
#   sudo bash scripts/install_k8s_kubeadm.sh --reset    # kubeadm reset (apaga o cluster k8s)
#   sudo bash scripts/install_k8s_kubeadm.sh --restore-k3s  # volta para o k3s (= cluster_mode.sh k3s)
#
# Sem sudo no WSL:  wsl -d Ubuntu -u root -- bash scripts/install_k8s_kubeadm.sh
#
# O k3s NÃO é desinstalado: as duas modalidades ficam instaladas e se alterna
# entre elas com scripts/cluster_mode.sh {k3s|k8s|status} (só uma roda por vez).
# =============================================================================
set -euo pipefail

K8S_MINOR="${K8S_MINOR:-v1.36}"            # repositório pkgs.k8s.io
K8S_PKG_VERSION="${K8S_PKG_VERSION:-1.36.7-1.1}"
K8S_VERSION="${K8S_VERSION:-v1.36.7}"
NODE_IP="${NODE_IP:-10.250.0.10}"           # IP fixo numa interface dummy (o IP do eth0 do WSL muda a cada boot)
NODE_IFACE="${NODE_IFACE:-k8s0}"
POD_CIDR="${POD_CIDR:-10.244.0.0/16}"       # padrão do Flannel
SVC_CIDR="${SVC_CIDR:-10.96.0.0/12}"
CLUSTER_NAME="${CLUSTER_NAME:-rdl-k8s}"
FLANNEL_VERSION="${FLANNEL_VERSION:-v0.28.11}"
LOCAL_PATH_VERSION="${LOCAL_PATH_VERSION:-v0.0.37}"
METRICS_SERVER_VERSION="${METRICS_SERVER_VERSION:-v0.9.1}"
KUBE_ROUTER_VERSION="${KUBE_ROUTER_VERSION:-v2.12.0}"
NETPOL="${NETPOL:-1}"                       # 1: kube-router aplica NetworkPolicy (Flannel sozinho não aplica)
TARGET_USER="${TARGET_USER:-${SUDO_USER:-$(getent passwd 1000 | cut -d: -f1)}}"
STOP_DOCKER_LABS="${STOP_DOCKER_LABS:-1}"  # para k3d/Rancher/Grafana do Docker (reversível: docker start)

log()  { printf '\033[1;34m[k8s]\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[k8s][aviso]\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[1;31m[k8s][erro]\033[0m %s\n' "$*" >&2; exit 1; }

KCFG=/etc/kubernetes/admin.conf
kc() { kubectl --kubeconfig "$KCFG" "$@"; }

status() {
  echo "== serviços"; systemctl is-active k3s kubelet containerd 2>/dev/null | paste <(echo -e "k3s\nkubelet\ncontainerd") - || true
  echo "== interface ${NODE_IFACE}"; ip -4 addr show "${NODE_IFACE}" 2>/dev/null | grep inet || echo "ausente"
  if [[ -f $KCFG ]]; then
    echo "== nós"; kc get nodes -o wide || true
    echo "== pods do sistema"; kc get pods -A -o wide | grep -E "kube-system|kube-flannel|local-path" || true
    echo "== storageclass"; kc get sc || true
  fi
}

restore_k3s() {   # as duas modalidades ficam instaladas; a alternância fica em cluster_mode.sh
  bash "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/cluster_mode.sh" k3s
}

reset_cluster() {
  log "kubeadm reset (apaga o cluster k8s; o k3s não é afetado)"
  kubeadm reset -f --cri-socket unix:///run/containerd/containerd.sock || true
  rm -rf /etc/cni/net.d/10-flannel.conflist /var/lib/cni /run/flannel
  ip link del cni0 2>/dev/null || true
  ip link del flannel.1 2>/dev/null || true
  iptables -F && iptables -t nat -F && iptables -t mangle -F && iptables -X || true
}

case "${1:-}" in
  --status) status; exit 0 ;;
  --restore-k3s) restore_k3s; exit 0 ;;
  --reset) reset_cluster; exit 0 ;;
  ""|--install) ;;
  *) die "opção desconhecida: $1" ;;
esac

[[ $EUID -eq 0 ]] || die "rode como root (sudo, ou wsl -u root)"
[[ "$(ps -p 1 -o comm=)" == "systemd" ]] || die "systemd não é o PID 1; defina [boot] systemd=true em /etc/wsl.conf e rode 'wsl --shutdown'"

# -----------------------------------------------------------------------------
# 1. Desliga o k3s (sem desinstalar) e libera memória do WSL
# -----------------------------------------------------------------------------
if systemctl list-unit-files k3s.service >/dev/null 2>&1 && systemctl is-enabled k3s >/dev/null 2>&1; then
  log "Parando e desabilitando o k3s (dados preservados em /var/lib/rancher/k3s)"
  systemctl disable --now k3s || true
fi
if [[ -x /usr/local/bin/k3s-killall.sh ]] && pgrep -f "containerd-shim.*k3s" >/dev/null 2>&1; then
  log "Encerrando pods remanescentes do k3s e limpando a rede dele (cni0/flannel.1)"
  /usr/local/bin/k3s-killall.sh >/dev/null 2>&1 || true
fi
if [[ "$STOP_DOCKER_LABS" == "1" ]] && command -v docker >/dev/null; then
  mapfile -t labs < <(docker ps -q --filter "name=k3d-" --filter "status=running"; docker ps -q --filter "name=rancher-server"; docker ps -q --filter "name=oran-grafana"; docker ps -q --filter "name=oran-influxdb")
  if (( ${#labs[@]} )); then
    log "Parando contêineres Docker que disputam memória (k3d/Rancher/Grafana/InfluxDB): reversível com 'docker start'"
    docker stop "${labs[@]}" >/dev/null || true
  fi
fi

# -----------------------------------------------------------------------------
# 2. Kernel: módulos e sysctl persistentes (SCTP para o E2Term)
# -----------------------------------------------------------------------------
log "Módulos do kernel e sysctl"
cat >/etc/modules-load.d/k8s-rdl.conf <<'EOF'
overlay
br_netfilter
sctp
EOF
for m in overlay br_netfilter sctp; do modprobe "$m" 2>/dev/null || grep -qw "$m" /proc/filesystems || warn "módulo $m indisponível"; done
cat >/etc/sysctl.d/99-k8s-rdl.conf <<'EOF'
net.bridge.bridge-nf-call-iptables  = 1
net.bridge.bridge-nf-call-ip6tables = 1
net.ipv4.ip_forward                 = 1
# dois RICs no mesmo nó (fila dupla): com o padrão de 128, RtMgr e AppMgr caem com "too many open files"
fs.inotify.max_user_instances       = 1024
EOF
sysctl --system >/dev/null || warn "sysctl --system com avisos"

# -----------------------------------------------------------------------------
# 3. IP estável do nó: interface dummy (o eth0 do WSL muda de IP a cada boot,
#    o que invalidaria os certificados do kubeadm)
# -----------------------------------------------------------------------------
log "Interface ${NODE_IFACE} com IP fixo ${NODE_IP}"
cat >/etc/systemd/system/k8s-node-ip.service <<EOF
[Unit]
Description=IP fixo do nó Kubernetes (${NODE_IFACE} ${NODE_IP})
Before=kubelet.service containerd.service
After=network-pre.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/sh -c 'ip link show ${NODE_IFACE} >/dev/null 2>&1 || ip link add ${NODE_IFACE} type dummy; ip addr replace ${NODE_IP}/32 dev ${NODE_IFACE}; ip link set ${NODE_IFACE} up'

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now k8s-node-ip.service
systemctl restart k8s-node-ip.service

# -----------------------------------------------------------------------------
# 4. Pacotes: kubeadm/kubelet/kubectl fixados + utilitários
# -----------------------------------------------------------------------------
if ! dpkg -s kubeadm 2>/dev/null | grep -q "Version: ${K8S_PKG_VERSION}"; then
  log "Instalando kubeadm/kubelet/kubectl ${K8S_PKG_VERSION} (pkgs.k8s.io ${K8S_MINOR})"
  export DEBIAN_FRONTEND=noninteractive
  apt-cache show conntrack >/dev/null 2>&1 || apt-get update -qq || warn "apt-get update com avisos"
  apt-get install -y -qq apt-transport-https ca-certificates curl gpg conntrack socat ethtool ipset >/dev/null
  install -d -m 0755 /etc/apt/keyrings
  curl -fsSL "https://pkgs.k8s.io/core:/stable:/${K8S_MINOR}/deb/Release.key" | gpg --dearmor --yes -o /etc/apt/keyrings/kubernetes-apt-keyring.gpg
  echo "deb [signed-by=/etc/apt/keyrings/kubernetes-apt-keyring.gpg] https://pkgs.k8s.io/core:/stable:/${K8S_MINOR}/deb/ /" >/etc/apt/sources.list.d/kubernetes.list
  apt-get update -qq -o Dir::Etc::sourcelist=sources.list.d/kubernetes.list -o Dir::Etc::sourceparts=- -o APT::Get::List-Cleanup=0
  apt-mark unhold kubeadm kubelet kubectl >/dev/null 2>&1 || true
  apt-get install -y -qq --allow-downgrades "kubeadm=${K8S_PKG_VERSION}" "kubelet=${K8S_PKG_VERSION}" "kubectl=${K8S_PKG_VERSION}" cri-tools >/dev/null
  apt-mark hold kubeadm kubelet kubectl >/dev/null
fi
dpkg -s cri-tools >/dev/null 2>&1 || apt-get install -y -qq cri-tools >/dev/null
# O instalador do k3s cria /usr/local/bin/crictl -> k3s, que fala com o containerd do k3s e vem antes
# de /usr/bin no PATH. Renomeia o link (reversível; --restore-k3s recria).
if [[ -L /usr/local/bin/crictl && "$(readlink /usr/local/bin/crictl)" == "k3s" ]]; then
  mv /usr/local/bin/crictl /usr/local/bin/crictl.k3s
fi
log "kubeadm $(kubeadm version -o short)"

# -----------------------------------------------------------------------------
# 5. containerd: CRI habilitado + cgroup systemd (o mesmo daemon do Docker;
#    o Docker usa o namespace 'moby' e o Kubernetes o 'k8s.io')
# -----------------------------------------------------------------------------
if grep -q 'disabled_plugins = \["cri"\]' /etc/containerd/config.toml 2>/dev/null || ! grep -q "SystemdCgroup = true" /etc/containerd/config.toml 2>/dev/null; then
  log "Configurando containerd para o Kubernetes (backup em /etc/containerd/config.toml.bak-*)"
  [[ -f /etc/containerd/config.toml ]] && cp /etc/containerd/config.toml "/etc/containerd/config.toml.bak-$(date +%Y%m%d%H%M%S)"
  containerd config default >/etc/containerd/config.toml
  sed -i 's/SystemdCgroup = false/SystemdCgroup = true/' /etc/containerd/config.toml
  grep -q "SystemdCgroup = true" /etc/containerd/config.toml || die "não achei SystemdCgroup no config do containerd"
  systemctl restart containerd
fi
cat >/etc/crictl.yaml <<'EOF'
runtime-endpoint: unix:///run/containerd/containerd.sock
image-endpoint: unix:///run/containerd/containerd.sock
timeout: 10
EOF

# -----------------------------------------------------------------------------
# 6. kubeadm init (nó único). Swap do WSL fica ligado: kubelet com failSwapOn=false
# -----------------------------------------------------------------------------
if [[ ! -f $KCFG ]]; then
  log "kubeadm init ${K8S_VERSION} (advertise ${NODE_IP}, pods ${POD_CIDR})"
  cfg=$(mktemp /tmp/kubeadm-XXXX.yaml)
  cat >"$cfg" <<EOF
apiVersion: kubeadm.k8s.io/v1beta4
kind: InitConfiguration
localAPIEndpoint:
  advertiseAddress: ${NODE_IP}
  bindPort: 6443
nodeRegistration:
  criSocket: unix:///run/containerd/containerd.sock
  kubeletExtraArgs:
    - name: node-ip
      value: ${NODE_IP}
  ignorePreflightErrors:
    - Swap
---
apiVersion: kubeadm.k8s.io/v1beta4
kind: ClusterConfiguration
clusterName: ${CLUSTER_NAME}
kubernetesVersion: ${K8S_VERSION}
controlPlaneEndpoint: ${NODE_IP}:6443
networking:
  podSubnet: ${POD_CIDR}
  serviceSubnet: ${SVC_CIDR}
apiServer:
  certSANs: ["${NODE_IP}", "127.0.0.1", "localhost"]
---
apiVersion: kubelet.config.k8s.io/v1beta1
kind: KubeletConfiguration
cgroupDriver: systemd
failSwapOn: false
memorySwap:
  swapBehavior: NoSwap
---
apiVersion: kubeproxy.config.k8s.io/v1alpha1
kind: KubeProxyConfiguration
mode: iptables
EOF
  kubeadm config images pull --config "$cfg"
  kubeadm init --config "$cfg" --upload-certs | tee /var/log/kubeadm-init.log
  rm -f "$cfg"
fi
systemctl enable --now kubelet >/dev/null 2>&1

# kubeconfig para o usuário (backup do anterior)
if [[ -n "$TARGET_USER" ]] && id "$TARGET_USER" >/dev/null 2>&1; then
  home=$(getent passwd "$TARGET_USER" | cut -d: -f6)
  install -d -o "$TARGET_USER" -g "$TARGET_USER" -m 0700 "$home/.kube"
  if [[ -f "$home/.kube/config" ]] && ! cmp -s "$KCFG" "$home/.kube/config"; then
    cp "$home/.kube/config" "$home/.kube/config.bak-$(date +%Y%m%d%H%M%S)"
  fi
  install -o "$TARGET_USER" -g "$TARGET_USER" -m 0600 "$KCFG" "$home/.kube/config"
  log "kubeconfig copiado para $home/.kube/config"
fi
install -d -m 0700 /root/.kube && install -m 0600 "$KCFG" /root/.kube/config

log "Aguardando o API server"
for _ in $(seq 1 60); do kc get --raw=/readyz >/dev/null 2>&1 && break; sleep 2; done

# Nó único: control-plane também recebe cargas
kc taint nodes --all node-role.kubernetes.io/control-plane- >/dev/null 2>&1 || true

# -----------------------------------------------------------------------------
# 7. CNI (Flannel), StorageClass padrão (local-path) e metrics-server
# -----------------------------------------------------------------------------
if ! kc get ds -n kube-flannel kube-flannel-ds >/dev/null 2>&1; then
  log "Flannel ${FLANNEL_VERSION}"
  kc apply -f "https://github.com/flannel-io/flannel/releases/download/${FLANNEL_VERSION}/kube-flannel.yml"
fi
# O Flannel não aplica NetworkPolicy. O k3s aplica (kube-router embutido), e o chart ric-governance
# depende disso. Mesmo arranjo do k3s: kube-router só como firewall de NetworkPolicy, ao lado do Flannel.
if [[ "$NETPOL" == "1" ]] && ! kc get ds -n kube-system kube-router >/dev/null 2>&1; then
  log "kube-router ${KUBE_ROUTER_VERSION} (só NetworkPolicy, como no k3s)"
  curl -fsSL "https://raw.githubusercontent.com/cloudnativelabs/kube-router/${KUBE_ROUTER_VERSION}/daemonset/kube-router-firewall-daemonset.yaml" \
    | sed -e "s#image: docker.io/cloudnativelabs/kube-router\$#image: docker.io/cloudnativelabs/kube-router:${KUBE_ROUTER_VERSION}#" \
          -e 's#imagePullPolicy: Always#imagePullPolicy: IfNotPresent#' \
    | kc apply -f -
fi
if ! kc get sc local-path >/dev/null 2>&1; then
  log "local-path-provisioner ${LOCAL_PATH_VERSION} (StorageClass padrão 'local-path', igual ao k3s)"
  kc apply -f "https://raw.githubusercontent.com/rancher/local-path-provisioner/${LOCAL_PATH_VERSION}/deploy/local-path-storage.yaml"
  kc patch storageclass local-path -p '{"metadata":{"annotations":{"storageclass.kubernetes.io/is-default-class":"true"}}}'
fi
if ! kc get deploy -n kube-system metrics-server >/dev/null 2>&1; then
  log "metrics-server ${METRICS_SERVER_VERSION} (kubectl top)"
  kc apply -f "https://github.com/kubernetes-sigs/metrics-server/releases/download/${METRICS_SERVER_VERSION}/components.yaml"
  kc -n kube-system patch deploy metrics-server --type=json \
    -p '[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]'
fi

log "Aguardando nó Ready e CoreDNS"
kc wait --for=condition=Ready node --all --timeout=300s
kc -n kube-system rollout status deploy/coredns --timeout=300s
kc -n local-path-storage rollout status deploy/local-path-provisioner --timeout=300s || true

status
log "Pronto. Use: export KUBECONFIG=\$HOME/.kube/config"
log "Mantenha uma sessão do Ubuntu aberta (ex.: 'wsl -d Ubuntu -- sleep infinity' no PowerShell); sem sessão o WSL desliga o cluster."
