#!/bin/bash
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
# Teste do canal e da medida de feixe sem o RIC (docs/07, achados 128 e 129; docs/08 §4.4). Roda dentro do pod do NORI,
# fora da árvore em uso: compila em $T o nori-nli com a sonda e duas bibliotecas do NORI, com a medida de feixe antiga
# (só o caminho direto) e a nova (patch 0015), e roda os braços. Antes, copie esta pasta, os cenários S6F.json e S6G.json
# e os patches 0014 e 0015 para $T. O que a árvore em uso já tiver não é aplicado de novo.
#   [SEG=10] [SEMENTES="1 2 3 4 5"] [BRACOS="par atr nov med nlos F"] bash rodar.sh [processos ao mesmo tempo: 6]
set -eu
N=/workspace/ns-3-dev T=${T:-/workspace/teste-canal}; P=${1:-6}; export SEG=${SEG:-10}; cd "$T"
BRACOS=" ${BRACOS:-par atr nov med nlos F} "
M=model/nori-rdl-beamforming; P15=$T/0015-rdl-medida-de-feixe-pelo-canal.patch
mkdir -p fonte/examples antes/model depois/model lib_antes lib_depois
cp $N/contrib/nori/examples/nori-nli.cc fonte/examples/
grep -q atualizacaoCanalMs fonte/examples/nori-nli.cc || patch -s -p1 -d fonte < 0014-rdl-canal-acompanha-o-ue.patch
patch -s -p1 -d fonte < sonda.patch
for v in antes depois; do cp $N/contrib/nori/$M.cc $N/contrib/nori/$M.h $v/model/; done
if grep -q '\[0015\]' $N/contrib/nori/$M.cc; then patch -s -R -p1 -d antes < "$P15"; else patch -s -p1 -d depois < "$P15"; fi
F=$N/cmake-cache/contrib/nori/CMakeFiles/nori.dir/flags.make
campo() { sed -n "s/^$1 = //p" $F; }
OPC=$(echo "$(campo CXX_DEFINES) $(campo CXX_INCLUDES) $(campo CXX_FLAGS)" | sed 's#-include [^ ]*pch[^ ]*##g; s#-Winvalid-pch##g; s/\\"/"/g')
g++ $OPC -c fonte/examples/nori-nli.cc -o nli.o & a=$!
g++ $OPC -c antes/$M.cc -o antes/feixe.o & b=$!
g++ $OPC -c depois/$M.cc -o depois/feixe.o & c=$!
wait $a; wait $b; wait $c
SO=libns3.48-nori-optimized.so
for v in antes depois; do
  ( cd $N/cmake-cache/contrib/nori
    eval "$(sed "s#\"CMakeFiles/nori.dir/$M.cc.o\"#$T/$v/feixe.o#; s#-o [^ ]*$SO#-o $T/lib_$v/$SO#" CMakeFiles/nori.dir/link.txt)"
    cd examples
    eval "$(sed "s#\"CMakeFiles/nori-nli.dir/nori-nli.cc.o\"#$T/nli.o#; s#-o [^ ]*ns3.48-nori-nli-optimized#-o $T/nli_$v#; s#-Wl,-rpath,#-Wl,-rpath,$T/lib_$v:#; s#[^ ]*/$SO#$T/lib_$v/$SO#" CMakeFiles/nori-nli.dir/link.txt)" )
  ldd "$T/nli_$v" | grep -q "$T/lib_$v/$SO" || { echo "nli_$v não usa a biblioteca de $T"; exit 1; }
done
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
    d["radio"]["condicao"] = "NLOS"
    json.dump(d, open(f"{c}_sem_visada.json", "w", encoding="utf-8"))
PY
um() {  # braço, medida, cenário, regra, semente
  mkdir -p "$T/saida/$1_$5"; cd "$T/saida/$1_$5"
  nice "$T/nli_$2" --arquivo="$T/$3.json" --semente="$5" --execucao=1 --e2=false --janela=0 --regra="$4" > log 2>&1 \
    && echo "$1_$5 ok" || echo "$1_$5 FALHOU"
}
export -f um; export T
lista() { case "$BRACOS" in *" $1 "*) shift; printf '%s\n' "$@";; esac; }
for s in ${SEMENTES:-1 2 3 4 5}; do
  lista par "par_f antes S6G_parado false $s" "par_t antes S6G_parado true $s"
  lista atr "atr_f antes S6G_atributo false $s"
  lista nov "nov_f antes S6G_corrigido false $s" "nov_t antes S6G_corrigido true $s"
  lista med "med_f depois S6G_corrigido false $s" "med_t depois S6G_corrigido true $s"
  lista nlos "svn_f antes S6G_sem_visada false $s" "svn_t antes S6G_sem_visada true $s" \
             "svm_f depois S6G_sem_visada false $s" "svm_t depois S6G_sem_visada true $s"
  [ "$s" -gt 3 ] || lista F "F_par antes S6F_parado false $s" "F_nov antes S6F_corrigido false $s"
done | xargs -P"$P" -L1 bash -c 'um "$@"' _
python3 comparar.py saida
