#!/usr/bin/env bash
# Compila a leitura SCTP do E2Term para $E2TERM_RDL_DIR (padrão ~/oran/e2term-rdl), de onde o pod a monta (hostPath).
# Só usa funções antigas da glibc: serve para a imagem oficial (glibc 2.31). Precisa de gcc.
# Uso (Ubuntu do WSL): bash deploy/ric/e2term-rdl/compilar.sh
set -euo pipefail
AQUI="$(cd "$(dirname "$0")" && pwd)"; D="${E2TERM_RDL_DIR:-${ORAN_DIR:-$HOME/oran}/e2term-rdl}"
mkdir -p "$D"
gcc -O2 -Wall -Wextra -Werror -fPIC -shared -fno-stack-protector -o "$D/leitura_sctp.so.novo" "$AQUI/leitura_sctp.c"
max="$(objdump -T "$D/leitura_sctp.so.novo" | grep -oE 'GLIBC_[0-9.]+' | sort -Vu | tail -1)"
[ "$(printf '%s\nGLIBC_2.31\n' "$max" | sort -V | tail -1)" = GLIBC_2.31 ] || { echo "exige $max; a imagem tem 2.31" >&2; exit 3; }
mv "$D/leitura_sctp.so.novo" "$D/leitura_sctp.so"
sha256sum "$D/leitura_sctp.so"
