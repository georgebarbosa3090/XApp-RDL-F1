#!/usr/bin/env bash
# Preparo de uma xApp proponente sem Docker (docs/01 §B.5). O volume é o da kpm-probe (RDL): o .deb do RMR, o venv
# com ricxappframe/asn1tools/dependências do src/ e o ASN.1 do NORI já estão lá, instalados e conferidos por ela.
# Este pod não instala o venv (o limite de memória dele não comporta o pip): espera o marcador da kpm-probe.
set -euo pipefail
D=/data
mkdir -p "$D/logs"
log() { echo "[$(date -u +%H:%M:%S)] ${XAPP_NAME}: $*"; }

DEB="$D/cache/rmr_${RMR_VERSION}_amd64.deb"
# O mesmo venv da kpm-probe para esta versão do Python (ver o entrypoint dela): venv/ na 3.10, venv-py312/ com a N12
PYVER="$(python3 -c 'import sys; print(f"{sys.version_info[0]}{sys.version_info[1]}")')"
if [ "$PYVER" = "310" ]; then SUFFIX=""; else SUFFIX="-py${PYVER}"; fi
VENV="$D/venv${SUFFIX}"
STAMP="$D/.stamp-venv${SUFFIX}-$(echo "ricxappframe${PIP_RICXAPPFRAME} asn1tools${PIP_ASN1TOOLS} ${PIP_HRDL_DEPS}" | sha256sum | cut -c1-16)"
for i in $(seq 1 120); do
  if [ -f "$STAMP" ] && [ -f "$DEB" ]; then break; fi
  [ "$i" = 1 ] && log "aguardando o venv da kpm-probe ($STAMP)"
  sleep 5
done
[ -f "$STAMP" ] || { log "venv da kpm-probe ausente: implante a kpm-probe primeiro (scripts/deploy_kpm_probe.sh)"; exit 3; }
[ "$(sha256sum "$DEB" | cut -d' ' -f1)" = "$RMR_SHA256" ] || { log "sha256 do RMR divergente"; exit 3; }
dpkg --install "$DEB" >/dev/null && ldconfig
log "RMR ${RMR_VERSION} instalado (sha256 ${RMR_SHA256}); venv $STAMP"

for entry in $NORI_ASN_FILES; do
  f="${entry%%=*}"; h="${entry#*=}"
  [ "$(sha256sum "$D/asn/$f" | cut -d' ' -f1)" = "$h" ] || { log "ASN.1 $f ausente ou divergente"; exit 3; }
done

# Código do repositório (src/) do commit XAPP_RDL_SRC_COMMIT, em base64 no ConfigMap xapps-proponentes-bundle-src
# (fora da release do Helm, docs/04 §7.4), montado em /bundle; um diretório por xApp. O pod confere o sha256.
got=$(sha256sum /bundle/src.tar.gz.b64 | cut -d' ' -f1)
if [ -n "${XAPP_RDL_SRC_SHA256:-}" ] && [ "$got" != "$XAPP_RDL_SRC_SHA256" ]; then
  log "ERRO: pacote do src/ com sha256 $got, esperado $XAPP_RDL_SRC_SHA256"; exit 1
fi
ROOT_APP="$D/app-${XAPP_NAME}"
APP="$ROOT_APP/${XAPP_RDL_SRC_COMMIT}"
if [ ! -d "$APP/src" ]; then
  rm -rf "$ROOT_APP" && mkdir -p "$APP"
  base64 -d /bundle/src.tar.gz.b64 | tar -xz -C "$APP"
fi
log "src/ do commit ${XAPP_RDL_SRC_COMMIT} em $APP"

export ASN_DIR="$D/asn" EVENTS_FILE="$D/logs/${XAPP_NAME}_events.jsonl" XAPP_RDL_APP_DIR="$APP" XAPP_RDL_ASN1_DIR="$D/asn"
if [ "${XAPP_WINDOW_MARKS:-false}" = "true" ]; then      # modo window: lê do SDL o estado das células
  for i in $(seq 1 60); do "$VENV/bin/python" -c "import redis, ricsdl" 2>/dev/null && break; sleep 5; done
fi
exec "$VENV/bin/python" -u /scripts/xapp_pod.py
