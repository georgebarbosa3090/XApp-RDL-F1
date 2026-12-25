#!/usr/bin/env bash
# Início do pod com a imagem pronta (docker/nori/Dockerfile): nada é baixado nem compilado.
# Só fica pronto se os patches do chart forem os que a imagem compilou (nome e sha256).
set -euo pipefail
W=/workspace
rm -f "$W/READY"; mkdir -p "$W/runs" "$W/logs" "$W/cenarios"
python3 - <<'PY'
import glob, hashlib, json, os, sys
imagem = {p["file"]: p["sha256"] for p in json.load(open("/workspace/BUILD_INFO.json"))["nori_patches"]}
chart = {os.path.basename(p): hashlib.sha256(open(p, "rb").read()).hexdigest() for p in glob.glob("/scripts/*.patch")}
if imagem != chart:
    sys.exit("ERRO: os patches do chart não são os da imagem: "
             + ", ".join(sorted(n for n in imagem.keys() | chart.keys() if imagem.get(n) != chart.get(n))))
print(f"patches da imagem conferidos: {', '.join(sorted(imagem))}")
PY
chown developer: "$W/runs" "$W/logs"
touch "$W/READY"
echo "Bancada pronta: imagem ${NORI_IMAGEM:-sem versão}"
exec sleep infinity
