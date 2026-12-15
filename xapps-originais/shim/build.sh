#!/usr/bin/env bash
# Autor: George Barbosa
# Compila o libe42_shim e as xApps originais ligadas a ele (docs/08, E2; docs/01 §B.5), depois de conferir que as
# fontes das xApps são as do SOURCE.md (sha256). Uso (Ubuntu do WSL):
#   bash xapps-originais/shim/build.sh                       # backend ns-3 (padrão), executáveis *_rdl
#   SHIM_BACKEND=osc bash xapps-originais/shim/build.sh      # backend OSC, executáveis *_osc
# O backend OSC precisa do FlexRIC configurado com KPM v3.00 (FLEXRIC_BUILD, padrão build-kpmv3; ver
# osc/README.md) e do RMR (RMR_PREFIX, padrão ~/xapps-originais/install).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
SRCS="${XAPPS_ORIGINAIS:-$HOME/xapps-originais}"
BACKEND="${SHIM_BACKEND:-ns3}"
check() {  # arquivo sha256
  local got; got=$(sha256sum "$1" | cut -d' ' -f1)
  [ "$got" = "$2" ] || { echo "sha256 diverge: $1" >&2; exit 65; }
}
sha_of() {  # SOURCE.md caminho
  grep -F "\`$2\`" "$1" | grep -oE '[0-9a-f]{64}' | head -1
}
check "$SRCS/xslice-oran/examples/xApp/c/ctrl/xapp_xslice.c" \
      "$(sha_of "$REPO/third_party/xapps/xslice-oran/SOURCE.md" examples/xApp/c/ctrl/xapp_xslice.c)"
check "$SRCS/flexric-orange/examples/xApp/c/orange/xapp_es_with_cell_util.c" \
      "$(sha_of "$REPO/third_party/xapps/flexric-orange-es/SOURCE.md" examples/xApp/c/orange/xapp_es_with_cell_util.c)"
echo "fontes originais conferidas (sha256 do SOURCE.md)"
EXTRA=()
if [ "$BACKEND" = osc ]; then
  BUILD="${SHIM_BUILD:-$HOME/xapps-originais/shim-build-osc}"
  EXTRA=(-DSHIM_BACKEND=osc -DRMR_PREFIX="${RMR_PREFIX:-$SRCS/install}")
  [ -n "${FLEXRIC_BUILD:-}" ] && EXTRA+=(-DFLEXRIC_BUILD="$FLEXRIC_BUILD")
else
  BUILD="${SHIM_BUILD:-$HOME/xapps-originais/shim-build}"
fi
cmake -S "$HERE" -B "$BUILD" -DCMAKE_BUILD_TYPE=Release "${EXTRA[@]}" > "$BUILD.cmake.log" 2>&1 || { tail -30 "$BUILD.cmake.log"; exit 1; }
nice -n 10 cmake --build "$BUILD" -j2 2>&1 | grep -E "error|Error|undefined reference|Built target" | head -60
ls -la "$BUILD"/libe42_shim.so "$BUILD"/xapp_* 2>/dev/null
