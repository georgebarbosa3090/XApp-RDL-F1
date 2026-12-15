#!/usr/bin/env bash
# Pacote do Traffic Steering original (o-ran-sc/ric-app-ts, commit beb44e0) para rodar como pod no RIC sem Docker
# (docs/01 §B.5): o binário ts_xapp já compilado no WSL (xapps-originais/ts/build.sh, docs/08 §4.3), todas as
# bibliotecas compartilhadas que ele carrega (ldd) e o carregador dinâmico do Ubuntu, num diretório que o pod monta
# por hostPath. O pod executa o binário pelo carregador do pacote, com --library-path: não depende das bibliotecas
# da imagem (só do kernel). Nada é baixado.
# Uso (Ubuntu do WSL): bash scripts/build_ts_pod_bundle.sh [destino, padrão ~/xapps-originais/ts-pod-bundle]
set -euo pipefail
BASE="${XAPPS_ORIGINAIS:-$HOME/xapps-originais}"
BIN="$BASE/build-ts/src/ts_xapp/ts_xapp"
PREFIX="$BASE/install"
OUT="${1:-$BASE/ts-pod-bundle}"
[ -x "$BIN" ] || { echo "ts_xapp não encontrado em $BIN (rode xapps-originais/ts/build.sh)" >&2; exit 3; }
rm -rf "$OUT" && mkdir -p "$OUT/lib"
cp "$BIN" "$OUT/ts_xapp"
# bibliotecas resolvidas como o driver da malha fechada as resolve (RMR e xapp-frame-cpp do prefixo de instalação)
LD_LIBRARY_PATH="$PREFIX/lib:${LD_LIBRARY_PATH:-}" ldd "$BIN" | awk '/=> \// {print $3} /^\s*\/lib/ {print $1}' | sort -u |
  while read -r lib; do cp -L "$lib" "$OUT/lib/"; done
# librmr_si é carregada pelo RMR do TS; o carregador dinâmico precisa ter o nome que o pod chama
LOADER="$(ldd "$BIN" | awk '/ld-linux/ {print $1}')"
cp -L "$LOADER" "$OUT/lib/ld-linux-x86-64.so.2"
( cd "$OUT" && find . -type f ! -name MANIFEST.sha256 -print0 | sort -z | xargs -0 sha256sum > MANIFEST.sha256 )
{
  echo "ts_xapp sha256 $(sha256sum "$OUT/ts_xapp" | cut -d' ' -f1)"
  echo "origem: $BIN"
  echo "ric-app-ts: $(git -C "$BASE/ric-app-ts" rev-parse HEAD 2>/dev/null || echo desconhecido)"
  echo "sistema: $(. /etc/os-release && echo "$PRETTY_NAME"), glibc $(ldd --version | head -1 | awk '{print $NF}')"
  echo "bibliotecas: $(ls "$OUT/lib" | wc -l), $(du -sh "$OUT" | cut -f1)"
} | tee "$OUT/ORIGEM.txt"
