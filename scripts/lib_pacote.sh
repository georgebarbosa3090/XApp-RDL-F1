#!/usr/bin/env bash
# Funções comuns dos scripts de implantação das xApps (deploy_kpm_probe.sh, deploy_xapps.sh, deploy_ts_original.sh).
#
# Os pacotes do código (git archive de um commit, tar.gz em base64) ficam em ConfigMaps fora da release do Helm
# (docs/04 §7.4): nos valores e no manifesto, eles faziam o segredo da release passar do limite de 1 MiB. A release
# leva só o commit e o sha256 do pacote, e o pod confere o sha256 ao subir.

# aplica_pacote <namespace> <nome do ConfigMap> <chave> <arquivo> <commit> <sha256> <part-of>
# Server-side apply: o apply comum copiaria o conteúdo para a anotação last-applied-configuration, limitada a 256 KiB.
aplica_pacote() {
  kubectl -n "$1" create configmap "$2" --from-file="$3=$4" --dry-run=client -o json | python3 -c '
import json, sys
cm = json.load(sys.stdin)
cm["metadata"]["labels"] = {"app.kubernetes.io/part-of": sys.argv[3], "app.kubernetes.io/component": "bundle"}
cm["metadata"]["annotations"] = {"rdl.oran/commit": sys.argv[1], "rdl.oran/sha256": sys.argv[2]}
json.dump(cm, sys.stdout)' "$5" "$6" "$7" | kubectl apply --server-side --force-conflicts --field-manager=rdl-deploy -f - >/dev/null
  echo "[$(date +%H:%M:%S)] ConfigMap $2 aplicado (commit ${5:0:12}, sha256 ${6:0:12})"
}

# tamanho_release <namespace> <release>: tamanho do segredo da revisão em vigor (limite 1048576)
tamanho_release() {
  echo "[$(date +%H:%M:%S)] segredo da release $2: $(kubectl -n "$1" get secret -l owner=helm,name="$2",status=deployed \
    -o jsonpath='{.items[0].data.release}' | wc -c) B (limite 1048576)"
}
