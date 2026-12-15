#!/usr/bin/env bash
# =============================================================================
# Implanta a bancada completa numa estação Linux (servidor), na ordem do docs/04 §7.0 (achado 75):
# Near-RT RIC J com o RtMgr corrigido, Non-RT RIC (A1-PMS), RDL F1+F2 na kpm-probe, xApps proponentes,
# TS original com AD/QP, rApps, observabilidade (InfluxDB e Grafana), grafo (Neo4j) e o NORI (ns-3 + 5G-LENA).
# Guia completo: docs/04_instalacao_e_operacao.md.
#
#   bash scripts/implantar_servidor.sh pre          # só confere a estação (não altera nada)
#   bash scripts/implantar_servidor.sh tudo         # todas as fases, na ordem
#   bash scripts/implantar_servidor.sh <fase> ...   # uma ou mais fases, na ordem dada
#
# Fases, na ordem de "tudo":
#   pre             ferramentas, cluster, SCTP, memória, disco, repositórios e pacotes externos
#   rtmgr           compila o RtMgr 0.9.6 com o patch das rotas de ACK, se o binário ainda não existir
#   ric             Near-RT RIC (DBaaS, AppMgr, RtMgr, E2Mgr, E2Term, SubMgr, A1 Mediator)
#   nonrtric        A1-PMS e tipos de política no A1 Mediator
#   rdl             kpm-probe com a RDL-N1 e a RDL-N2 (RDL_LEVEL=N12, values-rdl-pods.yaml)
#   xapps           xApps proponentes, uma por pod
#   ts              TS original e pod AD/QP, com a política A1 20008
#   rapps           rApps (Resource_Optimizer_GR e governança)
#   governanca      NetworkPolicies do ric-governance (values-rdl-pods.yaml) e teste da conectividade permitida e bloqueada
#   observabilidade InfluxDB 2 e Grafana no namespace monitoring
#   grafo           Neo4j com o exportador do grafo, lendo GET /kg da RDL na kpm-probe
#   nori            chart nori-ns3 (a primeira compilação leva horas; a fase não espera)
#   ordem           bancada_ordem.sh reparar e verificar
#
# Variáveis: KUBECONFIG (padrão: o do cluster ativo, k3s ou k8s), F2_REPO (padrão ../XApp-RDL-F2), ORAN_DIR (padrão
# ~/oran), XAPPS_ORIGINAIS (padrão ~/xapps-originais), VENV (padrão ~/.venvs/xapp-rdl), NORI_JOBS (padrão 2),
# NORI_MEM (padrão 3584Mi), NORI_IMAGE, NORI_GCC11 (ppa|distro) e APT_MIRROR (chart nori-ns3; docs/04 §C.5),
# KG_FONTE (rdl|teste, padrão rdl), HEAD_ONLY (repassado aos scripts de xApps).
# =============================================================================
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"
export KUBECONFIG="${KUBECONFIG:-$(systemctl is-active --quiet k3s 2>/dev/null && echo /etc/rancher/k3s/k3s.yaml || echo "$HOME/.kube/config")}"   # cluster ativo: k3s ou k8s (scripts/cluster_mode.sh)
export F2_REPO="${F2_REPO:-$REPO/../XApp-RDL-F2}"
export ORAN_DIR="${ORAN_DIR:-$HOME/oran}"
export XAPPS_ORIGINAIS="${XAPPS_ORIGINAIS:-$HOME/xapps-originais}"
export VENV="${VENV:-$HOME/.venvs/xapp-rdl}"
export PYTHON="${PYTHON:-$VENV/bin/python}"
NORI_JOBS="${NORI_JOBS:-2}"
NORI_MEM="${NORI_MEM:-3584Mi}"
KG_FONTE="${KG_FONTE:-rdl}"
TS_BUNDLE_DIR="${TS_BUNDLE_DIR:-$XAPPS_ORIGINAIS/ts-pod-bundle}"
RTMGR_BIN="${RTMGR_RDL_DIR:-$ORAN_DIR/rtmgr-rdl}/rtmgr"
FASES_TUDO=(pre rtmgr ric nonrtric rdl xapps ts rapps governanca observabilidade grafo nori ordem)

say() { echo "[$(date +%H:%M:%S)] $*"; }
ok() { echo "  ok    $*"; }
aviso() { echo "  AVISO $*"; AVISOS=$((AVISOS + 1)); }
falha() { echo "  FALHA $*"; FALHAS=$((FALHAS + 1)); }

fase_pre() {
  FALHAS=0; AVISOS=0
  say "ferramentas"
  for c in git kubectl helm python3 curl gzip base64 sha256sum awk sed patch; do
    command -v "$c" >/dev/null && ok "$c" || falha "$c ausente"
  done
  if command -v helm >/dev/null; then
    hv="$(helm version --template '{{.Version}}' 2>/dev/null || true)"
    case "$hv" in v4.*) ok "helm $hv" ;; *) falha "helm $hv: o plugin pós-renderizador do RIC exige o Helm 4" ;; esac
  fi
  say "cluster"
  if kubectl get nodes >/dev/null 2>&1; then
    n="$(kubectl get nodes --no-headers | wc -l)"
    kubectl get nodes --no-headers | awk '{print "  nó   " $1, $2, $5}'
    [ "$n" -eq 1 ] && ok "um nó" || aviso "$n nós: o RtMgr corrigido e o pacote do TS são montados por hostPath; use um nó só ou fixe os pods no nó que tem os arquivos"
    kubectl get storageclass local-path >/dev/null 2>&1 && ok "storageclass local-path" || falha "storageclass local-path ausente (NORI, kpm-probe)"
  else
    falha "kubectl não alcança o cluster (KUBECONFIG=$KUBECONFIG)"
  fi
  say "kernel"
  if lsmod 2>/dev/null | grep -q '^sctp' || modprobe -n sctp 2>/dev/null; then ok "módulo sctp"; else falha "módulo sctp ausente (E2 Setup do NORI ao E2Term)"; fi
  say "recursos"
  mem_gb="$(awk '/MemTotal/ {printf "%d", $2/1048576}' /proc/meminfo)"
  cpus="$(nproc)"
  # dados do cluster: /var/lib/rancher no k3s; containerd do sistema no k8s (kubeadm, docs/08, Parte A)
  ddir=/var/lib/rancher; systemctl is-active --quiet kubelet 2>/dev/null && ddir=/var/lib/containerd
  [ -d "$ddir" ] || ddir=/
  disco_gb="$(df -BG --output=avail "$ddir" 2>/dev/null | tail -1 | tr -dc 0-9 || echo 0)"
  [ "$mem_gb" -ge 16 ] && ok "memória ${mem_gb} GB" || aviso "memória ${mem_gb} GB (recomendado 16 GB ou mais; ver docs/04 §A.2)"
  [ "$cpus" -ge 8 ] && ok "${cpus} CPUs" || aviso "${cpus} CPUs (recomendado 8 ou mais)"
  [ "${disco_gb:-0}" -ge 60 ] && ok "disco livre ${disco_gb} GB em $ddir" || aviso "disco livre ${disco_gb:-?} GB em $ddir (recomendado 60 GB ou mais)"
  say "repositórios"
  if git -C "$REPO" rev-parse HEAD >/dev/null 2>&1; then ok "XApp-RDL-F1 em $(git -C "$REPO" rev-parse --short HEAD)"; else falha "XApp-RDL-F1 não é um repositório git"; fi
  if git -C "$F2_REPO" rev-parse HEAD >/dev/null 2>&1; then ok "XApp-RDL-F2 em $(git -C "$F2_REPO" rev-parse --short HEAD)"; else falha "XApp-RDL-F2 ausente em $F2_REPO (F2_REPO)"; fi
  for f in scripts/deploy_ric.sh scripts/deploy_xapps.sh scripts/deploy_ts_original.sh scripts/deploy_rapps.sh \
           scripts/lib_pacote.sh scripts/bancada_ordem.sh deploy/ric/rtmgr-rdl/0001-rotas-ack-so-para-quem-declara.patch \
           deploy/helm/nori-ns3/files/patches/0004-rdl-control-no-tempo-simulado.patch; do
    if git -C "$REPO" ls-files --error-unmatch "$f" >/dev/null 2>&1; then ok "$f no git"; else falha "$f fora do git (faça o commit e o push na estação de origem)"; fi
  done
  say "pacotes fora do git"
  [ -x "$PYTHON" ] && ok "Python do venv $PYTHON" || falha "venv ausente em $VENV (docs/04 §A.3.4)"
  [ -x "$RTMGR_BIN" ] && ok "RtMgr corrigido $(sha256sum "$RTMGR_BIN" | cut -c1-12)" || aviso "RtMgr corrigido ausente: a fase rtmgr compila"
  [ -f "$TS_BUNDLE_DIR/MANIFEST.sha256" ] && ok "pacote do TS em $TS_BUNDLE_DIR" || aviso "pacote do TS ausente em $TS_BUNDLE_DIR (docs/04 §A.3.5); a fase ts vai falhar"
  say "pre: $FALHAS falha(s), $AVISOS aviso(s)"
  [ "$FALHAS" -eq 0 ]
}

fase_rtmgr() {
  if [ -x "$RTMGR_BIN" ]; then say "RtMgr corrigido já existe ($(sha256sum "$RTMGR_BIN" | cut -c1-12)); nada a compilar"; return; fi
  bash deploy/ric/rtmgr-rdl/build_rtmgr_rdl.sh tudo
}

fase_ric() { bash scripts/deploy_ric.sh; }

fase_nonrtric() { bash scripts/smo/deploy_a1pms.sh; }

fase_rdl() {
  RDL_LEVEL=N12 bash scripts/deploy_kpm_probe.sh -f deploy/helm/xapp-kpm-probe/values-rdl-pods.yaml
}

fase_xapps() { bash scripts/deploy_xapps.sh; }

fase_ts() { TS_BUNDLE_DIR="$TS_BUNDLE_DIR" bash scripts/deploy_ts_original.sh; }

fase_rapps() { bash scripts/deploy_rapps.sh; }

fase_observabilidade() { bash scripts/observe/deploy_observability.sh; }

fase_grafo() {
  case "$KG_FONTE" in
    teste)
      # Grafo do RDL-N1 decidindo o catálogo, sem ns-3, para conferir o Neo4j sem a RDL no ar. Não é evidência
      # experimental (docs/02, Parte B).
      local kg; kg="$(mktemp --suffix=.json)"
      "$PYTHON" scripts/kg/dump_catalog_kg.py --out "$kg"
      helm upgrade --install kg-neo4j deploy/helm/kg-neo4j -n nonrtric --create-namespace \
        --set testSource.enabled=true --set-file testSource.kgJson="$kg"
      rm -f "$kg" ;;
    rdl)
      # O CronJob lê GET /kg?full=true da RDL na kpm-probe (source.url do chart; docs/04 §A.6)
      helm upgrade --install kg-neo4j deploy/helm/kg-neo4j -n nonrtric --create-namespace ;;
    *) echo "KG_FONTE inválido: $KG_FONTE (rdl|teste)" >&2; return 64 ;;
  esac
  kubectl -n nonrtric rollout status deploy/kg-neo4j --timeout=600s
}

fase_nori() {
  # NORI_IMAGE/NORI_GCC11/APT_MIRROR: base ubuntu:22.04 com gcc-11 da distribuição, para redes sem acesso
  # ao PPA do Launchpad (docs/04 §C.5, achado 80). Vazias, valem os padrões do chart (20.04 + PPA).
  local extra=()
  [ -n "${NORI_IMAGE:-}" ] && extra+=(--set image="$NORI_IMAGE")
  [ -n "${NORI_GCC11:-}" ] && extra+=(--set toolchain.gcc11Source="$NORI_GCC11")
  [ -n "${APT_MIRROR:-}" ] && extra+=(--set aptMirror="$APT_MIRROR")
  helm upgrade --install nori-ns3 deploy/helm/nori-ns3 -n ricsim --create-namespace \
    --set build.jobs="$NORI_JOBS" --set resources.limits.memory="$NORI_MEM" "${extra[@]}"
  say "NORI compilando no pod (a primeira vez leva horas). Acompanhe com:"
  echo "  kubectl -n ricsim logs -f deploy/nori-ns3"
  echo "  kubectl -n ricsim exec deploy/nori-ns3 -- test -f /workspace/READY && echo pronto"
}

pod_de() {  # pod_de <ns> <seletor> -> nome do primeiro pod pronto, ou vazio
  kubectl -n "$1" get pods -l "$2" --field-selector=status.phase=Running -o jsonpath='{.items[0].metadata.name}' 2>/dev/null || true
}

conecta() {  # conecta <ns> <pod> <host> <porta> -> 0 se a conexão TCP abre em 3 s
  kubectl -n "$1" exec "$2" -- python3 -c \
    'import socket, sys; socket.create_connection((sys.argv[1], int(sys.argv[2])), 3).close()' "$3" "$4" >/dev/null 2>&1
}

espera_conexao() {  # espera_conexao <permitida|bloqueada> <descrição> <ns> <pod> <host> <porta>
  local esperado="$1" desc="$2" ns="$3" pod="$4" host="$5" porta="$6"
  if [ -z "$pod" ]; then aviso "$desc: sem pod de origem pronto, não conferido"; return; fi
  if conecta "$ns" "$pod" "$host" "$porta"; then r=permitida; else r=bloqueada; fi
  [ "$r" = "$esperado" ] && ok "$desc: $r" || falha "$desc: $r, esperado $esperado"
}

verificar_governanca() {
  FALHAS=0; AVISOS=0
  local e2t=service-ricplt-e2term-rmr-alpha.ricplt rdl_rmr=service-ricxapp-kpm-probe-rmr.ricxapp
  local rdl_http=service-ricxapp-kpm-probe-http.ricxapp
  say "governança: as políticas selecionam pods?"
  [ -n "$(pod_de ricplt app=ricplt-e2term-alpha)" ] && ok "E2Term (app=ricplt-e2term-alpha)" || falha "nenhum pod com app=ricplt-e2term-alpha: ajuste ricplt.e2termPodLabels"
  [ -n "$(pod_de ricxapp app.kubernetes.io/name=kpm-probe)" ] && ok "RDL (kpm-probe)" || falha "kpm-probe sem pod pronto"
  say "governança: conectividade (o kube-router aplica as políticas em alguns segundos)"
  sleep 10
  local probe prop ts rapp
  probe="$(pod_de ricxapp app.kubernetes.io/name=kpm-probe)"
  prop="$(pod_de ricxapp app.kubernetes.io/part-of=xapps-proponentes)"
  ts="$(pod_de ricxapp app.kubernetes.io/name=xapp-ts-original)"
  rapp="$(pod_de nonrtric app.kubernetes.io/part-of=rdl-rapps)"
  espera_conexao permitida "RDL -> E2Term RMR 38000 (RIC Control)" ricxapp "$probe" "$e2t" 38000
  espera_conexao bloqueada "proponente -> E2Term RMR 38000" ricxapp "$prop" "$e2t" 38000
  espera_conexao permitida "proponente -> RDL RMR 4560 (propostas)" ricxapp "$prop" "$rdl_rmr" 4560
  espera_conexao bloqueada "TS original (sem rótulo de proponente) -> RDL RMR 4560" ricxapp "$ts" "$rdl_rmr" 4560
  espera_conexao permitida "rApp (nonrtric) -> RDL HTTP 8080 (/governance, /kg)" nonrtric "$rapp" "$rdl_http" 8080
  say "governança: $FALHAS falha(s), $AVISOS aviso(s)"
  if [ "$FALHAS" -ne 0 ]; then
    echo "  para desfazer: helm -n ricplt uninstall ric-governance" >&2
    return 1
  fi
}

fase_governanca() {
  helm upgrade --install ric-governance deploy/helm/ric-governance -n ricplt \
    -f deploy/helm/ric-governance/values-rdl-pods.yaml
  verificar_governanca
}

fase_ordem() {
  bash scripts/bancada_ordem.sh reparar || true
  bash scripts/bancada_ordem.sh verificar
}

[ $# -ge 1 ] || { sed -n '2,30p' "$0"; exit 64; }
if [ "$1" = tudo ]; then set -- "${FASES_TUDO[@]}"; fi
for f in "$@"; do
  declare -F "fase_$f" >/dev/null || { echo "fase desconhecida: $f" >&2; exit 64; }
done
for f in "$@"; do
  say "===== fase $f"
  "fase_$f"
done
say "concluído: $*"
