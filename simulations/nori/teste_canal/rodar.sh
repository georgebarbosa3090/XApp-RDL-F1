#!/bin/bash
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
# Teste do canal sem o RIC (docs/07, achado 128; docs/08 §4.4). Roda dentro do pod do NORI, fora da árvore em uso:
# compila o nori-nli com a sonda em $T e roda os braços. Antes, copie esta pasta, os cenários S6F.json e S6G.json e o
# patch 0014 para $T. Se a árvore em uso já tiver o 0014, ele não é aplicado de novo.
#   [SEG=10] [SEMENTES="1 2 3 4 5"] bash rodar.sh [processos ao mesmo tempo: 6]
set -eu
N=/workspace/ns-3-dev T=${T:-/workspace/teste-canal}; P=${1:-6}; export SEG=${SEG:-10}; cd "$T"
mkdir -p fonte/examples; cp $N/contrib/nori/examples/nori-nli.cc fonte/examples/
grep -q atualizacaoCanalMs fonte/examples/nori-nli.cc || patch -s -p1 -d fonte < 0014-rdl-canal-acompanha-o-ue.patch
patch -s -p1 -d fonte < sonda.patch
F=$N/cmake-cache/contrib/nori/CMakeFiles/nori.dir/flags.make
campo() { sed -n "s/^$1 = //p" $F; }
g++ $(echo "$(campo CXX_DEFINES) $(campo CXX_INCLUDES) $(campo CXX_FLAGS)" | sed 's#-include [^ ]*pch[^ ]*##g; s#-Winvalid-pch##g; s/\\"/"/g') \
  -c fonte/examples/nori-nli.cc -o nli.o
( cd $N/cmake-cache/contrib/nori/examples
  eval "$(sed "s#\"CMakeFiles/nori-nli.dir/nori-nli.cc.o\"#$T/nli.o#; s#-o [^ ]*ns3.48-nori-nli-optimized#-o $T/nli#" CMakeFiles/nori-nli.dir/link.txt)" )
# Só os 6 UEs que andam, com tráfego leve: o teste é do feixe, e não da carga
python3 - <<'PY'
import json
import os
for c in ("S6F", "S6G"):
    d = json.load(open(f"{c}.json", encoding="utf-8"))
    d.pop("_xapps")
    d["ues"] = [u for u in d["ues"] if "mobilidade" in u]
    for u in d["ues"]:
        for p in u["perfis"]:
            p["trafego"] = [{"bytes": 500, "intervaloUs": 2000, "inicio": 0.6, "fim": 30}]
    d["simTime"] = int(os.environ["SEG"])
    corrigido = d["radio"].pop("atualizacaoCanalMs")
    json.dump(d, open(f"{c}_parado.json", "w", encoding="utf-8"))
    d["atributos"] = {"ns3::ThreeGppChannelModel::UpdatePeriod": "100ms"}
    json.dump(d, open(f"{c}_atributo.json", "w", encoding="utf-8"))
    del d["atributos"]
    d["radio"]["atualizacaoCanalMs"] = corrigido
    json.dump(d, open(f"{c}_corrigido.json", "w", encoding="utf-8"))
PY
um() {  # braço, cenário, regra, semente
  mkdir -p "$T/saida/$1_$4"; cd "$T/saida/$1_$4"
  nice "$T/nli" --arquivo="$T/$2.json" --semente="$4" --execucao=1 --e2=false --janela=0 --regra="$3" > log 2>&1 \
    && echo "$1_$4 ok" || echo "$1_$4 FALHOU"
}
export -f um; export T
{ for s in ${SEMENTES:-1 2 3 4 5}; do
    echo "par_f S6G_parado false $s"; echo "par_t S6G_parado true $s"; echo "atr_f S6G_atributo false $s"
    echo "nov_f S6G_corrigido false $s"; echo "nov_t S6G_corrigido true $s"
    [ "$s" -gt 3 ] || { echo "F_par S6F_parado false $s"; echo "F_nov S6F_corrigido false $s"; }
  done
} | xargs -P"$P" -L1 bash -c 'um "$@"' _
python3 comparar.py saida
