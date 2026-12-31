#!/usr/bin/env bash
# Autor: George Barbosa
# Baixa dados brutos do ramo `dados-brutos` do repositório original para experiments/, só o que for pedido.
# Uso: bash scripts/baixar_dados_brutos.sh --testes                               (o que os testes leem)
#      bash scripts/baixar_dados_brutos.sh 'experiments/runs/n1sbrc_S7_*_seed18301' ['outro caminho ou padrão' ...]
set -euo pipefail
REPO_DADOS="${REPO_DADOS:-https://github.com/georgebarbosa3090/XApp-RDL-F1.git}"
RAMO_DADOS="${RAMO_DADOS:-dados-brutos}"
raiz="$(cd "$(dirname "$0")/.." && pwd)"
[ $# -gt 0 ] || { sed -n '3,5p' "$0"; exit 2; }
if [ "$1" = --testes ]; then
  mapfile -t itens < <(tr -d '\r' < "$raiz/tests/dados_brutos.txt" | grep -vE '^[[:space:]]*(#|$)')
else
  itens=("$@")
fi
for x in "${itens[@]}"; do case "$x" in experiments/*) ;; *) echo "fora de experiments/: $x" >&2; exit 2 ;; esac; done

tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
git clone -q --depth 1 --filter=blob:none --no-checkout --branch "$RAMO_DADOS" "$REPO_DADOS" "$tmp/d"
printf '/%s\n' "${itens[@]}" | git -C "$tmp/d" sparse-checkout set --no-cone --stdin
git -C "$tmp/d" checkout -q

falta=0
for x in "${itens[@]}"; do
  compgen -G "$tmp/d/$x" > /dev/null || { echo "não existe no ramo $RAMO_DADOS: $x" >&2; falta=1; }
done
while IFS= read -r h; do
  (cd "$(dirname "$h")" && sha256sum -c --quiet hashes.sha256) || { echo "hash não confere: ${h#"$tmp/d/"}" >&2; falta=1; }
done < <(find "$tmp/d/experiments" -mindepth 3 -maxdepth 3 -name hashes.sha256)
[ "$falta" = 0 ] || exit 1
mkdir -p "$raiz/experiments"
cp -R "$tmp/d/experiments/." "$raiz/experiments/"
echo "baixado do ramo $RAMO_DADOS: ${#itens[@]} item(ns), $(du -sh "$tmp/d/experiments" | cut -f1), hashes conferidos"
