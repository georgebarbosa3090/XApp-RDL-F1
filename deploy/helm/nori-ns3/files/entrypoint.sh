#!/usr/bin/env bash
# Prepara a bancada ns-3 + 5G-LENA + NORI no volume /workspace (idempotente).
# Reproduz o Dockerfile oficial do NORI sem Docker: dependências, Nokia asn1c,
# e2sim com ASN.1 v3.01 do NORI e patch X.691, ns-3/nr fixados e NORI em contrib/nori.
# Compilações ficam no volume; a cada início só reinstala o que vive no FS efêmero.
set -euo pipefail

W=/workspace
SRC="$W/src"
NS3="$W/ns-3-dev"
JOBS="${BUILD_JOBS:-2}"
mkdir -p "$SRC" "$W/logs" "$W/runs"
rm -f "$W/READY"
export DEBIAN_FRONTEND=noninteractive

log() { echo "[$(date -u +%H:%M:%S)] $*"; }

pin() {  # pin <dir> <repo> <commit>: clona e fixa o commit; falha se não existir
  local dir="$1" repo="$2" commit="$3"
  [ -d "$dir/.git" ] || git clone -q "$repo" "$dir"
  if ! git -C "$dir" cat-file -e "${commit}^{commit}" 2>/dev/null; then
    git -C "$dir" fetch -q origin || true
  fi
  git -C "$dir" cat-file -e "${commit}^{commit}" || { log "ERRO: commit ${commit} não existe em ${repo}"; exit 3; }
  git -C "$dir" checkout -q --force "$commit"
}

log "Dependências do sistema (iguais ao Dockerfile do NORI + tcpdump)"
# Espelho do apt (opcional): para redes em que archive.ubuntu.com/security.ubuntu.com não respondem
if [ -n "${APT_MIRROR:-}" ]; then
  log "Espelho do apt: ${APT_MIRROR}"
  for f in /etc/apt/sources.list /etc/apt/sources.list.d/ubuntu.sources; do
    [ -f "$f" ] && sed -i -E "s#https?://(archive|security)\.ubuntu\.com/ubuntu/?#${APT_MIRROR%/}/#g" "$f"
  done
fi
printf 'Acquire::http::Timeout "60";\nAcquire::Retries "5";\n' > /etc/apt/apt.conf.d/99nori-network

# Cache do apt no volume: o FS do contêiner some a cada reinício do pod, e sem isto cada reinício baixava de novo
# as listas e os ~200 MiB de pacotes (1 a 2 h numa rede lenta). Os .deb ficam em $APT_CACHE/archives e as listas
# em $APT_CACHE/lists/<origem>, uma por combinação de SO, espelho e fonte do gcc-11 (listas de outra origem não
# servem). O `apt-get update` é pulado enquanto as listas da origem tiverem menos de APT_LISTS_MAX_AGE_H horas
# (padrão 168, uma semana); os pacotes e versões instalados não mudam com o cache: o apt escolhe pela lista.
APT_CACHE="$W/apt-cache"
APT_ORIGEM="$(printf '%s|%s|%s' "$(. /etc/os-release && echo "$ID-$VERSION_ID")" "${APT_MIRROR:-imagem}" \
  "${GCC11_SOURCE:-ppa}" | sha256sum | cut -c1-12)"
APT_LISTS="$APT_CACHE/lists/$APT_ORIGEM"
mkdir -p "$APT_CACHE/archives/partial" "$APT_LISTS/partial"
rm -f /etc/apt/apt.conf.d/docker-clean        # a imagem apaga os .deb depois de instalar
printf 'Dir::Cache::Archives "%s/archives";\nDir::State::Lists "%s";\n' "$APT_CACHE" "$APT_LISTS" \
  > /etc/apt/apt.conf.d/98nori-cache
apt_update() {  # apt_update <etapa>: atualiza as listas só se as do volume, desta etapa, estiverem velhas
  local marca="$APT_LISTS/.atualizado-$1"
  if [ -f "$marca" ] && [ -n "$(find "$marca" -mmin -$(( ${APT_LISTS_MAX_AGE_H:-168} * 60 )))" ]; then
    log "apt: listas do volume ($1, origem ${APT_ORIGEM}, de $(date -u -r "$marca" +%Y-%m-%dT%H:%MZ)); sem update"
    return 0
  fi
  apt-get update -q && touch "$marca"
}
apt_install() {  # apt_install <pacotes...>: se falhar com listas velhas (pacote fora do espelho), atualiza e tenta de novo
  apt-get install -y -q "$@" >/dev/null && return 0
  log "apt: instalação falhou com as listas do volume; atualizando e tentando de novo"
  rm -f "$APT_LISTS"/.atualizado-*
  apt-get update -q && touch "$APT_LISTS/.atualizado-base"
  apt-get install -y -q "$@" >/dev/null
}
log "apt: cache em ${APT_CACHE} ($(du -sh "$APT_CACHE/archives" 2>/dev/null | cut -f1) em .deb)"
apt_update base
apt_install build-essential cmake libsctp-dev autoconf automake libtool bison flex \
  libboost-all-dev sudo git python3 libc6-dev sqlite3 libsqlite3-dev libeigen3-dev \
  nlohmann-json3-dev software-properties-common wget tcpdump lksctp-tools
# gcc-11: no ubuntu:20.04 (Dockerfile oficial) vem do PPA ubuntu-toolchain-r/test; no ubuntu:22.04+
# vem do repositório da distribuição (GCC11_SOURCE=distro), para redes sem acesso ao Launchpad.
if [ "${GCC11_SOURCE:-ppa}" = "imagem" ]; then
  log "compilador da distribuição: $(gcc --version | head -1)"
else
if [ "${GCC11_SOURCE:-ppa}" = "ppa" ]; then
  add-apt-repository -y -n ppa:ubuntu-toolchain-r/test >/dev/null
  apt_update ppa
else
  log "gcc-11 do repositório da distribuição ($(. /etc/os-release && echo "$PRETTY_NAME"); sem PPA)"
fi
apt_install gcc-11 g++-11
update-alternatives --install /usr/bin/gcc gcc /usr/bin/gcc-11 20
update-alternatives --install /usr/bin/g++ g++ /usr/bin/g++-11 20
fi
log "apt: pronto ($(du -sh "$APT_CACHE/archives" 2>/dev/null | cut -f1) em .deb no volume)"
USUARIO=developer
# O Ubuntu 24.04 já traz um usuário com UID 1000 (ubuntu): passa a se chamar developer, com o mesmo UID do volume
if ! id developer >/dev/null 2>&1; then
  EXISTENTE="$(getent passwd 1000 | cut -d: -f1 || true)"
  if [ -n "$EXISTENTE" ]; then
    groupmod -n developer "$EXISTENTE" 2>/dev/null || true
    usermod -l "$USUARIO" -d "/home/${USUARIO}" -m -s /bin/bash "$EXISTENTE"
  else
    useradd -m -u 1000 -s /bin/bash developer
  fi
fi
# Os checkouts em /workspace pertencem ao usuário developer (chown abaixo); sem isto o git do root
# recusa ler os repositórios ("dubious ownership"): os commits sairiam vazios no BUILD_INFO.json
# e, num reinício do pod, pin() acusaria commit inexistente.
git config --global --replace-all safe.directory '*'

log "NORI ${NORI_COMMIT}"
pin "$SRC/nori" "$NORI_REPO" "$NORI_COMMIT"

log "Nokia asn1c ${ASN1C_COMMIT}"
STAMP_ASN1C="$W/.stamp-asn1c-${ASN1C_COMMIT}"
if [ ! -f "$STAMP_ASN1C" ]; then
  pin "$SRC/asn1c" "$ASN1C_REPO" "$ASN1C_COMMIT"
  ( cd "$SRC/asn1c" && autoreconf -iv >/dev/null && ./configure >/dev/null && make -j"$JOBS" >/dev/null )
  touch "$STAMP_ASN1C"
fi
make -C "$SRC/asn1c" install >/dev/null && ldconfig

log "e2sim ${E2SIM_COMMIT} com ASN.1 v3.01 do NORI"
E2SIM="$SRC/e2-interface"
STAMP_E2SIM="$W/.stamp-e2sim-${E2SIM_COMMIT}-${NORI_COMMIT}-ind"     # -ind: com a correção do tamanho da Indication
E2SIM_NOVO=0
if [ ! -f "$STAMP_E2SIM" ]; then
  pin "$E2SIM" "$E2SIM_REPO" "$E2SIM_COMMIT"
  cd "$E2SIM/e2sim/asn1c"
  rm -f ./*.c ./*.h Makefile.am.libasncodec asn_constant.h
  mkdir -p asn/v03 && cp "$SRC/nori/asn/v03/"*.asn asn/v03/
  asn1c -fcompound-names -fno-include-deps -findirect-choice -no-gen-OER -no-gen-example \
    ./asn/v03/e2ap-common-v03.01.asn ./asn/v03/e2ap-constant-v03.01.asn ./asn/v03/e2ap-container-v03.01.asn \
    ./asn/v03/e2ap-epd-v03.01.asn ./asn/v03/e2ap-ied-v03.01.asn ./asn/v03/e2ap-pdu-v03.01.asn >/dev/null
  asn1c -fcompound-names -fno-include-deps -findirect-choice -no-gen-OER -no-gen-example \
    ./asn/v03/e2sm-v03.01.asn ./asn/v03/e2sm-kpm-v03.00.asn ./asn/v03/e2sm-rc-v03.01.asn >/dev/null
  # Patch X.691/10.6 extraído do próprio Dockerfile do NORI (fonte única, sem cópia manual)
  PATCH_CMD="$(grep -m1 '^RUN python3 -c' "$SRC/nori/Dockerfile" | sed 's/^RUN //; s#/tmp/e2-interface#'"$E2SIM"'#g')"
  [ -n "$PATCH_CMD" ] || { log "ERRO: patch constr_CHOICE não encontrado no Dockerfile do NORI"; exit 4; }
  bash -c "$PATCH_CMD"
  cd "$E2SIM/e2sim"
  python3 - <<'PY'
import re
path = "CMakeLists.txt"
s = open(path).read()
s = s.replace("$<TARGET_OBJECTS:def_objects>", "$<TARGET_OBJECTS:asn1_objects>;$<TARGET_OBJECTS:def_objects>")
marker = "unset( DEV_PKG  CACHE )"
block = "install(\n    FILES\n        src/messagerouting/e2ap_asn1c_codec.h\n    DESTINATION\n        ${install_inc}\n)\n"
assert marker in s, "marcador DEV_PKG ausente no CMakeLists do e2sim"
s = s.replace(marker, block + marker, 1)
open(path, "w").write(s)
PY
  # O e2sim reserva sempre 8192 bytes para a RIC Indication Message e copia message_length por cima: o KPM com muitos
  # UEs (20 no S1) corrompia a memória ("malloc(): invalid size"). Reserva o tamanho real.
  IND=src/encoding/encode_e2apv1.cpp
  [ "$(grep -c 'RICindicationMessage.buf = (uint8_t\*)calloc(1,8192);' "$IND")" -ge 1 ] || { log "ERRO: ponto da correção da Indication ausente no e2sim"; exit 4; }
  python3 - "$IND" <<'PY'
import sys
s = open(sys.argv[1]).read()
i = s.index("void encoding::generate_e2apv1_indication_request_parameterized(")
old = "RICindicationMessage.buf = (uint8_t*)calloc(1,8192);"
assert s[i:].count(old) == 1, "a função de Indication parametrizada do e2sim mudou"
open(sys.argv[1], "w").write(s[:i] + s[i:].replace(old, "RICindicationMessage.buf = (uint8_t*)calloc(1, message_length);"))
PY
  # e o envio e a leitura SCTP cortam em MAX_SCTP_BUFFER (10000): passa a 256 KiB, o mesmo da leitura do E2Term
  grep -q '^#define MAX_SCTP_BUFFER  *10000$' src/DEF/e2sim_defs.h || { log "ERRO: MAX_SCTP_BUFFER ausente no e2sim"; exit 4; }
  sed -i 's/^#define MAX_SCTP_BUFFER  *10000$/#define MAX_SCTP_BUFFER     262144/' src/DEF/e2sim_defs.h
  E2SIM_NOVO=1
  mkdir -p build && cd build && cmake .. -DDEV_PKG=1 >/dev/null && make package -j"$JOBS" >/dev/null
  touch "$STAMP_E2SIM"
fi
dpkg --install "$E2SIM/e2sim/build/e2sim-dev_1.0.0_amd64.deb" >/dev/null && ldconfig

STAMP_NS3="$W/.stamp-ns3-${NS3_COMMIT}-${NR_COMMIT}-${NORI_COMMIT}-${BUILD_PROFILE}"
if [ ! -f "$STAMP_NS3" ]; then
  log "ns-3 ${NS3_COMMIT} + nr ${NR_COMMIT} + contrib/nori: preparo e compilação"
  pin "$NS3" "$NS3_REPO" "$NS3_COMMIT"
  pin "$NS3/contrib/nr" "$NR_REPO" "$NR_COMMIT"
  rm -rf "$NS3/contrib/nori" && mkdir -p "$NS3/contrib/nori"
  ( cd "$SRC/nori" && git archive "$NORI_COMMIT" ) | tar -x -C "$NS3/contrib/nori"
  chown -R developer: "$NS3"
  EX_FLAG=$([ "${ENABLE_EXAMPLES}" = "true" ] && echo --enable-examples || echo --disable-examples)
  set -o pipefail
  su developer -c "cd '$NS3' && ./ns3 configure -d '${BUILD_PROFILE}' ${EX_FLAG} && ./ns3 build -j${JOBS}" \
    2>&1 | tee "$W/logs/build_ns3_$(date -u +%Y%m%dT%H%M%SZ).log"
  touch "$STAMP_NS3"
else
  # Já compilado: não tocar nos fontes. Um checkout ou nova extração muda os horários dos
  # arquivos e faz o próximo ./ns3 recompilar tudo (com todos os núcleos, estourando a memória).
  log "ns-3 ${NS3_COMMIT} + nr ${NR_COMMIT} + contrib/nori: já compilado; conferindo commits"
  [ "$(git -C "$NS3" rev-parse HEAD)" = "$NS3_COMMIT" ] || { log "ERRO: ns-3 fora do commit fixado"; exit 5; }
  [ "$(git -C "$NS3/contrib/nr" rev-parse HEAD)" = "$NR_COMMIT" ] || { log "ERRO: nr fora do commit fixado"; exit 5; }
fi

# Patches do projeto sobre o NORI (deploy/helm/nori-ns3/files/patches, listados com sha256 no
# reproducibility/versions.lock). Idempotente: só aplica o que falta e então recompila (-j${JOBS}).
# Os patches se sobrepõem (0002 e 0004 alteram linhas do 0001), então "já aplicado" não se testa
# um a um: com todos aplicados, o reverso do 0001 sozinho falha. Conta-se quantos, na ordem, já
# estão na árvore desfazendo do último para o primeiro numa cópia; aplica-se só o restante.
mapfile -t PATCHES < <(ls /scripts/*.patch 2>/dev/null | sort)
patches_aplicados() {
  local k i t ok
  for (( k=${#PATCHES[@]}; k>0; k-- )); do
    t="$(mktemp -d)"; cp -a "$NS3/contrib/nori/." "$t/"; ok=1
    for (( i=k-1; i>=0; i-- )); do
      ( cd "$t" && patch -p1 -R -s -f --no-backup-if-mismatch < "${PATCHES[i]}" ) >/dev/null 2>&1 || { ok=0; break; }
    done
    rm -rf "$t"
    if [ "$ok" = 1 ]; then echo "$k"; return; fi
  done
  echo 0
}
PATCHED=0
# Patches do projeto que esta versão do NORI tornou desnecessários (criação, desativação e motivo)
if [ -s /scripts/DESATIVADOS.txt ]; then
  while IFS= read -r l; do [ -n "$l" ] && log "patch DESATIVADO: $l"; done < /scripts/DESATIVADOS.txt
fi
N_APLICADOS="$(patches_aplicados)"
for (( i=0; i<${#PATCHES[@]}; i++ )); do
  pf="${PATCHES[i]}"
  name="$(basename "$pf")"
  if [ "$i" -lt "$N_APLICADOS" ]; then
    log "patch ${name}: já aplicado"
  elif ( cd "$NS3/contrib/nori" && patch -p1 --dry-run -s -f < "$pf" ) >/dev/null 2>&1; then
    ( cd "$NS3/contrib/nori" && patch -p1 -s -f --no-backup-if-mismatch < "$pf" )
    chown -R developer: "$NS3/contrib/nori"
    log "patch ${name}: aplicado (sha256 $(sha256sum "$pf" | cut -d' ' -f1))"
    PATCHED=1
  else
    log "ERRO: patch ${name} não se aplica ao NORI ${NORI_COMMIT}"; exit 7
  fi
done
# 5G-LENA, coletor de estatísticas por UE: dois defeitos, corrigidos no próprio arquivo. Idempotente: cada
# correção tem a sua marca, e um NORI que já tem a primeira recebe só a segunda.
#  1. Quando um UE refaz o acesso e a ligação (célula, RNTI) já foi usada, o coletor chama erase(end()). Só um
#     NS_ASSERT protege esse caso, e ele não existe no perfil optimized: a memória se corrompe e a simulação
#     aborta com "free(): invalid pointer". Sem ligação guardada não há o que conectar, e o evento é ignorado.
#  2. O coletor só liga os contadores aos canais do UE na primeira conexão. Depois de uma queda do enlace, o UE
#     volta com canais novos, sem contador, e o KPM dá vazão zero até o fim (achado 122). Na queda do enlace ou na
#     falha de uma troca de célula, o UE sai das listas de já vistos, e a conexão seguinte liga os contadores como
#     a primeira.
CONECTOR="$NS3/contrib/nr/helper/nr-bearer-stats-connector.cc"
if [ -f "$CONECTOR" ]; then
  ANTES="$(sha256sum "$CONECTOR")"
  python3 - "$CONECTOR" <<'PY' || { log "ERRO: coletor de estatísticas do 5G-LENA mudou"; exit 7; }
import sys
s = open(sys.argv[1]).read()
correcoes = [
    ("[xapp-rdl] novo acesso, ligação já usada",
     "    NS_ASSERT(it != m_ueManagerPathByCellIdRnti.end());\n",
     "    if (it == m_ueManagerPathByCellIdRnti.end()) // [xapp-rdl] novo acesso, ligação já usada\n"
     "    {\n        return;\n    }\n"),
    ("[xapp-rdl] queda do enlace",
     "        m_connected = true;\n",
     "        // [xapp-rdl] queda do enlace: os canais do UE são apagados, e os da próxima conexão são outros\n"
     "        for (const std::string queda : {\"RadioLinkFailure\", \"HandoverEndError\"})\n"
     "        {\n"
     "            Config::Connect(\"/NodeList/*/DeviceList/*/NrUeRrc/\" + queda,\n"
     "                            Callback<void, std::string, uint64_t, uint16_t, uint16_t>(\n"
     "                                [this](std::string, uint64_t imsi, uint16_t, uint16_t) {\n"
     "                                    m_imsiSeenUe.erase(imsi);\n"
     "                                    m_imsiSeenGnb.erase(imsi);\n"
     "                                }));\n"
     "        }\n"
     "        m_connected = true;\n"),
]
for marca, antes, depois in correcoes:
    if marca in s:
        continue
    assert s.count(antes) == 1, "trecho não encontrado uma única vez: " + marca
    s = s.replace(antes, depois)
open(sys.argv[1], "w").write(s)
PY
  if [ "$ANTES" != "$(sha256sum "$CONECTOR")" ]; then
    log "5G-LENA: coletor de estatísticas corrigido (sha256 $(sha256sum "$CONECTOR" | cut -d' ' -f1))"
    PATCHED=1
  fi
fi
if [ "$E2SIM_NOVO" = 1 ]; then      # a libns3 do NORI precisa ser ligada de novo ao e2sim
  touch "$NS3"/contrib/nori/{model,helper}/*.cc; PATCHED=1
fi
if [ "$PATCHED" = 1 ]; then
  # Reconfigura antes: um patch pode criar exemplo novo (0003: nori-rdl-multicell), e o ./ns3 só
  # conhece os alvos registrados na última configuração.
  log "reconfiguração e recompilação incremental após patches (-j${JOBS})"
  EX_FLAG=$([ "${ENABLE_EXAMPLES}" = "true" ] && echo --enable-examples || echo --disable-examples)
  set -o pipefail
  su developer -c "cd '$NS3' && ./ns3 configure -d '${BUILD_PROFILE}' ${EX_FLAG} >/dev/null && ./ns3 build -j${JOBS}" \
    2>&1 | tee "$W/logs/build_patches_$(date -u +%Y%m%dT%H%M%SZ).log"
fi

# Variante do projeto em scratch/ (os fontes do NORI ficam intactos), gerada do exemplo RC:
#  - grava flowmonitor.xml ao fim de Simulator::Run() (o exemplo instala o FlowMonitor mas não grava);
#  - grava slice_series.csv a cada 0,5 s simulado: contadores acumulados do FlowMonitor por UE/fatia
#    com o tempo simulado e o relógio de parede, para alinhar ao PCAP E2 e medir o efeito do Control
#    (o KPM do NORI não mede vazão por UE: DRB.UEThpDl sai sempre 0).
# Os arquivos vão para o --cwd da execução (raw/). Só recompila quando a variante muda.
if [ "${NORI_VARIANTE_S8:-true}" = "true" ]; then
VAR_DST="$NS3/scratch/nori-rc-slicing-flowmon.cc"
VAR_TMP="$(mktemp)"
python3 - "$NS3/contrib/nori/examples/nori-rc-slicing-demo.cc" "$VAR_TMP" <<'PY' || { log "ERRO: variante FlowMonitor não gerada"; exit 6; }
import sys
src, dst = sys.argv[1:3]
text = open(src).read()

def insert(text, anchor, new, before=False):
    if text.count(anchor) != 1:
        sys.exit(f"ponto de inserção não é único no exemplo do NORI: {anchor.strip()!r}")
    return text.replace(anchor, (new + anchor) if before else (anchor + new))

text = insert(text, "#include <vector>\n", "#include <chrono>\n#include <fstream>\n")
series_fn = r'''
// [xapp-rdl] Série temporal do FlowMonitor por UE/fatia (medida de referência da RAN), com tempo
// simulado e relógio de parede (simulação em tempo real) para alinhar ao PCAP E2.
static void
XappRdlSliceSeries(Ptr<FlowMonitor> monitor,
                   FlowMonitorHelper* helper,
                   std::map<Ipv4Address, uint32_t> ueIpToIndex,
                   double interval,
                   double simTime)
{
    static std::ofstream out;
    if (!out.is_open())
    {
        out.open("slice_series.csv");
        out << "sim_time_s,wall_epoch_s,ue_index,sst,tx_packets,rx_packets,rx_bytes,delay_sum_s\n";
    }
    Ptr<Ipv4FlowClassifier> classifier = DynamicCast<Ipv4FlowClassifier>(helper->GetClassifier());
    std::map<uint32_t, FlowMonitor::FlowStats> perUe;
    for (const auto& it : monitor->GetFlowStats())
    {
        Ipv4FlowClassifier::FiveTuple t = classifier->FindFlow(it.first);
        auto idx = ueIpToIndex.find(t.destinationAddress);
        if (idx == ueIpToIndex.end())
        {
            continue;
        }
        FlowMonitor::FlowStats& acc = perUe[idx->second];
        acc.txPackets += it.second.txPackets;
        acc.rxPackets += it.second.rxPackets;
        acc.rxBytes += it.second.rxBytes;
        acc.delaySum += it.second.delaySum;
    }
    double wall = std::chrono::duration<double>(std::chrono::system_clock::now().time_since_epoch()).count();
    double now = Simulator::Now().GetSeconds();
    for (uint32_t i = 0; i < ueIpToIndex.size(); ++i)
    {
        const FlowMonitor::FlowStats& s = perUe[i];
        int sst = (i == 0) ? 1 : 2; // mapeamento do exemplo: UE 0 eMBB (SST 1), UE 1 URLLC (SST 2)
        out << std::fixed << std::setprecision(6) << now << "," << wall << "," << i << "," << sst << ","
            << s.txPackets << "," << s.rxPackets << "," << s.rxBytes << "," << s.delaySum.GetSeconds() << "\n";
    }
    out.flush();
    if (simTime <= 0.0 || now + interval <= simTime)
    {
        Simulator::Schedule(Seconds(interval), &XappRdlSliceSeries, monitor, helper, ueIpToIndex, interval, simTime);
    }
}

'''
ue_fn = r'''
// [xapp-rdl] Registro de UEs ao vivo: linhas [RDL-UE] em std::cout (o perfil optimized compila sem
// NS_LOG), ligadas aos traces RRC do 5G-LENA no gNB e no UE.
static void
XappRdlUeNewContext(std::string, uint16_t cellId, uint16_t rnti)
{
    std::cout << "[RDL-UE] t=" << Simulator::Now().GetSeconds() << "s gNB: novo contexto de UE (célula "
              << cellId << ", RNTI " << rnti << ")" << std::endl;
}

static void
XappRdlUeGnbConnected(std::string, uint64_t imsi, uint16_t cellId, uint16_t rnti)
{
    std::cout << "[RDL-UE] t=" << Simulator::Now().GetSeconds() << "s gNB: conexão RRC estabelecida IMSI "
              << imsi << " (célula " << cellId << ", RNTI " << rnti << ")" << std::endl;
}

static void
XappRdlUeCellSelected(std::string, uint64_t imsi, uint16_t cellId)
{
    std::cout << "[RDL-UE] t=" << Simulator::Now().GetSeconds() << "s UE IMSI " << imsi
              << ": seleção inicial de célula concluída (célula " << cellId << ")" << std::endl;
}

static void
XappRdlUeConnected(std::string, uint64_t imsi, uint16_t cellId, uint16_t rnti)
{
    std::cout << "[RDL-UE] t=" << Simulator::Now().GetSeconds() << "s UE IMSI " << imsi
              << ": conexão RRC estabelecida (célula " << cellId << ", RNTI " << rnti << ")" << std::endl;
}

static void
XappRdlUeSummary(NetDeviceContainer ueDevs, Ipv4InterfaceContainer ueIps)
{
    for (uint32_t i = 0; i < ueDevs.GetN(); ++i)
    {
        Ptr<NrUeNetDevice> dev = DynamicCast<NrUeNetDevice>(ueDevs.Get(i));
        std::cout << "[RDL-UE] t=" << Simulator::Now().GetSeconds() << "s UE " << i << " IMSI "
                  << (dev ? dev->GetImsi() : 0) << " IP " << ueIps.GetAddress(i) << " fatia "
                  << (i == 0 ? "eMBB (SST 1)" : "URLLC (SST 2)") << std::endl;
    }
}

static void
XappRdlConnectUeTraces()
{
    struct Hook { const char* path; bool ok; };
    Hook hooks[] = {
        {"/NodeList/*/DeviceList/*/NrGnbRrc/NewUeContext",
         Config::ConnectFailSafe("/NodeList/*/DeviceList/*/NrGnbRrc/NewUeContext", MakeCallback(&XappRdlUeNewContext))},
        {"/NodeList/*/DeviceList/*/NrGnbRrc/ConnectionEstablished",
         Config::ConnectFailSafe("/NodeList/*/DeviceList/*/NrGnbRrc/ConnectionEstablished", MakeCallback(&XappRdlUeGnbConnected))},
        {"/NodeList/*/DeviceList/*/NrUeRrc/InitialCellSelectionEndOk",
         Config::ConnectFailSafe("/NodeList/*/DeviceList/*/NrUeRrc/InitialCellSelectionEndOk", MakeCallback(&XappRdlUeCellSelected))},
        {"/NodeList/*/DeviceList/*/NrUeRrc/ConnectionEstablished",
         Config::ConnectFailSafe("/NodeList/*/DeviceList/*/NrUeRrc/ConnectionEstablished", MakeCallback(&XappRdlUeConnected))},
    };
    for (const auto& h : hooks)
    {
        std::cout << "[RDL-UE] trace " << h.path << ": " << (h.ok ? "conectado" : "indisponível") << std::endl;
    }
}

'''
text = insert(text, "int\nmain(int argc, char* argv[])\n", series_fn + ue_fn, before=True)
text = insert(text, "\n    Simulator::Run();\n",
              "\n    // [xapp-rdl] série por fatia a cada 0,5 s simulado\n"
              "    Simulator::Schedule(Seconds(0.5), &XappRdlSliceSeries, monitor, &flowmonHelper, ueIpToIndex, 0.5, simTime);\n"
              "    // [xapp-rdl] registro de UEs: traces RRC e resumo UE -> IMSI, IP e fatia\n"
              "    XappRdlConnectUeTraces();\n"
              "    Simulator::Schedule(Seconds(0.3), &XappRdlUeSummary, ueDevs, ueIpIfaces);\n",
              before=True)
text = insert(text, "\n    Simulator::Run();\n",
              "\n    // [xapp-rdl] FlowMonitor gravado em XML para o certificador (R9/R10)\n"
              "    monitor->CheckForLostPackets();\n"
              "    monitor->SerializeToXmlFile(\"flowmonitor.xml\", true, true);\n")
open(dst, "w").write("// Gerado pelo chart nori-ns3 a partir de contrib/nori/examples/nori-rc-slicing-demo.cc\n" + text)
PY
if ! cmp -s "$VAR_TMP" "$VAR_DST"; then
  install -o developer -g developer -m 644 "$VAR_TMP" "$VAR_DST"
  log "scratch/nori-rc-slicing-flowmon.cc atualizado: reconfiguração e compilação incremental (-j${JOBS})"
  EX_FLAG=$([ "${ENABLE_EXAMPLES}" = "true" ] && echo --enable-examples || echo --disable-examples)
  set -o pipefail
  su developer -c "cd '$NS3' && ./ns3 configure -d '${BUILD_PROFILE}' ${EX_FLAG} >/dev/null && ./ns3 build -j${JOBS} nori-rc-slicing-flowmon" \
    2>&1 | tee "$W/logs/build_flowmon_$(date -u +%Y%m%dT%H%M%SZ).log"
fi
rm -f "$VAR_TMP"
fi
chown -R developer: "$W/runs" "$W/logs"

python3 - <<PY
import json, subprocess
def rev(d):
    return subprocess.run(["git", "-C", d, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
def first(cmd):
    out = subprocess.run(cmd, capture_output=True, text=True).stdout.strip().splitlines()
    return out[0] if out else ""
info = {
    "backend": "NORI_NS3",
    "imagem": "${NORI_IMAGEM:-}" or None,
    "ns3_commit": rev("$NS3"),
    "ns3_version": open("$NS3/VERSION").read().strip() if __import__("os").path.exists("$NS3/VERSION") else first(["git", "-C", "$NS3", "describe", "--tags", "--always"]),
    "nr_commit": rev("$NS3/contrib/nr"),
    "fiveg_lena_version": first(["git", "-C", "$NS3/contrib/nr", "describe", "--tags", "--always"]),
    "nori_commit": rev("$SRC/nori"),
    "e2sim_commit": rev("$E2SIM"),
    "asn1c_commit": rev("$SRC/asn1c"),
    "e2ap": "v03.01", "e2sm_kpm": "v03.00", "e2sm_rc": "v03.01",
    "nori_patches": [{"file": __import__("os").path.basename(p),
                      "sha256": __import__("hashlib").sha256(open(p, "rb").read()).hexdigest()}
                     for p in sorted(__import__("glob").glob("/scripts/*.patch"))],
    "nr_stats_connector_corrigido": "xapp-rdl" in open("$NS3/contrib/nr/helper/nr-bearer-stats-connector.cc").read()
        if __import__("os").path.exists("$NS3/contrib/nr/helper/nr-bearer-stats-connector.cc") else None,
    "nr_stats_connector_religa_apos_queda": "[xapp-rdl] queda do enlace" in open("$NS3/contrib/nr/helper/nr-bearer-stats-connector.cc").read()
        if __import__("os").path.exists("$NS3/contrib/nr/helper/nr-bearer-stats-connector.cc") else None,
    "build_profile": "${BUILD_PROFILE}",
    "compiler": first(["g++", "--version"]),
    "gcc11_source": "${GCC11_SOURCE:-ppa}",
    "os": first(["bash", "-c", ". /etc/os-release && echo \$PRETTY_NAME"]),
}
json.dump(info, open("/workspace/BUILD_INFO.json", "w"), indent=2)
print(json.dumps(info, indent=2))
PY

touch "$W/READY"
# Compilação da imagem (docker/nori/Dockerfile): o preparo termina aqui
if [ "${NORI_SO_COMPILA:-false}" = "true" ]; then log "compilação da imagem concluída"; exit 0; fi
log "Bancada pronta. Execute cenários com: kubectl exec -it <pod> -- bash /scripts/run.sh <exemplo> <run_id> [args]"
exec sleep infinity
