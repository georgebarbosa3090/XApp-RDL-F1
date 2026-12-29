#!/usr/bin/env bash
# Uma execução do NORI v3.00 com o laço completo: RAN simulada (nori-nli) -> E2 -> RDL e xApps no Near-RT RIC -> rApps
# no Non-RT RIC. Cada execução parte do zero: rApps parados e políticas A1 retiradas antes, decisor e xApps novos.
# As xApps do cenário têm de estar implantadas (scripts/closed_loop/valores_ric.py).
# FILA=2: usa a segunda fila (scripts/fila_nori3.sh), com RIC, xApps, rApps e NORI próprios.
# ASSINATURAS_EXTRA: outras xApps implantadas que também assinam o KPM, fora das do cenário.
# Cenário com escala de xApps: o degrau vai no nome (S6Ex02, S6Ex04 ... S6Ex12, S6Ex20 e S6Ex30); a rede é a do S6E.json. As cargas do
# pré-registro 15 têm um degrau só: S8Bx04, S8Cx04 e S8Dx04; a do pré-registro 16 é S8Ex04.
# Uso (Ubuntu do WSL, sem sudo): bash scripts/run_nori3.sh <cenário> <braço> <semente> [prefixo] [args do nori-nli]
set -uo pipefail
[ $# -ge 3 ] || { grep -m1 "^# Uso" "$0" >&2; exit 64; }
SC="$1"; ARM="$2"; SEED="$3"; PRE="${4:-nori3}"; shift 3; [ $# -gt 0 ] && shift
BASE="${SC%x[0-9][0-9]}"                        # S6Ex04 -> S6E: arquivo da rede e cenário da RDL
REPO="$(cd "$(dirname "$0")/.." && pwd)"; cd "$REPO"
export KUBECONFIG="${KUBECONFIG:-$(systemctl is-active --quiet k3s 2>/dev/null && echo /etc/rancher/k3s/k3s.yaml || echo "$HOME/.kube/config")}"
PY="${PYTHON:-python3}"; RUN="${PRE}_${SC}_${ARM}_seed${SEED}"; OUT="experiments/runs/$RUN"
F="${FILA:-}"; [ "$F" = 1 ] && F=""
say() { echo "[$(date +%H:%M:%S)] $*"; }
no() { kubectl -n "$1" exec "deploy/$2" -- "${@:3}"; }
e2mgr() { no "ricplt$F" deployment-ricplt-e2mgr "$@"; }
[ -e "$OUT" ] && { echo "já existe: $OUT" >&2; exit 73; }
FILA="$F" NORI=nori3 REPO="$REPO" bash scripts/bancada_ordem.sh verificar >"/tmp/$RUN.ordem" 2>&1 \
  || { cat "/tmp/$RUN.ordem" >&2; echo "bancada fora de ordem: bancada_ordem.sh reparar" >&2; exit 4; }
ASSIN="$("$PY" scripts/closed_loop/valores_ric.py "$SC" assinaturas)"
COM_POD="$(kubectl -n "ricxapp$F" get deploy -l app.kubernetes.io/part-of=xapps-proponentes -o name | wc -l)"
[ "$COM_POD" = $((ASSIN - 1)) ] || { echo "$COM_POD xApps implantadas; o $SC usa $((ASSIN - 1))" >&2; exit 5; }

# N12X só coleta dados de treino: o código da RDL-N2 no pod tem de estar num ramo publicado, para ser auditável
if [ "$ARM" = N12X ]; then
  F2="$(kubectl -n "ricxapp$F" get deploy kpm-probe -o jsonpath='{.spec.template.spec.containers[0].env[?(@.name=="RDL_F2_COMMIT")].value}')"
  [ -n "$F2" ] && [ -n "$(git -C "${F2_REPO:-$REPO/../XApp-RDL-F2}" branch -r --contains "$F2" 2>/dev/null)" ] \
    || { echo "N12X recusado: commit da Fase 2 no pod (${F2:-nenhum}) não está em nenhum ramo remoto" >&2; exit 6; }
fi

say "$RUN: rApps parados, políticas A1 retiradas"
RAPPS="$(kubectl -n "nonrtric$F" get deploy -l app.kubernetes.io/part-of=rdl-rapps -o name)"
for d in $RAPPS; do kubectl -n "nonrtric$F" scale "$d" --replicas=0 >/dev/null; done
kubectl -n "nonrtric$F" wait --for=delete pod -l app.kubernetes.io/part-of=rdl-rapps --timeout=90s >/dev/null 2>&1
for s in RO GO; do
  e2mgr curl -s -o /dev/null -w "  A1-PMS: políticas de $s retiradas: HTTP %{http_code}\n" \
    -X DELETE "http://a1pms.nonrtric$F:8081/a1-policy/v2/services/$s"
done
no "ricxapp$F" kpm-probe sh -c "echo $BASE > /data/rdl_scenario; echo $ARM > /data/rdl_baseline; echo $RUN > /data/rdl_run_id"
INI="$(date -u +%Y-%m-%dT%H:%M:%S)"
for d in $RAPPS; do kubectl -n "nonrtric$F" scale "$d" --replicas=1 >/dev/null; done
for d in $RAPPS; do kubectl -n "nonrtric$F" rollout status "$d" --timeout=180s >/dev/null || exit 7; done
sleep 12                                        # as políticas chegam à RDL antes de a simulação começar
kubectl -n "ricsim$F" exec -i deploy/nori3 -- sh -c "mkdir -p /workspace/cenarios; cat > /workspace/cenarios/$BASE.json" \
  < "simulations/nori/cenarios/$BASE.json"

say "simulação ($ASSIN assinaturas por gNB)"
SRC="$(kubectl -n "ricxapp$F" get deploy kpm-probe -o jsonpath='{.spec.template.spec.containers[0].env[?(@.name=="XAPP_RDL_SRC_COMMIT")].value}')"
CLUSTER="$(kubectl get nodes -o jsonpath='{.items[0].status.nodeInfo.kubeletVersion}')"   # k3s traz "+k3s" na versão
kubectl -n "ricsim$F" exec deploy/nori3 -- env RDL_SCENARIO="$SC" RDL_BASELINE="$ARM" RDL_XAPP_SRC_COMMIT="$SRC" \
  RDL_CLUSTER="kubernetes pod, kubelet $CLUSTER" \
  RDL_REPO_GIT_SHA="$(git rev-parse HEAD)" bash /scripts/run.sh nori-nli "$RUN" --seed "$SEED" -- \
  "--arquivo=/workspace/cenarios/$BASE.json" "--assinaturas=$((ASSIN + ${ASSINATURAS_EXTRA:-0}))" "$@"
RC=$?
sleep 15                                        # a RDL fecha a execução quando os nós saem

say "evidências em $OUT"
mkdir -p experiments/runs
kubectl -n "ricsim$F" exec deploy/nori3 -- tar -C /workspace/runs -czf - "$RUN" | tar -xz -C experiments/runs
mkdir -p "$OUT/ric"; cp "/tmp/$RUN.ordem" "$OUT/ric/ordem.txt"
# registro <arquivo no pod> <destino>: o "kubectl exec" às vezes corta o fim da saída sem erro (visto em 16/12,
# nori3_S7_N12_seed9902: 114 de 124 janelas); confere o número de bytes e repete.
registro() {
  local n t
  for t in 1 2 3 4 5; do
    n="$(kubectl -n "ricxapp$F" exec deploy/kpm-probe -- sh -c "wc -c < '$1'" | tr -d '[:space:]')"
    if [ -n "$n" ]; then
      kubectl -n "ricxapp$F" exec deploy/kpm-probe -- head -c "$n" "$1" > "$2"
      [ "$(wc -c < "$2" | tr -d '[:space:]')" = "$n" ] && return 0
    fi
    say "registro $1 veio cortado (tentativa $t)"; sleep 3
  done
  return 1
}
for d in $(kubectl -n "ricxapp$F" get deploy -l app.kubernetes.io/part-of=xapps-proponentes -o jsonpath='{.items[*].metadata.name}') kpm-probe; do
  f=/data/logs/${d}_events.jsonl; [ "$d" = kpm-probe ] && f=/data/logs/kpm_probe_events.jsonl
  # só os eventos desta execução
  registro "$f" "/tmp/$RUN.registro" || { say "registro de $d incompleto"; exit 8; }
  "$PY" -c 'import json,sys
for x in sys.stdin:
    if json.loads(x)["t_utc"] >= sys.argv[1]: sys.stdout.write(x)' "$INI" < "/tmp/$RUN.registro" | gzip -9 > "$OUT/ric/${d}_events.jsonl.gz"
done
rm -f "/tmp/$RUN.registro"
for p in governance kpi "kg?full=true" rdl; do
  e2mgr curl -s "http://service-ricxapp-kpm-probe-http.ricxapp$F:8080/$p" > "$OUT/ric/${p%%\?*}.json"
done
for d in $RAPPS; do kubectl -n "nonrtric$F" logs "$d" > "$OUT/ric/${d##*/}.log"; done
e2mgr curl -s "http://a1pms.nonrtric$F:8081/a1-policy/v2/policy-instances" > "$OUT/ric/a1_politicas.json"
# mensagens do E2 que o E2Term não conseguiu ler (fila cheia, mensagem cortada): a conferência exige nenhuma
kubectl -n "ricplt$F" logs deploy/deployment-ricplt-e2term-alpha --since-time="${INI}Z" \
  | grep -E 'Decoding \(unpack\)|Read error' > "$OUT/ric/e2term_erros.log"
"$PY" scripts/closed_loop/registro_nori3.py "$OUT"    # registro por janela, para o treino da RDL-N2
"$PY" scripts/closed_loop/conferir_nori3.py "$OUT"; CF=$?
say "$RUN: simulação=$RC conferência=$CF"
[ "$RC" = 0 ] && [ "$CF" = 0 ]
