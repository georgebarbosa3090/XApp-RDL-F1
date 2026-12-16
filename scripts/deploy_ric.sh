#!/usr/bin/env bash
# =============================================================================
# Implanta o Near-RT RIC O-RAN SC (componentes da cadeia E2) no k3s via Helm: Release J (padrão) ou I.
# Roda no terminal do WSL/Ubuntu, em primeiro plano, sem sudo.
#
#   bash scripts/deploy_ric.sh                 # implanta/atualiza no Release J
#   RIC_RELEASE=i bash scripts/deploy_ric.sh   # Release I (receita e charts do i-release)
#   bash scripts/deploy_ric.sh --status        # só mostra o estado
#
# Release J (ric-dep j-release 505e5ef): e2term e e2mgr 6.0.6, submgr 0.10.2, appmgr 0.5.8; a1mediator 3.2.2,
# rtmgr 0.9.6 e dbaas 0.6.4 são os mesmos do I.
#
# Passos:
#   1. ric-dep (gerrit.o-ran-sc.org) em ~/oran/ric-dep, no commit fixado do release (checkout destacado);
#   2. repositório Helm "local" com o chart ric-common, servido por HTTP em 127.0.0.1:8879
#      (python3 -m http.server; dispensa o chartmuseum/servecm do instalador oficial, que exige sudo);
#   3. helm upgrade --install de dbaas, appmgr, rtmgr, e2mgr, e2term e submgr no namespace ricplt,
#      com deploy/ric/recipe_ric_<release>_release_e2.yaml e o plugin pós-renderizador do Helm 4
#      deploy/ric/helm-postrenderer (RBAC v1beta1 -> v1; remove Ingress v1beta1, usados só com o Kong,
#      que não é implantado);
#   4. espera os pods ficarem prontos e lista os serviços (E2Term SCTP: service-ricplt-e2term-sctp-alpha).
#
# RtMgr com patch (docs/01 §B.6.1): por padrão o pod oficial do RtMgr 0.9.6 roda o binário compilado por
# deploy/ric/rtmgr-rdl/build_rtmgr_rdl.sh (rotas de ACK sem subscrição só para quem as declara),
# montado pelo pós-renderizador. RTMGR_PATCHED=0 volta ao binário da imagem.
#
# DBaaS persistente (gate GA1, docs/07 e docs/09 §A.6.5): por padrão o pós-renderizador dá ao DBaaS um PVC em
# /data (StorageClass padrão do cluster) e liga o AOF do Redis; os tipos e as políticas A1, o RNIB e o estado
# da RDL sobrevivem ao reinício do pod. O volumeClaimTemplates de um StatefulSet não muda por upgrade: na
# primeira vez (ou ao desligar) o StatefulSet do DBaaS é apagado e recriado, o que reinicia o DBaaS; depois,
# rode bash scripts/bancada_ordem.sh reparar. RIC_DBAAS_PERSIST=0 volta ao chart oficial (Redis sem disco).
#
# Variáveis: RIC_RELEASE (j|i, padrão j), KUBECONFIG (padrão: o do cluster ativo, k3s ou k8s), ORAN_DIR (padrão ~/oran),
#            RTMGR_PATCHED (1|0, padrão 1), RTMGR_RDL_DIR (padrão $ORAN_DIR/rtmgr-rdl),
#            RIC_DBAAS_PERSIST (1|0, padrão 1), RIC_DBAAS_PERSIST_SIZE (padrão 1Gi),
#            RIC_DBAAS_STORAGECLASS (padrão: a StorageClass padrão do cluster)
# =============================================================================
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RIC_RELEASE="${RIC_RELEASE:-j}"
case "$RIC_RELEASE" in
  j) RIC_DEP_COMMIT="505e5efb5f40706adccdfdc7a5289456cd01fe8a" ;;   # j-release, "J release changes"
  i) RIC_DEP_COMMIT="0a6f18efda7b20b9d3d9d6bf80a9e0feedddd8e7" ;;   # i-release, "Updating release images for I release"
  *) echo "RIC_RELEASE inválido: $RIC_RELEASE (j|i)" >&2; exit 64 ;;
esac
RECIPE="$REPO_DIR/deploy/ric/recipe_ric_${RIC_RELEASE}_release_e2.yaml"
# Os charts do I e do J usam APIs removidas no Kubernetes 1.22 (RBAC e Ingress v1beta1):
# plugin pós-renderizador do Helm 4 em deploy/ric/helm-postrenderer.
POST_RENDERER_DIR="$REPO_DIR/deploy/ric/helm-postrenderer"
POST_RENDERER="ric-k8s122"
ORAN_DIR="${ORAN_DIR:-$HOME/oran}"
RIC_DEP="$ORAN_DIR/ric-dep"
CHART_REPO="$ORAN_DIR/chartrepo"
PORT=8879
NS=ricplt
COMPONENTS=(dbaas appmgr rtmgr e2mgr e2term submgr a1mediator)
export KUBECONFIG="${KUBECONFIG:-$(systemctl is-active --quiet k3s 2>/dev/null && echo /etc/rancher/k3s/k3s.yaml || echo "$HOME/.kube/config")}"   # cluster ativo: k3s ou k8s (scripts/cluster_mode.sh)
RTMGR_PATCHED="${RTMGR_PATCHED:-1}"
RTMGR_RDL_DIR="${RTMGR_RDL_DIR:-$ORAN_DIR/rtmgr-rdl}"
RIC_DBAAS_PERSIST="${RIC_DBAAS_PERSIST:-1}"
DBAAS_STS=statefulset-ricplt-dbaas-server

say() { echo "[$(date +%H:%M:%S)] $*"; }

status() {
  kubectl get pods -n "$NS" -o wide
  kubectl get svc -n "$NS"
  helm list -n "$NS"
}

if [ "${1:-}" = "--status" ]; then status; exit 0; fi

say "Cluster:"; kubectl get nodes

# 1. ric-dep no commit fixado
if [ ! -d "$RIC_DEP/.git" ]; then
  say "Clonando ric-dep..."
  mkdir -p "$ORAN_DIR"
  git clone -q https://gerrit.o-ran-sc.org/r/ric-plt/ric-dep "$RIC_DEP"
fi
if [ "$(git -C "$RIC_DEP" rev-parse HEAD)" != "$RIC_DEP_COMMIT" ]; then
  [ -z "$(git -C "$RIC_DEP" status --porcelain)" ] || { say "ERRO: ric-dep com alterações locais"; exit 1; }
  git -C "$RIC_DEP" cat-file -e "$RIC_DEP_COMMIT" 2>/dev/null || git -C "$RIC_DEP" fetch -q origin
  say "ric-dep: checkout de $RIC_DEP_COMMIT (Release ${RIC_RELEASE^^})"
  git -C "$RIC_DEP" -c advice.detachedHead=false checkout -q "$RIC_DEP_COMMIT"
fi
HEAD_COMMIT="$(git -C "$RIC_DEP" rev-parse HEAD)"
say "ric-dep em $HEAD_COMMIT (Release ${RIC_RELEASE^^}, receita $(basename "$RECIPE"))"

# 2. repositório Helm local com ric-common
mkdir -p "$CHART_REPO/charts"
helm package -d "$CHART_REPO/charts" "$RIC_DEP/ric-common/Common-Template/helm/ric-common" >/dev/null
helm repo index "$CHART_REPO/charts" --url "http://127.0.0.1:$PORT/charts"
if ! curl -fs "http://127.0.0.1:$PORT/charts/index.yaml" >/dev/null; then
  say "Servindo o repositório Helm local em 127.0.0.1:$PORT (log: $CHART_REPO/http.log)"
  nohup python3 -m http.server "$PORT" --bind 127.0.0.1 --directory "$CHART_REPO" >"$CHART_REPO/http.log" 2>&1 &
  for _ in $(seq 1 20); do curl -fs "http://127.0.0.1:$PORT/charts/index.yaml" >/dev/null && break; sleep 0.5; done
fi
helm repo add local "http://127.0.0.1:$PORT/charts" --force-update >/dev/null
helm repo update local >/dev/null
helm search repo local/ric-common

# 3. componentes
PLUGIN_INSTALADO="$(helm env HELM_PLUGINS)/$(basename "$POST_RENDERER_DIR")"
if helm plugin list | awk '{print $1}' | grep -qx "$POST_RENDERER" \
   && ! cmp -s "$PLUGIN_INSTALADO/ric_helm_post_renderer.py" "$POST_RENDERER_DIR/ric_helm_post_renderer.py"; then
  say "O plugin $POST_RENDERER instalado difere do repositório: reinstalando de $POST_RENDERER_DIR"
  helm plugin uninstall "$POST_RENDERER" >/dev/null
fi
if ! helm plugin list | awk '{print $1}' | grep -qx "$POST_RENDERER"; then
  say "Instalando o plugin pós-renderizador $POST_RENDERER"
  helm plugin install "$POST_RENDERER_DIR"
fi
kubectl get ns "$NS" >/dev/null 2>&1 || kubectl create ns "$NS"
kubectl get ns ricxapp >/dev/null 2>&1 || kubectl create ns ricxapp
kubectl create configmap -n "$NS" ricplt-recipe --from-file=recipe="$RECIPE" --dry-run=client -o yaml | kubectl apply -f - >/dev/null
if [ "$RTMGR_PATCHED" = 1 ]; then
  if [ ! -x "$RTMGR_RDL_DIR/rtmgr" ]; then
    say "ERRO: falta o RtMgr com patch em $RTMGR_RDL_DIR/rtmgr"
    say "      compile com: bash deploy/ric/rtmgr-rdl/build_rtmgr_rdl.sh tudo   (ou use RTMGR_PATCHED=0)"
    exit 1
  fi
  export RIC_RTMGR_BINARY="$RTMGR_RDL_DIR/rtmgr"
  say "RtMgr: binário com patch $(sha256sum "$RIC_RTMGR_BINARY" | cut -c1-12) (docs/01 §B.6.1)"
else
  unset RIC_RTMGR_BINARY
  say "RtMgr: binário da imagem oficial (RTMGR_PATCHED=0)"
fi
# E2Term: aceita mensagens E2 acima de 8192 bytes (KPM com muitos UEs); compila na hora se faltar
E2TERM_RDL_DIR="${E2TERM_RDL_DIR:-$ORAN_DIR/e2term-rdl}"; export E2TERM_RDL_DIR
bash "$(dirname "$POST_RENDERER_DIR")/e2term-rdl/compilar.sh"
export RIC_E2TERM_SCTP_LIB="$E2TERM_RDL_DIR/leitura_sctp.so"
if [ "$RIC_DBAAS_PERSIST" = 1 ]; then
  export RIC_DBAAS_PERSIST_SIZE="${RIC_DBAAS_PERSIST_SIZE:-1Gi}"
  export RIC_DBAAS_STORAGECLASS="${RIC_DBAAS_STORAGECLASS:-}"
  say "DBaaS persistente: PVC de $RIC_DBAAS_PERSIST_SIZE em /data (StorageClass ${RIC_DBAAS_STORAGECLASS:-padrão do cluster}), AOF ligado"
else
  unset RIC_DBAAS_PERSIST_SIZE RIC_DBAAS_STORAGECLASS
  say "DBaaS sem persistência (RIC_DBAAS_PERSIST=0): chart oficial, Redis sem disco"
fi
# O volumeClaimTemplates não muda por upgrade: recria o StatefulSet do DBaaS quando a persistência muda.
if kubectl get sts -n "$NS" "$DBAAS_STS" >/dev/null 2>&1; then
  tem_pvc="$(kubectl get sts -n "$NS" "$DBAAS_STS" -o jsonpath='{.spec.volumeClaimTemplates[*].metadata.name}')"
  quer_pvc=""; [ "$RIC_DBAAS_PERSIST" = 1 ] && quer_pvc=data
  if [ "$tem_pvc" != "$quer_pvc" ]; then
    say "AVISO: a persistência do DBaaS muda; o StatefulSet $DBAAS_STS será recriado (o DBaaS reinicia)."
    say "       Depois: bash scripts/bancada_ordem.sh reparar"
    kubectl delete sts -n "$NS" "$DBAAS_STS" --wait=true
  fi
fi
for c in "${COMPONENTS[@]}"; do
  say "== $c"
  helm dep up "$RIC_DEP/helm/$c" >/dev/null
  helm upgrade --install "r4-$c" "$RIC_DEP/helm/$c" -n "$NS" -f "$RECIPE" --post-renderer "$POST_RENDERER"
done

# 4. espera
say "Aguardando os pods de $NS ficarem prontos (até 15 min; a primeira vez baixa as imagens)..."
if ! kubectl wait --for=condition=Ready pod --all -n "$NS" --timeout=900s; then
  say "AVISO: nem todos os pods ficaram prontos; estado atual:"
fi
status
grep -E "MemTotal|MemAvailable" /proc/meminfo
