#!/usr/bin/env bash
# =============================================================================
# Ordem de subida da bancada (RIC + xApps + NORI) e verificação antes de cada execução (docs/04 §7.0; à mão: Parte D).
# Roda no terminal do WSL/Ubuntu, sem sudo.
#
#   bash scripts/bancada_ordem.sh verificar   # só lê; código 0 = pronta, 1 = algo fora de ordem
#   bash scripts/bancada_ordem.sh reparar     # reinicia, na ordem, só o que estiver fora de ordem
#   bash scripts/bancada_ordem.sh recriar     # recria RtMgr, E2Term e xApps, nessa ordem, e confere o resto
#   bash scripts/bancada_ordem.sh recriar-rmr # recria todos os que falam RMR, na ordem (docs/07 §B.3.2)
#
# RAN=externa: rádio real ou simulador fora do cluster. No lugar do pod do NORI (passo 5), confere se há nó E2 conectado.
#
# Dependências que a ordem precisa respeitar (achados de 27 e 29/11, docs/01 §B.6.4):
#   1. DBaaS antes de tudo (estado do RNIB e das subscrições).
#   2. AppMgr antes das xApps (registro), RtMgr antes do E2Term e das xApps: o E2Term se registra no
#      E2Mgr ao subir, e o E2Mgr repassa ao RtMgr (POST /ric/v1/handles/e2t). Um RtMgr reiniciado depois
#      do E2Term não conhece o E2T e recusa a associação do nó ("E2TAddress doesn't exist"): E2 Setup
#      Failure. As xApps também devem subir depois do RtMgr (tabela de rotas limpa, docs/08 §10.6).
#   2b. O E2Mgr precisa ter a instância do E2Term registrada (/v1/e2t/list não vazio, achado 49); se a
#      perder, ignora o E2 Setup sem log de erro no E2Term (visto de novo em 3/12, execuções 9702-9704).
#   3. A tabela do RtMgr precisa chegar ao E2Term (rota 12001 E2 Setup -> E2Mgr) antes de o NORI
#      conectar; sem ela o E2Term descarta o E2 Setup (RMR_ERR_NOENDPT).
#   3c. Enviar não é aceitar: o E2Term grava em router.txt.stash a tabela que aceitou. Sem ela, usa a tabela inicial
#      da imagem, que não tem a 12001 nem a 1102 (resposta ao keep-alive do E2Mgr); seis minutos depois, o E2Mgr o
#      apaga da lista (achado 105, 17/12). Se recriar o E2Term não resolver, o defeito está no RtMgr.
#   3d. O RtMgr precisa receber a confirmação de cada destino ("Route Update Status: OK"). Sem ela, uma xApp pode ficar
#      sem a rota do KPM de uma célula, e a falha só aparece no meio da execução (achados 109 e 112, docs/07 §B.3.2).
#   4. No AppMgr, só xApps com pod: xApp registrada sem pod faz o RtMgr esperar ~12 s por xApp a cada
#      distribuição de rotas, o que atrasa as rotas das subscrições além do prazo do SubMgr.
#   5. NORI por último, pronto (/workspace/READY) e sem simulação em andamento.
#   6. Laço Non-RT (se o A1-PMS estiver implantado): os tipos de política A1 da RDL, do GreenRAN e do TS
#      (20008) no A1 Mediator, o ric1 AVAILABLE no A1-PMS e os rApps prontos. Os tipos ficam no SDL (DBaaS,
#      sem persistência): um reinício do DBaaS os apaga, o A1 Mediator responde 503 ao A1-PMS, o ric1 fica
#      UNAVAILABLE e os rApps recebem 423 (visto em 3/12, docs/07, achado 82).
# =============================================================================
set -uo pipefail
export KUBECONFIG="${KUBECONFIG:-$(systemctl is-active --quiet k3s 2>/dev/null && echo /etc/rancher/k3s/k3s.yaml || echo "$HOME/.kube/config")}"   # cluster ativo: k3s ou k8s (scripts/cluster_mode.sh)
F="${FILA:-}"; [ "$F" = 1 ] && F=""      # FILA=2: segunda fila (scripts/fila_nori3.sh)
RIC="ricplt$F"; XNS="ricxapp$F"; SIM="ricsim$F"; NORI="${NORI:-nori-ns3}"   # bancada conferida (NORI=nori3 para a v3.00)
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

rtmgr_log_desde() {  # epoch da primeira linha que o log do RtMgr ainda guarda (o kubelet o rotaciona em 10 MB); 0 sem log
  local t
  t=$(kubectl -n $RIC logs deploy/deployment-ricplt-rtmgr 2>/dev/null | head -200 | grep -o '"time":"[^"]*"' | head -1 | cut -d'"' -f4)
  if [ -n "$t" ]; then date -d "${t}Z" +%s; else echo 0; fi
}

e2t_anterior_ao_e2mgr() {  # o E2Mgr reiniciou depois do E2Term: o RMR do E2Term fica preso à ligação antiga, e o
  # E2 Setup das gNBs não chega ao E2Mgr, embora ele liste a instância lida do SDL (docs/07, achado 99)
  local a b; a=$(started $RIC ricplt-e2mgr); b=$(started $RIC ricplt-e2term-alpha)
  [ -n "$a" ] && [ -n "$b" ] && [ "$a" -gt "$b" ]
}

e2t_registrado() {  # o E2Mgr tem ao menos uma instância de E2T (achado 49: a lista esvazia e o E2 Setup
  # fica sem resposta; o keep-alive 1101 do E2Mgr para o E2Term depende da rota que o RtMgr monta a partir
  # dessa mesma lista, e sem ela o E2Mgr dá o E2Term por morto)
  e2mgr_get http://localhost:3800/v1/e2t/list | python3 -c '
import json, sys
try:
    sys.exit(0 if json.load(sys.stdin) else 1)
except Exception:
    sys.exit(1)'
}

A1_URL=http://service-ricplt-a1mediator-http.$RIC:10000
NRT="nonrtric$F"
REPO="${REPO:-$(cd "$(dirname "$0")/.." 2>/dev/null && pwd)}"
nonrt_implantado() { kubectl -n $NRT get deploy a1pms >/dev/null 2>&1; }
a1_tipos_esperados() {  # tipos da RDL e do GreenRAN (src/interfaces/a1_rmr.py) e 20008 se o pod AD/QP do TS existe
  local t="20000 20001 20002 21000 21001"
  kubectl -n $XNS get deploy xapp-ts-adqp >/dev/null 2>&1 && t="$t 20008"
  echo "$t"
}
a1_tipos_faltando() {  # imprime os tipos esperados que o A1 Mediator não tem
  e2mgr_get "$A1_URL/A1-P/v2/policytypes" | python3 -c '
import json, sys
try:
    tem = {str(t) for t in json.load(sys.stdin)}
except Exception:
    tem = set()
print(" ".join(t for t in sys.argv[1:] if t not in tem))' $(a1_tipos_esperados)
}
a1pms_ric_estado() { e2mgr_get http://a1pms.$NRT:8081/a1-policy/v2/rics | python3 -c '
import json, sys
try:
    print(" ".join("%s=%s" % (r["ric_id"], r["state"]) for r in json.load(sys.stdin)["rics"]) or "nenhum")
except Exception:
    print("inacessível")'; }
rapps_sem_pod() {  # rApps (rótulo part-of=rdl-rapps) sem réplica pronta (CrashLoopBackOff, por exemplo)
  kubectl -n $NRT get deploy -l app.kubernetes.io/part-of=rdl-rapps \
    -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.readyReplicas}{"\n"}{end}' 2>/dev/null | awk '$2<1{print $1}'
}

e2term_rmr_pronto() {  # o E2Term atual já recebeu mensagem RMR de outro componente ("stop sending
  # E2_TERM_INIT") e, depois disso, não registrou "GOT No messages" nem RMR_ERR_NOENDPT para o 12001. Antes
  # disso ele aceita o SCTP do NORI mas descarta o E2 Setup (visto em 3/12, nori_S8_B3_p5e_seed9705: conexão
  # às 13:10:03, RMR pronto só às 13:10:35). O /v1/e2t/list sozinho não basta: o endereço é o IP do serviço,
  # que continua registrado no RNIB depois de o E2Term reiniciar. O kubelet descarta o começo do log (10 MB): se a
  # primeira linha guardada é de mais de 2 min depois do início do E2Term, a ausência do aviso não é falha.
  # A hora vem do kubelet (--timestamps): depois de uma troca do arquivo, o log pode ter só linhas "RMR [INFO]".
  kubectl -n $RIC logs --timestamps deploy/deployment-ricplt-e2term-alpha 2>/dev/null | python3 -c '
import sys
from datetime import datetime
ok, inicio, primeira = False, int(sys.argv[1]), True
for linha in sys.stdin:
    if primeira:
        hora = linha.split(" ", 1)[0].replace("Z", "+00:00")
        ok, primeira = datetime.fromisoformat(hora[:19] + hora[-6:]).timestamp() > inicio + 120, False
    if "RMR [INFO]" in linha:
        continue
    if "stop sending E2_TERM_INIT" in linha:
        ok = True
    elif "GOT No messages from any xApp" in linha or ("RMR_ERR_NOENDPT" in linha and "12001" in linha):
        ok = False
sys.exit(0 if ok else 1)' "$(started $RIC ricplt-e2term-alpha || echo 9999999999)"
}

e2term_tabela_aceita() {  # o E2Term aceitou uma tabela do RtMgr com as rotas para o E2Mgr há menos de 5 min (o RtMgr
  # reenvia a cada 65 s, e cada envio aceito regrava o arquivo)
  kubectl -n $RIC exec deploy/deployment-ricplt-e2term-alpha -- sh -c '
    f="${RMR_SEED_RT:-router.txt}.stash"
    [ -f "$f" ] && grep -q "mse|12001|-1|service-ricplt-e2mgr" "$f" && grep -q "mse|1102|-1|service-ricplt-e2mgr" "$f" &&
      [ $(($(date +%s) - $(stat -c %Y "$f"))) -lt 300 ]' 2>/dev/null
}

rotas_sem_confirmacao() {  # destinos RMR sem "Route Update Status: OK" na última distribuição (o RtMgr reenvia a cada 60 s).
  # Espera também um destino por xApp com pod. Log vazio é reprovação, não aprovação.
  kubectl -n $RIC logs deploy/deployment-ricplt-rtmgr --since=150s 2>/dev/null | python3 -c '
import re, sys
ultimo = {}
for linha in sys.stdin:
    m = re.search(r"Update Routes to Endpoint: (\S+) (\w+)", linha)
    if m:
        ultimo[m.group(1)] = m.group(2) == "successful" and "Route Update Status: OK" in linha
faltam = [d for d, ok in ultimo.items() if not ok]
faltam += [x for x in sys.argv[1:] if not any("-" + x + "-rmr." in d for d in ultimo)]
print(" ".join(faltam) if ultimo else "nenhuma confirmação em 150 s")' "$@"
}

nos_e2_conectados() {  # quantos nós E2 (gNB) o E2Mgr dá como conectados
  e2mgr_get http://localhost:3800/v1/nodeb/states | python3 -c '
import json, sys
try:
    print(sum(n.get("connectionStatus") == "CONNECTED" for n in json.load(sys.stdin)))
except Exception:
    print(0)'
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
  say "2b. Instância do E2Term registrada no E2Mgr (achado 49)"
  if e2t_registrado; then
    ok "E2Mgr conhece o E2Term: $(e2mgr_get http://localhost:3800/v1/e2t/list | head -c 160)"
  else
    erro "E2Mgr sem instância de E2T (/v1/e2t/list vazio): o E2 Setup do NORI fica sem resposta; reinicie o E2Term"
  fi
  say "2c. E2Term subiu depois do E2Mgr (achado 99)"
  if e2t_anterior_ao_e2mgr; then
    erro "E2Mgr reiniciou às $(date -d @"$(started $RIC ricplt-e2mgr)" +%T), depois do E2Term: o E2 Setup não chega a ele; reinicie o E2Term"
  else
    ok "E2Mgr não reiniciou depois do E2Term"
  fi
  say "3. Rota do E2 Setup (12001 -> E2Mgr) numa tabela completa empurrada depois do início do E2Term"
  local t_last
  t_last=$(tabela_12001 30m); [ -n "$t_last" ] || t_last=$(tabela_12001 48h)
  if [ -n "$t_last" ] && [ "$t_last" -ge "${t_e2t:-0}" ]; then
    ok "tabela de $(date -d @"$t_last" +%T) com 12001 -> E2Mgr"
  elif [ -n "$t_e2t" ] && [ "$(rtmgr_log_desde)" -gt "$t_e2t" ] && e2term_rmr_pronto; then
    ok "o log do RtMgr já descartou o início do E2Term, que está com RMR pronto"
  else
    erro "nenhuma tabela com 12001 -> E2Mgr depois do início do E2Term (espere a distribuição do RtMgr)"
  fi
  say "3b. E2Term com RMR pronto (recebeu do E2Mgr e não perdeu a rota do E2 Setup depois)"
  if e2term_rmr_pronto; then
    ok "E2Term parou o E2_TERM_INIT e não registrou falha de RMR depois"
  else
    erro "E2Term ainda sem RMR pronto (sem 'stop sending E2_TERM_INIT' ou com RMR_ERR_NOENDPT 12001 depois): espere ou reinicie o E2Term"
  fi
  say "3c. Tabela de rotas aceita pelo E2Term (achado 105)"
  if e2term_tabela_aceita; then
    ok "E2Term com as rotas 12001 e 1102 para o E2Mgr"
  else
    erro "E2Term sem a tabela do RtMgr: o E2 Setup e o keep-alive se perdem; use reparar, que recria o RtMgr se preciso"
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
  say "4b. Rotas confirmadas por todos os destinos RMR (achados 109 e 112)"
  local sem_ok; sem_ok=$(rotas_sem_confirmacao $com_pod)
  if [ -z "$sem_ok" ]; then ok "RtMgr com a confirmação de todos os destinos"
  else erro "RtMgr sem confirmação de: $sem_ok (espere 2 min; se continuar, use recriar-rmr)"; fi
  if [ "${RAN:-nori}" = externa ]; then verifica_ran_externa; else verifica_nori; fi
  verifica_nonrt
  if [ "$FALHAS" -eq 0 ]; then say "bancada em ordem"; return 0; fi
  say "$FALHAS verificação(ões) falharam"; return 1
}

verifica_ran_externa() {
  local n; n=$(nos_e2_conectados)
  say "5. RAN externa: nó E2 conectado ao E2Term"
  if [ "${n:-0}" -ge 1 ]; then ok "$n nó(s) E2 em CONNECTED"
  else erro "nenhum nó E2 conectado: ligue o agente E2 da RAN agora, com os passos 1 a 4 em ordem"; fi
}

verifica_nori() {
  say "5. NORI pronto e sem simulação em andamento"
  if kubectl -n $SIM exec "deploy/$NORI" -- test -f /workspace/READY 2>/dev/null; then ok "NORI pronto"; else erro "NORI sem /workspace/READY"; fi
  # o e2sim de origem reserva 8192 B para a Indication e corta o envio em 10000 B: um KPM com muitos UEs (20 no S1)
  # corrompe a memória e derruba a simulação na primeira janela. O entrypoint do chart corrige; aqui se confere.
  if kubectl -n $SIM exec -i "deploy/$NORI" -- sh -s 2>/dev/null <<'EOF'
cd /workspace/src/e2-interface/e2sim/src || exit 1
grep -Eq '^#define MAX_SCTP_BUFFER +262144$' DEF/e2sim_defs.h &&
  grep -q 'RICindicationMessage.buf = (uint8_t\*)calloc(1, message_length);' encoding/encode_e2apv1.cpp &&
  grep -q 'sstat_rwnd >= 60000' /workspace/ns-3-dev/contrib/nori/model/e2sim-mod.h &&
  ls /workspace/.stamp-e2sim-*-ind >/dev/null
EOF
  then ok "limites de mensagem do e2sim corrigidos e envio do NORI com controle de fluxo"
  else erro "e2sim sem a correção dos limites de 8192 e 10000 bytes, ou NORI sem o controle de fluxo: atualize o chart nori-ns3 e recrie o pod do NORI"; fi
  # ignora processos zumbis (<defunct>) que sobram de execuções interrompidas
  local vivos
  vivos=$(kubectl -n $SIM exec -i "deploy/$NORI" -- sh -s 2>/dev/null <<'EOF'
ps -eo stat=,args= | awk '$1 !~ /^Z/' | grep -E "nori-rc|nori-rdl|nori-nli|ns3 run" | grep -v grep
EOF
)
  if [ -n "$vivos" ]; then
    erro "há simulação rodando no NORI: $(echo "$vivos" | head -1 | cut -c1-80)"
  else
    ok "nenhuma simulação rodando"
  fi
}

verifica_nonrt() {
  say "6. Laço Non-RT: tipos A1 no A1 Mediator, ric1 no A1-PMS e rApps"
  if nonrt_implantado; then
    local falta estado parados
    falta=$(a1_tipos_faltando)
    if [ -z "$falta" ]; then ok "A1 Mediator com os tipos $(a1_tipos_esperados)"
    else erro "A1 Mediator sem os tipos [$falta] (DBaaS reiniciado?): o A1-PMS recebe 503 e marca o RIC UNAVAILABLE"; fi
    estado=$(a1pms_ric_estado)
    if echo "$estado" | grep -q '=AVAILABLE'; then ok "A1-PMS: $estado"; else erro "A1-PMS: $estado"; fi
    parados=$(rapps_sem_pod | tr '\n' ' ')
    if [ -z "$parados" ]; then ok "rApps prontos"; else erro "rApps sem pod pronto: $parados"; fi
  else
    ok "A1-PMS não implantado (sem laço Non-RT nesta bancada)"
  fi
}

recria() {  # recria <deployment>: escala 0 e 1. Com o pod antigo vivo, o novo pode cair com "Failed to init inotify
  # (inotify_init1) Too many open files" (fs.inotify.max_user_instances=128 do WSL).
  kubectl -n $RIC scale "deploy/deployment-ricplt-$1" --replicas=0
  kubectl -n $RIC wait --for=delete pod -l "app=ricplt-$1" --timeout=120s || true
  kubectl -n $RIC scale "deploy/deployment-ricplt-$1" --replicas=1
  kubectl -n $RIC rollout status "deploy/deployment-ricplt-$1" --timeout=300s
}

recria_e2term() {
  local agora; agora=$(date +%s)
  recria e2term-alpha
  espera_rota "$agora"
  for _ in $(seq 1 18); do e2t_registrado && break; sleep 10; done
  e2t_registrado && say "E2Term registrado no E2Mgr" || say "AVISO: E2Mgr ainda sem instância de E2T"
  espera_tabela
}

espera_tabela() {  # até 4 min para o E2Term aceitar a tabela do RtMgr (medido: até 2,5 min depois de recriado)
  for _ in $(seq 1 24); do
    if e2term_tabela_aceita; then say "E2Term aceitou a tabela do RtMgr"; return 0; fi
    sleep 10
  done
  say "AVISO: o E2Term não aceitou a tabela do RtMgr em 4 min"; return 1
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

repara_nonrt() {  # recria os tipos A1 que o DBaaS perdeu, espera o A1-PMS e reinicia os rApps parados
  local falta
  falta=$(a1_tipos_faltando)
  if [ -n "$falta" ]; then
    say "A1 Mediator sem os tipos [$falta]: registrando"
    local py="${PYTHON:-python3}" defs
    defs=$(cd "$REPO" && "$py" scripts/a1/register_policy_types.py --dry-run) || { say "AVISO: sem as definições A1 ($REPO)"; defs="[]"; }
    echo "$defs" | python3 -c '
import json, sys
for d in json.load(sys.stdin):
    if str(d["policy_type_id"]) in sys.argv[1:]:
        print(d["policy_type_id"], json.dumps(d, ensure_ascii=False))' $falta | while read -r id def; do
      echo "$def" | kubectl -n $RIC exec -i deploy/deployment-ricplt-e2mgr -- \
        curl -s -o /dev/null -w "  PUT $id: HTTP %{http_code}\n" -X PUT -H 'Content-Type: application/json' \
        --data-binary @- "$A1_URL/A1-P/v2/policytypes/$id"
    done
    if echo " $falta " | grep -q ' 20008 '; then  # o pod AD/QP registra o 20008 ao subir (ts_adqp.py)
      say "reiniciando o pod AD/QP do TS para registrar o tipo 20008"
      kubectl -n $XNS rollout restart deploy/xapp-ts-adqp
      kubectl -n $XNS rollout status deploy/xapp-ts-adqp --timeout=300s
    fi
  fi
  say "esperando o A1-PMS sincronizar o ric1 (até 3 min)"
  for _ in $(seq 1 18); do a1pms_ric_estado | grep -q '=AVAILABLE' && break; sleep 10; done
  say "A1-PMS: $(a1pms_ric_estado)"
  local parados
  parados=$(rapps_sem_pod)
  if [ -n "$parados" ]; then
    say "reiniciando os rApps parados: $(echo $parados)"
    # um rApp em zero réplicas é de execução interrompida no meio (run_nori3.sh)
    for d in $parados; do kubectl -n $NRT scale "deploy/$d" --replicas=1; kubectl -n $NRT rollout restart "deploy/$d"; done
    for d in $parados; do kubectl -n $NRT rollout status "deploy/$d" --timeout=300s; done
  fi
}

reparar() {
  local t_rt t_e2t
  t_rt=$(started $RIC ricplt-rtmgr); t_e2t=$(started $RIC ricplt-e2term-alpha)
  if [ -z "$t_rt" ]; then say "RtMgr sem pod pronto: rode bash scripts/deploy_ric.sh"; return 1; fi
  if [ -z "$t_e2t" ] || [ "$t_e2t" -lt "$t_rt" ] || e2t_anterior_ao_e2mgr || ! e2t_registrado; then
    say "E2Term anterior ao RtMgr ou ao E2Mgr, ou sem registro no E2Mgr: recriando o E2Term"
    recria_e2term
  fi
  if ! e2term_tabela_aceita && ! espera_tabela; then
    say "recriar o E2Term não bastou: recriando o RtMgr e, depois dele, o E2Term (achado 105)"
    recria rtmgr; recria_e2term
    t_rt=$(started $RIC ricplt-rtmgr)
  fi
  if ! e2term_rmr_pronto; then
    say "esperando o RMR do E2Term ficar pronto (até 3 min)"
    for _ in $(seq 1 18); do e2term_rmr_pronto && break; sleep 10; done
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
  if nonrt_implantado; then repara_nonrt; fi
  verificar
}

case "${1:-}" in
  verificar) verificar ;;
  reparar) reparar ;;
  recriar) say "recriando o RtMgr"; recria rtmgr; reparar ;;   # o E2Term e as xApps ficam anteriores a ele e são refeitos
  recriar-rmr) for c in rtmgr submgr a1mediator e2mgr; do say "recriando $c"; recria "$c"; done; reparar ;;
  *) sed -n 2,30p "$0"; exit 64 ;;
esac
