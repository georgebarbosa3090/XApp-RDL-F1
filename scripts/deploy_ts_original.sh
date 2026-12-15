#!/usr/bin/env bash
# Implanta o Traffic Steering original (ric-app-ts beb44e0) como pod no RIC J, com o pod AD/QP (chart
# xapp-ts-original, docs/01 §B.5), e publica a política A1 20008 (limiar) pelo A1-PMS. Caminho da política:
# A1-PMS -> A1 Mediator -> RMR 20010 -> TS.
# Pré-requisitos: kpm-probe implantada (volume com venv e RMR) e o pacote do TS (scripts/build_ts_pod_bundle.sh).
# Uso (Ubuntu do WSL): bash scripts/deploy_ts_original.sh [args extras do helm]
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
export KUBECONFIG="${KUBECONFIG:-$(systemctl is-active --quiet k3s 2>/dev/null && echo /etc/rancher/k3s/k3s.yaml || echo "$HOME/.kube/config")}"   # cluster ativo: k3s ou k8s (scripts/cluster_mode.sh)
cd "$REPO"
NS=ricxapp
A1PMS="${A1PMS_URL:-http://a1pms.nonrtric:8081}"
THRESHOLD="${TS_THRESHOLD_PCT:-5}"
BUNDLE_DIR="${TS_BUNDLE_DIR:-$HOME/xapps-originais/ts-pod-bundle}"
[ -f "$BUNDLE_DIR/MANIFEST.sha256" ] || { echo "pacote do TS ausente em $BUNDLE_DIR (scripts/build_ts_pod_bundle.sh)" >&2; exit 3; }
( cd "$BUNDLE_DIR" && sha256sum --quiet -c MANIFEST.sha256 )
# O pacote sai sempre do commit HEAD; HEAD_ONLY=1 aceita alterações não commitadas no checkout (não entram no pod)
if [ -n "$(git -c core.autocrlf=true status --porcelain -- src third_party/xapps/ric-app-ts)" ]; then
  git -c core.autocrlf=true status --short -- src third_party/xapps/ric-app-ts >&2
  if [ "${HEAD_ONLY:-0}" != 1 ]; then
    echo "src/ ou third_party/xapps/ric-app-ts têm alterações não commitadas; faça o commit antes (ou HEAD_ONLY=1)" >&2
    exit 3
  fi
  echo "HEAD_ONLY=1: as alterações acima não entram no pod" >&2
fi
COMMIT="$(git rev-parse HEAD)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
git archive "$COMMIT" src | gzip -9 -n | base64 -w0 > "$TMP/src.b64"
# descritor original do commit, só com o destino do controle REST trocado para o pod AD/QP
git show "$COMMIT:third_party/xapps/ric-app-ts/xapp-descriptor/config-file.json" | python3 -c "
import json, sys
d = json.load(sys.stdin)
d['controls'] = {'ts_control_api': 'rest', 'ts_control_ep': 'http://service-$NS-xapp-ts-adqp-http.$NS:5000/handoff'}
print(json.dumps(d, indent=2))" > "$TMP/config-file.json"
echo "[$(date +%H:%M:%S)] TS original (pacote $(grep '^ts_xapp' "$BUNDLE_DIR/ORIGEM.txt")) e AD/QP com src/ de ${COMMIT}"
# o pacote do src/ fica num ConfigMap fora da release do Helm (docs/04 §7.4); o descritor do TS é pequeno e fica nos valores
SRC_SHA="$(sha256sum "$TMP/src.b64" | cut -d' ' -f1)"
source "$REPO/scripts/lib_pacote.sh"
aplica_pacote "$NS" xapp-ts-adqp-bundle-src src.tar.gz.b64 "$TMP/src.b64" "$COMMIT" "$SRC_SHA" xapp-ts-original
helm upgrade --install xapp-ts-original deploy/helm/xapp-ts-original -n "$NS" \
  --set tsBundleHostPath="$BUNDLE_DIR" --set-file tsDescriptor="$TMP/config-file.json" \
  --set srcCommit="$COMMIT" --set srcSha256="$SRC_SHA" --set thresholdPct="$THRESHOLD" "$@"
tamanho_release "$NS" xapp-ts-original
kubectl -n "$NS" rollout status deploy/xapp-ts-original --timeout=300s
kubectl -n "$NS" rollout status deploy/xapp-ts-adqp --timeout=600s

# Instância 20008 pelo A1-PMS (o pod AD/QP registra o tipo no A1 Mediator; o A1-PMS o vê na sincronização seguinte)
kubectl -n "$NS" exec -i deploy/xapp-ts-adqp -- /data/venv/bin/python - "$A1PMS" "$THRESHOLD" <<'PY'
import json, sys, time
import requests
pms, threshold = sys.argv[1].rstrip("/"), int(sys.argv[2])
deadline = time.time() + 900
while True:
    r = requests.get(f"{pms}/a1-policy/v2/policy-types", params={"ric_id": "ric1"}, timeout=10)
    types = r.json().get("policytype_ids", []) if r.ok else []
    if "20008" in types:
        break
    if time.time() > deadline:
        sys.exit(f"A1-PMS não viu o tipo 20008 em 15 min (tipos: {types})")
    print(f"aguardando o A1-PMS sincronizar o tipo 20008 (tipos: {types})", flush=True)
    time.sleep(20)
requests.put(f"{pms}/a1-policy/v2/services",
             json={"service_id": "ts-operador", "keep_alive_interval_seconds": 0, "callback_url": ""}, timeout=10)
body = {"ric_id": "ric1", "policy_id": "ts-limiar", "service_id": "ts-operador", "policytype_id": "20008",
        "policy_data": {"threshold": threshold}}
# apaga e recria: um PUT com o mesmo conteúdo não gera novo 20010, e o TS (reiniciado) não pede as instâncias (20012)
requests.delete(f"{pms}/a1-policy/v2/policies/ts-limiar", timeout=10)
time.sleep(3)
r = requests.put(f"{pms}/a1-policy/v2/policies", json=body, timeout=10)
print(f"A1-PMS 20008/ts-limiar threshold={threshold}: HTTP {r.status_code} {r.text[:200]}")
sys.exit(0 if r.status_code in (200, 201) else 1)
PY
