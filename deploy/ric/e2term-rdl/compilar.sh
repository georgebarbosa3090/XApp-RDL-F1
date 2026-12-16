#!/usr/bin/env bash
# Compila a leitura SCTP do E2Term para $E2TERM_RDL_DIR (padrão ~/oran/e2term-rdl), de onde o pod a monta (hostPath).
# Sem ligar à glibc desta máquina (-nostdlib): os símbolos ficam sem versão e servem para a da imagem (2.31).
# Precisa de gcc. Uso (Ubuntu do WSL): bash deploy/ric/e2term-rdl/compilar.sh
set -euo pipefail
AQUI="$(cd "$(dirname "$0")" && pwd)"; D="${E2TERM_RDL_DIR:-${ORAN_DIR:-$HOME/oran}/e2term-rdl}"
mkdir -p "$D"
gcc -O2 -Wall -Wextra -Werror -fPIC -shared -nostdlib -fno-stack-protector -U_FORTIFY_SOURCE \
  -o "$D/leitura_sctp.so.novo" "$AQUI/leitura_sctp.c"
if objdump -T "$D/leitura_sctp.so.novo" | grep -q 'GLIBC_'; then echo "a biblioteca ficou presa à glibc desta máquina" >&2; exit 3; fi
if cmp -s "$D/leitura_sctp.so.novo" "$D/leitura_sctp.so"; then rm "$D/leitura_sctp.so.novo"; else mv "$D/leitura_sctp.so.novo" "$D/leitura_sctp.so"; fi
sha256sum "$D/leitura_sctp.so"
