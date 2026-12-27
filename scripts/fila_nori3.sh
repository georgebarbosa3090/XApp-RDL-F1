#!/usr/bin/env bash
# Segunda fila do laço completo no NORI v3.00: copia o RIC, o Non-RT RIC, as xApps e o NORI implantados para namespaces
# próprios (sufixo da fila: ricplt2, ricxapp2, nonrtric2, ricsim2). Cada fila tem DBaaS, rotas, E2Term e volumes
# próprios, e nenhuma porta é publicada no nó: as portas iguais não se cruzam. Os nomes dos serviços não mudam, só o
# namespace; os endereços das configurações são trocados junto.
#
#   bash scripts/fila_nori3.sh plataforma [2]   # uma vez: RIC, A1-PMS e NORI (copia a compilação da fila 1)
#   bash scripts/fila_nori3.sh apps [2]         # a cada cenário: kpm-probe, xApps e rApps como estão na fila 1
#   bash scripts/fila_nori3.sh nori [2]         # NORI da fila igual ao da fila 1 (imagem e roteiros); mantém as execuções
#   bash scripts/fila_nori3.sh conferir [2]     # nenhum endereço de uma fila aparece na outra
# Depois: FILA=2 bash scripts/run_nori3.sh <cenário> <braço> <semente> <prefixo>
# Pré-requisito: fila 1 em ordem (bancada_ordem.sh verificar). Não copia o Neo4j nem o TS original.
set -euo pipefail
CMD="${1:-}"; F="${2:-2}"; REPO="$(cd "$(dirname "$0")/.." && pwd)"
[[ "$F" =~ ^[0-9]+$ ]] || { echo "fila inválida: $F" >&2; exit 64; }
export KUBECONFIG="${KUBECONFIG:-$(systemctl is-active --quiet k3s 2>/dev/null && echo /etc/rancher/k3s/k3s.yaml || echo "$HOME/.kube/config")}"
say() { echo "[$(date +%H:%M:%S)] $*"; }

copia() {  # copia <namespace> <tipos> [regex de nomes a deixar de fora]
  kubectl -n "$1" get "$2" -o json | python3 -c '
import json, re, sys
ns, fila, fora = sys.argv[1], sys.argv[2], sys.argv[3]
ALVO = re.compile(r"\.(ricplt|ricxapp|nonrtric|ricsim)(?![\w-])")
itens = []
for o in json.load(sys.stdin)["items"]:
    m = o["metadata"]; nome = m["name"]
    if nome == "kube-root-ca.crt" or o.get("type", "").startswith("helm.sh/") or (o["kind"] == "ServiceAccount" and nome == "default"):
        continue
    if fora and re.search(fora, nome):
        continue
    if o["kind"] == "PersistentVolumeClaim" and nome.startswith("data-statefulset"):
        continue                                   # criado pelo StatefulSet
    o.pop("status", None)
    ann = {k: v for k, v in (m.get("annotations") or {}).items() if not re.search(r"kubernetes\.io/|helm\.sh/", k)}
    o["metadata"] = {"name": nome, "namespace": ns + fila, "labels": m.get("labels") or {}, "annotations": ann}
    s = o.get("spec", {})
    if o["kind"] == "Service":
        if s.get("clusterIP") != "None":
            s.pop("clusterIP", None)
        for k in ("clusterIPs", "externalTrafficPolicy", "healthCheckNodePort"):
            s.pop(k, None)
        s["type"] = "ClusterIP"                    # nenhuma porta no nó
        for p in s["ports"]:
            p.pop("nodePort", None)
    elif o["kind"] == "PersistentVolumeClaim":
        if s.get("storageClassName") == "local-storage":
            s["volumeName"] = s["volumeName"] + "-fila" + fila
        else:
            s.pop("volumeName", None)
    elif o["kind"] == "Deployment":
        for c in s["template"]["spec"]["containers"]:
            req = c.get("resources", {}).get("requests")
            if nome == "nori3" and req:
                req["cpu"] = "500m"                # só a reserva do escalonador; sem limite de CPU
            if nome == "deployment-ricplt-rtmgr":  # o AppMgr fixa ".ricxapp" no binário; o RtMgr troca o namespace
                c["env"] = [e for e in c.get("env", []) if e["name"] != "XAPP_NS"] + [{"name": "XAPP_NS", "value": "ricxapp" + fila}]
    if o["kind"] == "Secret":
        o.pop("managedFields", None)
        itens.append(o)
        continue
    t = ALVO.sub(lambda x: x.group(0) + fila, json.dumps(o, ensure_ascii=False))
    itens.append(json.loads(t))
json.dump({"apiVersion": "v1", "kind": "List", "items": itens}, sys.stdout)' "$1" "$F" "${3:-}" \
    | kubectl apply --server-side --force-conflicts -f - | sed 's/^/  /'
}

espera() {  # espera <namespace> <deploy...>
  local n="$1"; shift
  for d in "$@"; do kubectl -n "$n" rollout status "$d" --timeout=900s | tail -1; done
}

case "$CMD" in
plataforma)
  for n in ricplt ricxapp nonrtric ricsim; do
    kubectl create ns "$n$F" --dry-run=client -o yaml | kubectl apply -f - >/dev/null
  done
  say "volume do E2Term"
  kubectl get pv pv-ricplt-e2term-alpha -o json | python3 -c '
import json, sys
o, f = json.load(sys.stdin), sys.argv[1]
s = o["spec"]; s.pop("claimRef", None)
s["hostPath"] = {"path": s["hostPath"]["path"] + "-fila" + f, "type": "DirectoryOrCreate"}
json.dump({"apiVersion": "v1", "kind": "PersistentVolume", "metadata": {"name": o["metadata"]["name"] + "-fila" + f},
           "spec": s}, sys.stdout)' "$F" | kubectl apply -f -
  say "RIC, na ordem de subida"
  copia ricplt sa,secret,cm,svc,pvc
  P="ricplt$F"
  copia ricplt sts
  kubectl -n "$P" rollout status sts/statefulset-ricplt-dbaas-server --timeout=600s | tail -1
  SEMPRE='kg-neo4j|^ricplt-recipe$'
  todos="appmgr rtmgr e2mgr submgr a1mediator e2term-alpha"
  for c in $todos; do
    say "$c"
    fora="$(for o in $todos; do [ "$o" = "$c" ] || printf '%s|' "deployment-ricplt-$o\$"; done)$SEMPRE"
    copia ricplt deploy "$fora"
    # o RtMgr só fica pronto depois do SubMgr: espera-se por ele junto com o SubMgr
    case "$c" in rtmgr|e2mgr) ;; submgr) espera "$P" deploy/deployment-ricplt-rtmgr deploy/deployment-ricplt-e2mgr deploy/deployment-ricplt-submgr ;;
      *) espera "$P" "deploy/deployment-ricplt-$c" ;; esac
  done
  say "tipos A1 e A1-PMS"
  IP="$(kubectl -n "$P" get svc service-ricplt-a1mediator-http -o jsonpath='{.spec.clusterIP}')"
  "${PYTHON:-python3}" "$REPO/scripts/a1/register_policy_types.py" --a1-url "http://$IP:10000" | tail -5
  copia nonrtric cm,svc,deploy 'kg-neo4j|rapp'
  espera "nonrtric$F" deploy/a1pms
  say "NORI: copia o volume da fila 1 (fontes e compilação, sem as execuções)"
  kubectl -n ricsim exec deploy/nori3 -- sh -c '! pgrep -f "[n]ori-nli-optimized" >/dev/null' \
    || { echo "há simulação na fila 1: espere terminar" >&2; exit 6; }
  copia ricsim cm,pvc nori-ns3
  IMG="$(kubectl -n ricsim get deploy nori3 -o jsonpath='{.spec.template.spec.containers[0].image}')"
  kubectl -n "ricsim$F" run semente --image="$IMG" --restart=Never --overrides='{"spec":{"containers":[{"name":"semente","image":"'"$IMG"'","command":["sleep","7200"],"volumeMounts":[{"name":"w","mountPath":"/workspace"}]}],"volumes":[{"name":"w","persistentVolumeClaim":{"claimName":"nori3-workspace"}}]}}'
  kubectl -n "ricsim$F" wait --for=condition=Ready pod/semente --timeout=600s
  kubectl -n ricsim exec deploy/nori3 -- tar -C /workspace --exclude=./runs --exclude=./READY -cf - . \
    | kubectl -n "ricsim$F" exec -i semente -- tar -C /workspace -xpf -
  kubectl -n "ricsim$F" delete pod semente --wait=true
  copia ricsim deploy nori-ns3
  say "plataforma da fila $F criada; o NORI confere a compilação ao subir"
  ;;
apps)
  copia ricxapp cm,svc,pvc 'ts-original|ts-adqp'
  copia ricxapp deploy '^xapp-|ts-original|ts-adqp'
  espera "ricxapp$F" deploy/kpm-probe              # cria o ambiente Python que as xApps usam
  # as xApps de um cenário anterior que não estão mais na fila 1 saem da fila
  tem="$(kubectl -n ricxapp get deploy -l app.kubernetes.io/part-of=xapps-proponentes -o name)"
  for d in $(kubectl -n "ricxapp$F" get deploy -l app.kubernetes.io/part-of=xapps-proponentes -o name); do
    grep -qx "$d" <<<"$tem" || { n="${d##*/}"; kubectl -n "ricxapp$F" delete "$d" "svc/service-ricxapp-$n-http" "svc/service-ricxapp-$n-rmr"; }
  done
  copia ricxapp deploy '^kpm-probe$|ts-original|ts-adqp'
  for d in $tem; do espera "ricxapp$F" "$d"; done
  copia nonrtric cm,pvc,deploy 'kg-neo4j|a1pms'
  for d in $(kubectl -n "nonrtric$F" get deploy -l app.kubernetes.io/part-of=rdl-rapps -o name); do espera "nonrtric$F" "$d"; done
  say "xApps e rApps da fila $F prontas"
  ;;
nori)
  for n in ricsim "ricsim$F"; do
    kubectl -n "$n" exec deploy/nori3 -- sh -c '! pgrep -f "[n]ori-nli" >/dev/null' \
      || { echo "há simulação em $n: espere terminar" >&2; exit 6; }
  done
  copia ricsim cm nori-ns3
  copia ricsim deploy nori-ns3
  espera "ricsim$F" deploy/nori3
  ;;
conferir)
  ruim=0
  for n in ricplt ricxapp nonrtric ricsim; do
    # na fila F não pode haver endereço sem o sufixo; na fila 1, nenhum com o sufixo
    if kubectl -n "$n$F" get cm,deploy,sts,svc -o json | grep -nE '\.(ricplt|ricxapp|nonrtric|ricsim)([^A-Za-z0-9_-]|$)' | head -3 | cut -c1-200 | grep .; then
      echo "  FALHA $n$F aponta para a fila 1"; ruim=1; else echo "  OK    $n$F só usa endereços da fila $F"; fi
    if kubectl -n "$n" get cm,deploy,sts,svc -o json | grep -E "\.(ricplt|ricxapp|nonrtric|ricsim)$F([^A-Za-z0-9_-]|\$)" >/dev/null; then
      echo "  FALHA $n aponta para a fila $F"; ruim=1; else echo "  OK    $n só usa endereços da fila 1"; fi
    kubectl -n "$n$F" get svc -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.spec.ports[*].nodePort}{"\n"}{end}' \
      | awk -v n="$n$F" 'NF>1{print "  FALHA " n ": porta no nó em " $0; r=1} END{exit r}' || ruim=1
  done
  # rotas que o RtMgr de cada fila distribui
  for par in "ricplt:2" "ricplt$F:1"; do
    n="${par%%:*}"; outro="$([ "$n" = ricplt ] && echo "ric(plt|xapp)$F:" || echo "\.ric(plt|xapp):")"
    seu="\.ricxapp${n#ricplt}:[0-9]"
    # grep lê tudo: com "grep -q" e pipefail, achar a rota errada encerrava o kubectl e a falha saía como OK
    # a tabela em vigor vem do próprio RtMgr; o registro só mostra as rotas quando alguma xApp as pede,
    # e numa execução longa a fila 1 passou mais de 15 min sem pedido, o que dava falha sem haver mistura
    rotas="$(kubectl -n "$n" exec deploy/deployment-ricplt-rtmgr -- curl -s --max-time 20 localhost:3800/ric/v1/getdebuginfo
             kubectl -n "$n" logs deploy/deployment-ricplt-rtmgr --since=15m)"
    if grep -E "$outro[0-9]" <<<"$rotas" >/dev/null; then
      echo "  FALHA rotas do $n citam a outra fila"; ruim=1
    elif ! grep -E "$seu" <<<"$rotas" >/dev/null; then
      echo "  FALHA rotas do $n sem nenhuma xApp da própria fila"; ruim=1
    else echo "  OK    rotas do $n só da própria fila"; fi
  done
  exit $ruim
  ;;
*) grep -E '^#   bash' "$0" >&2; exit 64 ;;
esac
