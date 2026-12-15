#!/usr/bin/env bash
# =============================================================================
# Compila o RtMgr 0.9.6 do O-RAN SC com o patch 0001-rotas-ack-so-para-quem-declara.patch (docs/01 §B.6.1).
# Roda no terminal do WSL/Ubuntu, sem sudo e sem Docker. Duas fases:
#
#   bash deploy/ric/rtmgr-rdl/build_rtmgr_rdl.sh fontes    # Go, go-swagger, fontes fixadas e patch (no WSL)
#   bash deploy/ric/rtmgr-rdl/build_rtmgr_rdl.sh compilar  # compila num pod com a imagem oficial 0.9.6
#   bash deploy/ric/rtmgr-rdl/build_rtmgr_rdl.sh tudo      # as duas
#
# Por que num pod: a imagem oficial é Ubuntu 20.04 (glibc 2.31). Um binário com cgo (a RMR é C) compilado
# num glibc mais novo não carrega nela. O pod usa a própria imagem ric-plt-rtmgr:0.9.6, que já traz os
# cabeçalhos e a biblioteca da RMR 4.9.4 em /usr/local; só o gcc é instalado nele pelo apt.
# O resultado é $RTMGR_RDL_DIR/rtmgr, que o pós-renderizador monta sobre /rtmgr no pod oficial
# (RIC_RTMGR_BINARY, ver scripts/deploy_ric.sh).
#
# Fontes fixadas:
#   ric-plt-rtmgr  j-release 114546b51b21ea1c8ba4c8c6f5302499812addb4 (container-tag 0.9.6)
#   ric-plt-appmgr j-release 4c05932dce72e98db23eaff2b72b58816e1f2d55 (api/appmgr_rest_api.yaml)
#   Go 1.18.10 (go.mod do RtMgr pede 1.18; sha256 conferido com go.dev/dl)
#   go-swagger v0.19.0 (a mesma do Dockerfile oficial)
#
# Variáveis: RTMGR_RDL_DIR (padrão ~/oran/rtmgr-rdl), KUBECONFIG (padrão /etc/rancher/k3s/k3s.yaml)
# =============================================================================
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PATCH="$HERE/0001-rotas-ack-so-para-quem-declara.patch"
W="${RTMGR_RDL_DIR:-$HOME/oran/rtmgr-rdl}"
export KUBECONFIG="${KUBECONFIG:-/etc/rancher/k3s/k3s.yaml}"
RTMGR_GIT=https://gerrit.o-ran-sc.org/r/ric-plt/rtmgr
RTMGR_COMMIT=114546b51b21ea1c8ba4c8c6f5302499812addb4
APPMGR_COMMIT=4c05932dce72e98db23eaff2b72b58816e1f2d55
APPMGR_API_URL="https://raw.githubusercontent.com/o-ran-sc/ric-plt-appmgr/$APPMGR_COMMIT/api/appmgr_rest_api.yaml"
GO_VER=1.18.10
GO_TGZ="go$GO_VER.linux-amd64.tar.gz"
SWAGGER_URL=https://github.com/go-swagger/go-swagger/releases/download/v0.19.0/swagger_linux_amd64
IMAGE=nexus3.o-ran-sc.org:10002/o-ran-sc/ric-plt-rtmgr:0.9.6
NS=rtmgr-build
POD=rtmgr-build

say() { echo "[$(date +%H:%M:%S)] $*"; }

fontes() {
  mkdir -p "$W/dl"
  # Go, com o sha256 publicado em go.dev/dl
  if [ ! -x "$W/go/bin/go" ]; then
    say "Go $GO_VER"
    want=$(curl -fsSL 'https://go.dev/dl/?mode=json&include=all' | python3 -c '
import json, sys
for r in json.load(sys.stdin):
    for f in r["files"]:
        if f["filename"] == sys.argv[1]:
            print(f["sha256"]); sys.exit()
' "$GO_TGZ")
    [ -n "$want" ] || { say "ERRO: sha256 de $GO_TGZ não encontrado em go.dev/dl"; exit 1; }
    curl -fL --progress-bar -o "$W/dl/$GO_TGZ" "https://go.dev/dl/$GO_TGZ"
    echo "$want  $W/dl/$GO_TGZ" | sha256sum -c -
    tar -C "$W" -xzf "$W/dl/$GO_TGZ"
    rm -f "$W/dl/$GO_TGZ"
  fi
  # go-swagger
  if [ ! -x "$W/bin/swagger" ]; then
    say "go-swagger v0.19.0"
    mkdir -p "$W/bin"
    curl -fL --progress-bar -o "$W/bin/swagger" "$SWAGGER_URL"
    chmod +x "$W/bin/swagger"
  fi
  # fontes do RtMgr no commit fixado, no layout GOPATH do Dockerfile (/go/src/routing-manager)
  say "RtMgr $RTMGR_COMMIT + patch"
  if [ ! -d "$W/git/rtmgr/.git" ]; then git clone -q "$RTMGR_GIT" "$W/git/rtmgr"; fi
  git -C "$W/git/rtmgr" cat-file -e "$RTMGR_COMMIT" 2>/dev/null || git -C "$W/git/rtmgr" fetch -q origin
  SRC="$W/gopath/src/routing-manager"
  rm -rf "$SRC"; mkdir -p "$SRC"
  git -C "$W/git/rtmgr" archive "$RTMGR_COMMIT" | tar -x -C "$SRC"
  (cd "$SRC" && patch -p1 --forward < "$PATCH")
  curl -fsSL -o "$SRC/api/appmgr_rest_api.yaml" "$APPMGR_API_URL"
  sha256sum "$W/bin/swagger" "$SRC/api/appmgr_rest_api.yaml" "$PATCH" > "$W/fontes.sha256"
  echo "rtmgr $RTMGR_COMMIT; appmgr $APPMGR_COMMIT; go $GO_VER" >> "$W/fontes.sha256"
  say "Fontes prontas em $SRC"
}

compilar() {
  [ -d "$W/gopath/src/routing-manager" ] || { say "ERRO: rode a fase fontes antes"; exit 1; }
  kubectl get ns "$NS" >/dev/null 2>&1 || kubectl create ns "$NS"
  # reaproveita o pod de uma tentativa anterior (com o gcc já instalado) se ele ainda estiver rodando
  if [ "$(kubectl -n "$NS" get pod "$POD" -o jsonpath='{.status.phase}' 2>/dev/null)" != Running ]; then
    kubectl -n "$NS" delete pod "$POD" --ignore-not-found --wait=true >/dev/null
  # O pod usa a imagem já baixada pelo deploy do RIC (pullPolicy IfNotPresent), com o segredo do nexus
  # do ricplt copiado, se existir. Roda como root dentro do contêiner, que é descartado ao fim.
  if kubectl -n ricplt get secret secret-nexus3-o-ran-sc-org-10002-o-ran-sc >/dev/null 2>&1 \
     && ! kubectl -n "$NS" get secret secret-nexus3-o-ran-sc-org-10002-o-ran-sc >/dev/null 2>&1; then
    kubectl -n ricplt get secret secret-nexus3-o-ran-sc-org-10002-o-ran-sc -o json \
      | python3 -c 'import json,sys;d=json.load(sys.stdin);m=d["metadata"];d["metadata"]={"name":m["name"],"namespace":sys.argv[1]};print(json.dumps(d))' "$NS" \
      | kubectl apply -f - >/dev/null
  fi
  cat <<EOF | kubectl apply -f - >/dev/null
apiVersion: v1
kind: Pod
metadata: {name: $POD, namespace: $NS}
spec:
  restartPolicy: Never
  imagePullSecrets: [{name: secret-nexus3-o-ran-sc-org-10002-o-ran-sc}]
  containers:
    - name: build
      image: $IMAGE
      imagePullPolicy: IfNotPresent
      command: ["/bin/bash", "-c", "sleep 7200"]
      resources: {limits: {memory: 1536Mi}}
      volumeMounts: [{name: w, mountPath: /w}]
  volumes:
    - name: w
      hostPath: {path: $W, type: Directory}
EOF
  fi
  kubectl -n "$NS" wait --for=condition=Ready "pod/$POD" --timeout=300s
  say "Compilando no pod (Ubuntu 20.04, RMR 4.9.4 da imagem oficial)"
  kubectl -n "$NS" exec "$POD" -- bash -euo pipefail -c '
    export DEBIAN_FRONTEND=noninteractive
    command -v gcc >/dev/null || { apt-get update -qq && apt-get install -y -qq --no-install-recommends gcc libc6-dev >/dev/null; }
    gcc --version | sed -n 1p; ldd --version | sed -n 1p
    export PATH=/w/go/bin:/w/bin:$PATH GOPATH=/w/gopath GOMODCACHE=/w/gomod GOCACHE=/w/gocache GOFLAGS=-modcacherw CGO_ENABLED=1
    cd /w/gopath/src/routing-manager
    rm -rf pkg/models pkg/restapi pkg/appmgr_model pkg/appmgr_client
    GO111MODULE=off swagger generate server -f api/routing_manager.yaml -t pkg/ --exclude-main -r LICENSE >/dev/null
    GO111MODULE=off swagger generate client -f api/appmgr_rest_api.yaml -t pkg/ -m appmgr_model -c appmgr_client -r LICENSE >/dev/null
    export GO111MODULE=on
    go mod download
    go build -o /w/rtmgr ./cmd/rtmgr.go
    go vet ./pkg/rpe
    ldd /w/rtmgr | grep -E "rmr|libc"
    sha256sum /w/rtmgr | tee /w/rtmgr.sha256
  '
  kubectl -n "$NS" delete pod "$POD" --wait=false >/dev/null
  say "Binário: $W/rtmgr ($(cut -c1-12 "$W/rtmgr.sha256"))"
}

case "${1:-}" in
  fontes) fontes ;;
  compilar) compilar ;;
  tudo) fontes; compilar ;;
  *) sed -n 2,22p "$0"; exit 64 ;;
esac
