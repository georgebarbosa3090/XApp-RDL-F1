#!/usr/bin/env bash
# Preparo da xApp kpm-probe sem Docker: RMR (.deb fixado por sha256), venv com ricxappframe
# e asn1tools no volume persistente e o ASN.1 E2SM do NORI no commit fixado (sha256 conferido).
set -euo pipefail
D=/data
mkdir -p "$D/cache" "$D/asn" "$D/logs"
log() { echo "[$(date -u +%H:%M:%S)] $*"; }

fetch() {  # fetch <url> <destino> <sha256>
  python3 - "$1" "$2" "$3" <<'PY'
import hashlib, sys, urllib.request
url, dest, expected = sys.argv[1:4]
data = urllib.request.urlopen(url, timeout=60).read()
got = hashlib.sha256(data).hexdigest()
if got != expected:
    sys.exit(f"sha256 divergente para {url}: {got} != {expected}")
open(dest, "wb").write(data)
PY
}

DEB="$D/cache/rmr_${RMR_VERSION}_amd64.deb"
if [ ! -f "$DEB" ] || [ "$(sha256sum "$DEB" | cut -d' ' -f1)" != "$RMR_SHA256" ]; then
  log "RMR ${RMR_VERSION}: download"
  fetch "$RMR_URL" "$DEB" "$RMR_SHA256"
fi
dpkg --install "$DEB" >/dev/null && ldconfig
log "RMR ${RMR_VERSION} instalado (sha256 ${RMR_SHA256})"

# Um venv por versão do Python da imagem: o da 3.10 (kpm-probe com a RDL-N1 e as xApps proponentes, que o usam
# pelo mesmo volume) fica em venv/; outra versão (3.12 da RDL com N1 e N2, por causa do PyTorch) em venv-py<ver>/.
PYVER="$(python3 -c 'import sys; print(f"{sys.version_info[0]}{sys.version_info[1]}")')"
if [ "$PYVER" = "310" ]; then VENV="$D/venv"; SUFFIX=""; else VENV="$D/venv-py${PYVER}"; SUFFIX="-py${PYVER}"; fi
# Com RDL_LEVEL=N12 o venv também leva o PyTorch CPU e as dependências dele (PIP_TORCH, PIP_TORCH_DEPS)
TORCH_SPEC=""
if [ "${RDL_LEVEL:-N1}" = "N12" ]; then TORCH_SPEC="${PIP_TORCH:?RDL_LEVEL=N12 exige PIP_TORCH} ${PIP_TORCH_DEPS:-}"; fi
STAMP="$D/.stamp-venv${SUFFIX}-$(echo "ricxappframe${PIP_RICXAPPFRAME} asn1tools${PIP_ASN1TOOLS} ${PIP_HRDL_DEPS}" | sha256sum | cut -c1-16)"
# flock: as xApps proponentes esperam este marcador; dois pods da kpm-probe nunca instalam ao mesmo tempo
exec 9>"$D/.venv${SUFFIX}.lock"
flock 9
if [ ! -f "$STAMP" ]; then
  log "venv ${VENV}: ricxappframe==${PIP_RICXAPPFRAME} (sem dependências) asn1tools==${PIP_ASN1TOOLS}"
  rm -rf "$VENV" && python3 -m venv "$VENV"
  # Do ricxappframe só o módulo rmr é usado (ctypes); o SDL vem do ricsdl, instalado no passo seguinte.
  "$VENV/bin/pip" install -q --no-cache-dir --no-deps "ricxappframe==${PIP_RICXAPPFRAME}"
  # --no-compile: compilar o bytecode dos módulos grandes do pycrate estoura a memória do pod
  "$VENV/bin/pip" install -q --no-cache-dir --no-compile "asn1tools==${PIP_ASN1TOOLS}" ${PIP_HRDL_DEPS}
  "$VENV/bin/python" -c "from ricxappframe.rmr import rmr; import asn1tools, pydantic, numpy, pycrate_asn1rt, structlog"
  touch "$STAMP"
fi
# SDL da RDL (ricsdl sobre o DBaaS), com marcador próprio: acrescenta ao venv existente sem refazê-lo (o venv da
# N12 leva o PyTorch). O ricsdl fixa hiredis==2.0.0, sem wheel para o Python 3.10/3.12 da imagem (exigiria
# compilador C); o hiredis é só um acelerador opcional do redis-py, então o ricsdl vai sem dependências.
SSTAMP="$D/.stamp-sdl${SUFFIX}-$(echo "${PIP_SDL_DEPS:?PIP_SDL_DEPS ausente: a RDL usa o SDL do RIC}" | sha256sum | cut -c1-16)"
if [ ! -f "$SSTAMP" ]; then
  log "venv ${VENV}: SDL (${PIP_SDL_DEPS})"
  SDL_PKGS=""; OUTROS=""
  for p in ${PIP_SDL_DEPS}; do case "$p" in ricsdl==*) SDL_PKGS="$SDL_PKGS $p" ;; *) OUTROS="$OUTROS $p" ;; esac; done
  [ -n "$OUTROS" ] && "$VENV/bin/pip" install -q --no-cache-dir --no-compile ${OUTROS}
  [ -n "$SDL_PKGS" ] && "$VENV/bin/pip" install -q --no-cache-dir --no-deps ${SDL_PKGS}
  "$VENV/bin/python" -c "import redis; from ricsdl.syncstorage import SyncStorage"
  touch "$SSTAMP"
fi
if [ -n "$TORCH_SPEC" ]; then
  TSTAMP="$D/.stamp-torch${SUFFIX}-$(echo "$TORCH_SPEC" | sha256sum | cut -c1-16)"
  if [ ! -f "$TSTAMP" ]; then
    log "venv ${VENV}: ${TORCH_SPEC} (índice ${PIP_TORCH_INDEX})"
    # --no-deps: as dependências do torch vão fixadas em PIP_TORCH_DEPS (versões conferidas), sem resolução
    "$VENV/bin/pip" install -q --no-cache-dir --no-compile --no-deps --index-url "$PIP_TORCH_INDEX" "$PIP_TORCH"
    "$VENV/bin/pip" install -q --no-cache-dir --no-compile --no-deps ${PIP_TORCH_DEPS:-}
    "$VENV/bin/python" -c "import torch; print('torch', torch.__version__)"
    touch "$TSTAMP"
  fi
fi
flock -u 9

for entry in $NORI_ASN_FILES; do
  f="${entry%%=*}"; h="${entry#*=}"
  if [ ! -f "$D/asn/$f" ] || [ "$(sha256sum "$D/asn/$f" | cut -d' ' -f1)" != "$h" ]; then
    fetch "$NORI_ASN_BASE_URL/$f" "$D/asn/$f" "$h"
  fi
  log "ASN.1 $f sha256 $h"
done

# Código do repositório (src/) do commit XAPP_RDL_SRC_COMMIT, em base64 no ConfigMap kpm-probe-bundle-src (fora da
# release do Helm), montado em /bundle. Um diretório por processo (kpm-probe e as xApps proponentes dividem o
# volume e podem subir ao mesmo tempo).
confere_pacote() {  # confere_pacote <arquivo> <sha256 esperado>: o pod recebeu o pacote que o deploy declarou?
  local got; got=$(sha256sum "$1" | cut -d' ' -f1)
  if [ -n "$2" ] && [ "$got" != "$2" ]; then
    log "ERRO: $1 tem sha256 $got, esperado $2 (ConfigMap de outro deploy?)"; exit 1
  fi
}
confere_pacote /bundle/src.tar.gz.b64 "${XAPP_RDL_SRC_SHA256:-}"
ROOT_APP="$D/app-${XAPP_NAME:-kpm-probe}"
APP="$ROOT_APP/${XAPP_RDL_SRC_COMMIT}"
if [ ! -d "$APP/src" ]; then
  rm -rf "$ROOT_APP" && mkdir -p "$APP"
  base64 -d /bundle/src.tar.gz.b64 | tar -xz -C "$APP"
fi
log "src/ do commit ${XAPP_RDL_SRC_COMMIT} em $APP"

# RDL-N2: código da Fase 2 (cardl/, seleção do modelo e checkpoints) do commit RDL_F2_COMMIT, entregue pelo chart
if [ "${RDL_LEVEL:-N1}" = "N12" ]; then
  F2="$ROOT_APP/f2-${RDL_F2_COMMIT:?RDL_LEVEL=N12 exige o pacote da Fase 2}"
  confere_pacote /f2/f2.tar.gz.b64 "${RDL_F2_SHA256:-}"
  if [ ! -d "$F2/cardl" ]; then
    rm -rf "$F2" && mkdir -p "$F2"
    base64 -d /f2/f2.tar.gz.b64 | tar -xz -C "$F2"
  fi
  export RDL_F2_DIR="$F2"
  log "RDL-N2 (Fase 2) do commit ${RDL_F2_COMMIT} em $F2"
fi

export ASN_DIR="$D/asn" EVENTS_FILE="${EVENTS_FILE:-$D/logs/kpm_probe_events.jsonl}" XAPP_RDL_APP_DIR="$APP" XAPP_RDL_ASN1_DIR="$D/asn"
exec "$VENV/bin/python" -u "/scripts/${XAPP_MAIN:-kpm_probe.py}"
