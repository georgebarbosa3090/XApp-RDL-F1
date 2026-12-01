#!/usr/bin/env bash
# Executa UM cenário de conflito do catálogo (S0–S8) na bancada NORI, ao vivo, com a cadeia E2 real:
#   1. escreve o cenário no volume da xApp kpm-probe (modo catalog) e espera ela ficar pronta;
#   2. roda nori-rc-slicing-flowmon no pod do NORI, com a saída do cenário no terminal
#      (vazão por fatia, [RDL-UE], E2 Setup, Subscription e recebimento do Control);
#   3. traz a evidência, recorta os eventos da xApp, disseca o E2 (tshark) e mede o efeito na RAN.
#
# Uso (Ubuntu do WSL, a partir da raiz do repositório ou de qualquer lugar):
#   bash scripts/run_nori_scenario.sh S1 1001
# RC_MODE=xapps: malha fechada com as xApps proponentes reais (docs/12 §10.2; kpm-probe implantada com
#   --set rc.decision=xapps --set proponentes.enabled=true). Padrão: catalog.
# Pré-requisitos: RIC Release I, bancada NORI e xApp kpm-probe em modo catalog
#   (bash scripts/deploy_kpm_probe.sh --set rc.decision=catalog).
# Variáveis: SIM_TIME (40), TRAFFIC_RATE (300Mb/s), E2_PERIOD (1), KUBECONFIG,
#   RUN_TAG (condição no run_id: nori_<S>_B3<RUN_TAG>_seed<N>, ex.: _bw50) e SCENARIO_ARGS (argumentos
#   extras do cenário, ex.: --bandwidth=50e6). Um RUN_TAG só com [a-z0-9_].
#   BASELINE (B3 = RDL-N1, padrão; B0/B1/B2 = sem coordenação, FIFO, prioridade estática): gravado em
#   /data/rdl_baseline na xApp e no run_id (nori_<S>_<BASELINE>..._seed<N>).
set -uo pipefail
[ $# -eq 2 ] || { echo "Uso: $0 <S0..S8> <semente>" >&2; exit 64; }
SCENARIO="$1"; SEED="$2"
[[ "$SCENARIO" =~ ^S[0-8]$ ]] || { echo "cenário inválido: $SCENARIO (S0..S8)" >&2; exit 64; }
[[ "$SEED" =~ ^[0-9]+$ ]] || { echo "semente inválida: $SEED" >&2; exit 64; }
REPO="$(cd "$(dirname "$0")/.." && pwd)"
export KUBECONFIG="${KUBECONFIG:-$(systemctl is-active --quiet k3s 2>/dev/null && echo /etc/rancher/k3s/k3s.yaml || echo "$HOME/.kube/config")}"   # cluster ativo: k3s ou k8s (scripts/cluster_mode.sh)
RUN_TAG="${RUN_TAG:-}"
BASELINE="${BASELINE:-B3}"
[[ "$BASELINE" =~ ^B[0-3]$ ]] || { echo "BASELINE inválido: $BASELINE (B0..B3)" >&2; exit 64; }
[[ "$RUN_TAG" =~ ^(_[a-z0-9]+)*$ ]] || { echo "RUN_TAG inválido: $RUN_TAG (ex.: _bw50)" >&2; exit 64; }
RUN_ID="nori_${SCENARIO}_${BASELINE}${RUN_TAG}_seed${SEED}"
read -r -a EXTRA <<< "${SCENARIO_ARGS:-}"
COMMIT="$(cd "$REPO" && git rev-parse HEAD)"
say() { echo "[$(date +%H:%M:%S)] $*"; }

# xApp pronta = um único pod 1/1 Running e, no arquivo de eventos persistente (o kubectl logs é
# rotacionado), o último "start" em modo catalog seguido de "rmr_ready".
ready() {
  local pods ev
  pods=$(kubectl -n ricxapp get pods -l app.kubernetes.io/name=kpm-probe --no-headers 2>/dev/null)
  [ "$(echo "$pods" | grep -c .)" = 1 ] && echo "$pods" | grep -q " 1/1 .*Running" || return 1
  ev=$(kubectl -n ricxapp exec deploy/kpm-probe -- sh -c 'grep -E "event\": \"(start|rmr_ready)\"" /data/logs/kpm_probe_events.jsonl | tail -2' 2>/dev/null)
  echo "$ev" | head -1 | grep -q "\"rc_decision\": \"${RC_MODE:-catalog}\"" && echo "$ev" | tail -1 | grep -q '"event": "rmr_ready"'
}

if [ -e "$REPO/experiments/runs/$RUN_ID" ]; then
  say "$RUN_ID já existe no repositório: pulando (não sobrescrevo evidência)"; exit 0
fi
for i in $(seq 1 120); do ready && break; sleep 5; done
ready || { say "xApp kpm-probe não está pronta em modo ${RC_MODE:-catalog} (pod único)"; exit 3; }
# Ordem de subida da bancada (docs/04 §7.0): E2Term depois do RtMgr, rota do E2 Setup no E2Term, AppMgr só
# com xApps que têm pod e NORI livre. Sem isso a execução sai sem cadeia E2 (E2 Setup Failure ou sem rota).
if [ "${SKIP_ORDER_CHECK:-0}" != 1 ]; then
  bash "$REPO/scripts/bancada_ordem.sh" verificar || {
    say "bancada fora de ordem: rode bash scripts/bancada_ordem.sh reparar (SKIP_ORDER_CHECK=1 pula a verificação)"
    exit 5
  }
fi
kubectl -n ricxapp exec deploy/kpm-probe -- sh -c "echo $SCENARIO > /data/rdl_scenario; echo $BASELINE > /data/rdl_baseline"
XAPP_SRC_COMMIT="$(kubectl -n ricxapp exec deploy/kpm-probe -- sh -c 'grep "event\": \"start\"" /data/logs/kpm_probe_events.jsonl | tail -1' | grep -o '"src_commit": "[0-9a-f]*' | cut -d'"' -f4 || true)"
say "cenário $SCENARIO gravado na xApp; xApp com src/ de ${XAPP_SRC_COMMIT:0:7} (repositório em ${COMMIT:0:7})"
say "=== $RUN_ID: $SCENARIO na bancada NORI, baseline $BASELINE, semente $SEED (saída ao vivo) ==="
# Proveniência no manifesto (auditoria de 2026-11-13, R3): commit do repositório que conduz a execução e
# commit do src/ embutido na kpm-probe (o código que decide)
kubectl -n ricsim exec -it deploy/nori-ns3 -- env RDL_SCENARIO="$SCENARIO" RDL_BASELINE="$BASELINE" \
  RDL_REPO_GIT_SHA="$COMMIT" RDL_XAPP_SRC_COMMIT="$XAPP_SRC_COMMIT" \
  bash /scripts/run.sh nori-rc-slicing-flowmon "$RUN_ID" --seed "$SEED" -- \
  --simTime="${SIM_TIME:-40}" --ns3::E2Interface::E2Periodicity="${E2_PERIOD:-1}" --trafficRate="${TRAFFIC_RATE:-300Mb/s}" "${EXTRA[@]}" \
  | grep --line-buffered -E "Slice [01]|\[t = |\[RDL-UE\]|E2Term|SETUP|Subscription|subscription|RICcontrol|===|E2SimMod"
RC=${PIPESTATUS[0]}
if [ "$RC" = 69 ]; then   # bancada ainda se preparando (pod recriado): nada rodou, nada a coletar
  say "bancada NORI ainda não está pronta (código 69): espere o marcador READY do pod nori-ns3"; exit 69
fi
bash "$REPO/scripts/collect_nori_run.sh" "$RUN_ID" 2>&1 | grep -E "hashes|Cadeia|tshark \(|xApp:|Control:|Efeito|SST|ERRO"
sleep 15   # o E2Mgr marca o nó como desconectado e a xApp apaga a subscrição antes da próxima execução
