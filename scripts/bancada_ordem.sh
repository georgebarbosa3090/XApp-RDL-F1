#!/usr/bin/env bash
# =============================================================================
# Ordem de subida da bancada (RIC + xApps + NORI) e verificação antes de cada execução (docs/04 §7.0).
# Roda no terminal do WSL/Ubuntu, sem sudo.
#
#   bash scripts/bancada_ordem.sh verificar   # só lê; código 0 = pronta, 1 = algo fora de ordem
#   bash scripts/bancada_ordem.sh reparar     # reinicia, na ordem, só o que estiver fora de ordem
#
# Dependências que a ordem precisa respeitar (achados de 27 e 29/11, docs/17 §6.4):
#   1. DBaaS antes de tudo (estado do RNIB e das subscrições).
#   2. AppMgr antes das xApps (registro), RtMgr antes do E2Term e das xApps: o E2Term se registra no
#      E2Mgr ao subir, e o E2Mgr repassa ao RtMgr (POST /ric/v1/handles/e2t). Um RtMgr reiniciado depois
#      do E2Term não conhece o E2T e recusa a associação do nó ("E2TAddress doesn't exist"): E2 Setup
#      Failure. As xApps também devem subir depois do RtMgr (tabela de rotas limpa, docs/12 §10.6).
#   3. A tabela do RtMgr precisa chegar ao E2Term (rota 12001 E2 Setup -> E2Mgr) antes de o NORI
#      conectar; sem ela o E2Term descarta o E2 Setup (RMR_ERR_NOENDPT).
#   4. No AppMgr, só xApps com pod: xApp registrada sem pod faz o RtMgr esperar ~12 s por xApp a cada
#      distribuição de rotas, o que atrasa as rotas das subscrições além do prazo do SubMgr.
#   5. NORI por último, pronto (/workspace/READY) e sem simulação em andamento.
# =============================================================================
set -uo pipefail
export KUBECONFIG="${KUBECONFIG:-$(systemctl is-active --quiet k3s 2>/dev/null && echo /etc/rancher/k3s/k3s.yaml || echo "$HOME/.kube/config")}"   # cluster ativo: k3s ou k8s (scripts/cluster_mode.sh)
RIC=ricplt; XNS=ricxapp; SIM=ricsim
PLAT=(dbaas-server appmgr rtmgr e2mgr e2term-alpha submgr a1mediator)
say() { echo "[$(date +%H:%M:%S)] $*"; }
FALHAS=0
ok()   { echo "  OK    $*"; }
erro() { echo "  FALHA $*"; FALHAS=$((FALHAS + 1)); }

started() {  # início do contêiner atual (epoch) do primeiro pod pronto do deployment/statefulset $2 no ns $1
  local t
  t=$(kubectl -n "$1" get pods -o json 2>/dev/null | python3 -c '
import json, sys
name = sys.argv[1]
for p in json.load(sys.stdin)["items"]:
    if name in p["metadata"]["name"] and p.get("metadata", {}).get("deletionTimestamp") is None:
        for c in p["status"].get("containerStatuses") or []:
            r = c.get("state", {}).get("running")
            if r and c.get("ready"):
                print(r["startedAt"]); sys.exit()
' "$2")
  [ -n "$t" ] && date -d "$t" +%s
}
e2mgr_get() { kubectl -n $RIC exec deploy/deployment-ricplt-e2mgr -- curl -s "$1" 2>/dev/null; }
tabela_12001() {  # epoch da última tabela completa (com 12001 -> E2Mgr) empurrada pelo RtMgr na janela $1
  local t   # as atualizações parciais de subscrição não trazem a 12001; o log do RtMgr usa hora UTC sem "Z"
  t=$(kubectl -n $RIC logs deploy/deployment-ricplt-rtmgr --since="$1" 2>/dev/null \
      | grep 'mse|12001|-1|service-ricplt-e2mgr-rmr' | tail -1 | grep -o '"time":"[^"]*"' | head -1 | cut -d'"' -f4)
  [ -n "$t" ] && date -d "${t}Z" +%s
}

verificar() {
  FALHAS=0
  say "1. Plataforma do RIC pronta"
  for c in "${PLAT[@]}"; do
    if [ -n "$(started $RIC "ricplt-$c")" ]; then ok "$c"; else erro "$c sem pod pronto"; fi
  done
  local t_rt t_e2t
  t_rt=$(started $RIC ricplt-rtmgr); t_e2t=$(started $RIC ricplt-e2term-alpha)
  say "2. E2Term subiu depois do RtMgr (registro do E2T no RtMgr)"
  if [ -n "$t_rt" ] && [ -n "$t_e2t" ] && [ "$t_e2t" -ge "$t_rt" ]; then
    ok "E2Term $(date -d @"$t_e2t" +%T) >= RtMgr $(date -d @"$t_rt" +%T)"
  else
    erro "E2Term ($(date -d @"${t_e2t:-0}" +%T)) é anterior ao RtMgr ($(date -d @"${t_rt:-0}" +%T)): reinicie o E2Term"
  fi
  say "3. Rota do E2 Setup (12001 -> E2Mgr) numa tabela completa empurrada depois do início do E2Term"
  local t_last
  t_last=$(tabela_12001 30m)
  if [ -n "$t_last" ] && [ "$t_last" -ge "${t_e2t:-0}" ]; then
    ok "tabela de $(date -d @"$t_last" +%T) com 12001 -> E2Mgr"
  else
    erro "nenhuma tabela com 12001 -> E2Mgr depois do início do E2Term (espere a distribuição do RtMgr)"
  fi
  say "4. xApps: subiram depois do RtMgr; AppMgr só com xApps que têm pod"
  local reg com_pod
  reg=$(e2mgr_get http://service-ricplt-appmgr-http.$RIC:8080/ric/v1/xapps | python3 -c '
import json, sys
try:
    print(" ".join(sorted(x["name"] for x in json.load(sys.stdin) if x.get("instances"))))
except Exception:
    print("?")')
  com_pod=$(kubectl -n $XNS get deploy -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.readyReplicas}{"\n"}{end}' \
            | awk '$2>=1{print $1}' | sort | tr '\n' ' ' | sed 's/ $//')
  if [ "$reg" = "$com_pod" ]; then ok "registradas = com pod: $reg"; else erro "registradas [$reg] x com pod [$com_pod]"; fi
  for d in $com_pod; do
    local t_x; t_x=$(started $XNS "$d-")
    if [ -n "$t_x" ] && [ -n "$t_rt" ] && [ "$t_x" -lt "$t_rt" ]; then erro "$d subiu antes do RtMgr: reinicie a xApp"; fi
  done
  say "5. NORI pronto e sem simulação em andamento"
  if kubectl -n $SIM exec deploy/nori-ns3 -- test -f /workspace/READY 2>/dev/null; then ok "NORI pronto"; else erro "NORI sem /workspace/READY"; fi
  # ignora processos zumbis (<defunct>) que sobram de execuções interrompidas
  local vivos
  vivos=$(kubectl -n $SIM exec -i deploy/nori-ns3 -- sh -s 2>/dev/null <<'EOF'
ps -eo stat=,args= | awk '$1 !~ /^Z/' | grep -E "nori-rc|nori-rdl|ns3 run" | grep -v grep
EOF
)
  if [ -n "$vivos" ]; then
    erro "há simulação rodando no NORI: $(echo "$vivos" | head -1 | cut -c1-80)"
  else
    ok "nenhuma simulação rodando"
  fi
  if [ "$FALHAS" -eq 0 ]; then say "bancada em ordem"; return 0; fi
  say "$FALHAS verificação(ões) falharam"; return 1
}

espera_rota() {  # espera uma tabela com 12001 -> E2Mgr empurrada depois de $1 (epoch), até 5 min
  for _ in $(seq 1 30); do
    local t
    t=$(tabela_12001 10m)
    if [ -n "$t" ] && [ "$t" -ge "$1" ]; then
      say "tabela com 12001 -> E2Mgr distribuída às $(date -d @"$t" +%T)"; return 0
    fi
    sleep 10
  done
  say "AVISO: a tabela com 12001 não apareceu em 5 min"; return 1
}

reparar() {
  local t_rt t_e2t agora
  t_rt=$(started $RIC ricplt-rtmgr); t_e2t=$(started $RIC ricplt-e2term-alpha)
  if [ -z "$t_rt" ]; then say "RtMgr sem pod pronto: rode bash scripts/deploy_ric.sh"; return 1; fi
  if [ -z "$t_e2t" ] || [ "$t_e2t" -lt "$t_rt" ]; then
    say "E2Term anterior ao RtMgr: reiniciando o E2Term"
    agora=$(date +%s)
    kubectl -n $RIC rollout restart deploy/deployment-ricplt-e2term-alpha
    kubectl -n $RIC rollout status deploy/deployment-ricplt-e2term-alpha --timeout=300s
    espera_rota "$agora"
  fi
  local velhas=()
  for d in $(kubectl -n $XNS get deploy -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.readyReplicas}{"\n"}{end}' | awk '$2>=1{print $1}'); do
    local t_x; t_x=$(started $XNS "$d-")
    [ -n "$t_x" ] && [ "$t_x" -lt "$t_rt" ] && velhas+=("deploy/$d")
  done
  if [ "${#velhas[@]}" -gt 0 ]; then
    say "xApps anteriores ao RtMgr: reiniciando ${velhas[*]}"
    kubectl -n $XNS rollout restart "${velhas[@]}"
    for d in "${velhas[@]}"; do kubectl -n $XNS rollout status "$d" --timeout=600s; done
  fi
  verificar
}

case "${1:-}" in
  verificar) verificar ;;
  reparar) reparar ;;
  *) sed -n 2,21p "$0"; exit 64 ;;
esac
