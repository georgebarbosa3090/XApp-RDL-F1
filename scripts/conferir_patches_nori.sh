#!/usr/bin/env bash
# Confere, só lendo, que a árvore contrib/nori compilada no volume do pod nori-ns3 é exatamente o NORI
# fixado mais os patches do chart, na ordem do nome, e que os patches são os do versions.lock (sha256).
# Uso (no host do cluster, na raiz do repositório): bash scripts/conferir_patches_nori.sh
# Saída 0: idêntica; 1: diferente ou sha256 fora do lock; 2: volume ou fontes ausentes.
set -euo pipefail
cd "$(dirname "$0")/.."
NS="${NORI_NAMESPACE:-ricsim}"
PATCHES_DIR="$PWD/deploy/helm/nori-ns3/files/patches"
NORI_COMMIT="$(awk '/^  nori:/{n=1} n && /commit:/{print $2; exit}' deploy/helm/nori-ns3/values.yaml)"
[ -n "$NORI_COMMIT" ] || { echo "noriCommit não encontrado em deploy/helm/nori-ns3/values.yaml"; exit 2; }

pv="$(kubectl -n "$NS" get pvc nori-ns3-workspace -o jsonpath='{.spec.volumeName}')"
V="$(kubectl get pv "$pv" -o jsonpath='{.spec.local.path}{.spec.hostPath.path}')"
[ -d "$V/ns-3-dev/contrib/nori" ] && [ -d "$V/src/nori" ] || { echo "volume sem contrib/nori ou src/nori: $V"; exit 2; }
echo "volume: $V"
echo "NORI:   $NORI_COMMIT"

rc=0
lock="$(sed -n 's/^nori_patches = "\(.*\)"/\1/p' reproducibility/versions.lock | tr -d '\r' | tr ',' '\n')"
for pf in $(ls "$PATCHES_DIR"/*.patch | sort); do
  s="$(sha256sum "$pf" | cut -d' ' -f1)"
  if grep -qx "$(basename "$pf"):$s" <<<"$lock"; then echo "lock ok  $(basename "$pf") ${s:0:16}"
  else echo "FORA DO LOCK  $(basename "$pf") $s"; rc=1; fi
done

t="$(mktemp -d)"; trap 'rm -rf "$t"' EXIT
git -c safe.directory='*' -C "$V/src/nori" archive "$NORI_COMMIT" | tar -x -C "$t"
for pf in $(ls "$PATCHES_DIR"/*.patch | sort); do
  ( cd "$t" && patch -p1 -s -f --no-backup-if-mismatch < "$pf" ) || { echo "patch $(basename "$pf") não se aplica ao NORI limpo"; exit 1; }
done
if diff -rq "$t" "$V/ns-3-dev/contrib/nori"; then
  echo "IDÊNTICA: contrib/nori = NORI ${NORI_COMMIT:0:7} + $(ls "$PATCHES_DIR"/*.patch | wc -l) patches, na ordem"
else
  echo "DIFERENTE: a árvore do volume não é o NORI limpo mais os patches do chart"; rc=1
fi
exit "$rc"
