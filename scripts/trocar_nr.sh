#!/usr/bin/env bash
# Troca o módulo nr do NORI da imagem pelo corrigido (patch 0011), ou volta ao original, nas duas filas (pré-registro 34).
# Uso: bash scripts/trocar_nr.sh <corrigido|original> <pasta com libns3.48-nr.so, BUILD_INFO.json e o patch>
# O módulo entra como arquivo montado sobre o da imagem; a imagem não muda. O manifesto de cada execução grava o patch.
set -euo pipefail
MODO="$1"; A="$2"; export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/config}"
LIB=/workspace/ns-3-dev/build/lib/libns3.48-nr.so; INFO=/workspace/BUILD_INFO.json; P=0011-nr-preambulo-fora-da-reserva.patch
[[ "$MODO" =~ ^(corrigido|original)$ ]] || exit 64
no() { kubectl -n "$1" exec -i deploy/nori3 -- "${@:2}"; }
for ns in ricsim ricsim2; do
  if no "$ns" pgrep -f '[n]ori-nli' > /dev/null < /dev/null; then echo "$ns: há simulação rodando" >&2; exit 8; fi
  if [ "$MODO" = corrigido ]; then
    no "$ns" mkdir -p /workspace/logs/pr34 < /dev/null
    for f in libns3.48-nr.so BUILD_INFO.json; do
      no "$ns" sh -c "cat > /workspace/logs/pr34/$f" < "$A/$f"
      [ "$(no "$ns" sha256sum "/workspace/logs/pr34/$f" < /dev/null | cut -c1-64)" = "$(sha256sum "$A/$f" | cut -c1-64)" ] || { echo "$ns: cópia de $f com erro" >&2; exit 1; }
    done
    kubectl -n "$ns" patch configmap nori3-scripts --type merge -p "$(python3 -c 'import json,sys; print(json.dumps({"data": {sys.argv[2]: open(sys.argv[1]).read()}}))' "$A/$P" "$P")"
    M="[{\"name\":\"workspace\",\"mountPath\":\"$LIB\",\"subPath\":\"logs/pr34/libns3.48-nr.so\",\"readOnly\":true},{\"name\":\"workspace\",\"mountPath\":\"$INFO\",\"subPath\":\"logs/pr34/BUILD_INFO.json\",\"readOnly\":true}]"
  else
    kubectl -n "$ns" patch configmap nori3-scripts --type merge -p "{\"data\":{\"$P\":null}}"
    M="[{\"mountPath\":\"$LIB\",\"\$patch\":\"delete\"},{\"mountPath\":\"$INFO\",\"\$patch\":\"delete\"}]"
  fi
  kubectl -n "$ns" patch deploy nori3 -p "{\"spec\":{\"template\":{\"metadata\":{\"annotations\":{\"rdl/nr\":\"$MODO\"}},\"spec\":{\"containers\":[{\"name\":\"workbench\",\"volumeMounts\":$M}]}}}}"
done
for ns in ricsim ricsim2; do
  kubectl -n "$ns" rollout status deploy/nori3 --timeout=300s
  quer="$(cut -d' ' -f1 "$A/$MODO.sha256")"; tem="$(no "$ns" sha256sum "$LIB" < /dev/null | cut -c1-64)"
  [ "$quer" = "$tem" ] || { echo "$ns: módulo nr $tem, esperado $quer" >&2; exit 1; }
  n="$(no "$ns" grep -c 0011-nr "$INFO" < /dev/null || true)"
  [ "$n" = "$([ "$MODO" = corrigido ] && echo 1 || echo 0)" ] || { echo "$ns: BUILD_INFO errado" >&2; exit 1; }
  echo "$ns: módulo nr $MODO, $tem"
done
