#!/usr/bin/env bash
# Campanha do pré-registro 18 (docs/preregistros/18_correcoes_rdl_n1.md): B2, B3 e B3TR no NORI v3.00, na fila 1.
# Implanta a RDL e as xApps uma vez por cenário; em cada semente, os três braços rodam em rodízio, sem outra implantação.
# Execução inválida ou interrompida vai para experiments/runs_failed e é repetida uma vez, com a mesma semente.
# Bancada que não fica em ordem para a campanha: a simulação não começou, e não conta como tentativa.
# Uso (Ubuntu do WSL): bash scripts/campanha_pr18.sh <validar|comparar|listar> ["<cenários>"]
#   validar: semente 18400, fora da comparação; comparar: as 135 execuções; listar: só mostra a ordem delas
# Registro: experiments/campanhas_nori3/pr18/ (rodar de novo retoma de onde parou)
set -uo pipefail
MODO="${1:-}"; [[ "$MODO" =~ ^(validar|comparar|listar)$ ]] || { grep -m1 '^# Uso' "$0" >&2; exit 64; }
REPO="$(cd "$(dirname "$0")/.." && pwd)"; cd "$REPO"
export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/config}" NORI=nori3 RDL_LEVEL=N1 PYTHON="${PYTHON:-python3}"
PRE="${PRE:-pr18}"; D="experiments/campanhas_nori3/$PRE"; BRACOS=(B2 B3 B3TR)
read -ra CENARIOS <<<"${2:-${CENARIOS_COMPARAR:-S8 S1 S7 S6 S3 S8Cx04 S8Dx04 S8Bx04}}"
[ "$MODO" = validar ] && read -ra CENARIOS <<<"${2:-${CENARIOS_VALIDAR:-S8 S1 S6}}"

# plano <cenário>: "<braço> <semente> [repetição]" por linha, na ordem de execução; a repetição vai no nome, depois do
# prefixo. Outra campanha define o seu plano (campanha_pr13b.sh e campanha_pr20.sh)
declare -F plano > /dev/null || plano() {
  [ "$MODO" = validar ] && { echo "B3TR 18400"; return; }
  local ultima=18405 s i; [ "$1" = S1 ] && ultima=18410
  for s in $(seq 18401 $ultima); do
    for i in 0 1 2; do echo "${BRACOS[$(((s - 18401 + i) % 3))]} $s"; done
  done
}
if [ "$MODO" = listar ]; then for sc in "${CENARIOS[@]}"; do plano "$sc" | sed "s/^/$sc /"; done; exit 0; fi

mkdir -p "$D/valores" experiments/runs experiments/runs_failed
exec 9>"$D/trava"; flock -n 9 || { echo "a campanha $PRE já está rodando" >&2; exit 75; }
EST="$D/estado.tsv"; [ -s "$EST" ] || printf 'inicio\tfim\texecucao\tcodigo\tcommit\n' > "$EST"
say() { echo "[$(date '+%d/%m %H:%M:%S')] $*" | tee -a "$D/campanha.log"; }
COMMIT="$(git rev-parse HEAD)"; [ -s "$D/commit" ] || echo "$COMMIT" > "$D/commit"
[ "$(cat "$D/commit")" = "$COMMIT" ] || { say "o commit mudou desde o início da campanha; parada"; exit 3; }

em_ordem() {
  local t
  for t in 1 2 3; do
    bash scripts/bancada_ordem.sh verificar > "$D/ordem.txt" 2>&1 && return 0
    bash scripts/bancada_ordem.sh reparar > "$D/reparo.txt" 2>&1
    sleep "${ESPERA:-120}"                      # as confirmações das rotas demoram até dois minutos
  done
  bash scripts/bancada_ordem.sh verificar > "$D/ordem.txt" 2>&1
}
filas_isoladas() { bash scripts/fila_nori3.sh conferir 2 > "$D/isolamento.txt" 2>&1; }

prepara() {  # prepara <cenário>
  local v="$D/valores"
  "$PYTHON" scripts/closed_loop/valores_ric.py "$1" sonda > "$v/$1-sonda.yaml" || return 1
  "$PYTHON" scripts/closed_loop/valores_ric.py "$1" xapps > "$v/$1-xapps.yaml" || return 1
  bash scripts/deploy_kpm_probe.sh -f deploy/helm/xapp-kpm-probe/values-rdl-pods.yaml \
    -f deploy/helm/xapp-kpm-probe/values-window.yaml -f "$v/$1-sonda.yaml" || return 1
  bash scripts/deploy_xapps.sh -f "$v/$1-xapps.yaml" || return 1
  bash scripts/deploy_rapps.sh -f deploy/helm/rapps/values-window.yaml
}

no_pod() { kubectl -n ricsim exec deploy/nori3 -- "$@" < /dev/null; }
valida() { "$PYTHON" -c 'import json,sys; sys.exit(not json.load(open(sys.argv[1]))["valida"])' \
  "experiments/runs/$1/ric/conferencia.json" 2>/dev/null; }
falhas() { find experiments/runs_failed -maxdepth 1 -name "$1__*" | wc -l; }
guarda() {  # guarda <execução>: a tentativa sem valor sai do caminho, aqui e no pod, sem ser apagada
  local nome="$1__$(date -u +%Y%m%dT%H%M%SZ)"
  if [ -e "experiments/runs/$1" ]; then mv "experiments/runs/$1" "experiments/runs_failed/$nome"
  else
    mkdir -p "experiments/runs_failed/$nome"
    no_pod tar -C "/workspace/runs/$1" -czf - . | tar -xz -C "experiments/runs_failed/$nome"
  fi
  if no_pod test -e "/workspace/runs/$1"; then no_pod mv "/workspace/runs/$1" "/workspace/runs/$nome"; fi
  say "$1 sem valor: guardada em runs_failed/$nome"
}
pendente() { ! valida "$1" && [ "$(falhas "$1")" -lt 2 ]; }

executa() {  # executa <cenário> <braço> <semente> [repetição]
  local pre="$PRE${4:-}" ini rc; local run="${pre}_$1_$2_seed$3"
  while pendente "$run"; do
    if declare -F antes_de_cada > /dev/null; then antes_de_cada "$1"; fi
    em_ordem || { say "a bancada não ficou em ordem (ordem.txt); campanha parada antes de $run"; exit 4; }
    # resto de uma tentativa interrompida (aqui ou só no pod)
    if [ -e "experiments/runs/$run" ] || no_pod test -e "/workspace/runs/$run"; then guarda "$run"; continue; fi
    ini="$(date -u +%Y-%m-%dT%H:%M:%SZ)"; say "$run"
    bash scripts/run_nori3.sh "$1" "$2" "$3" "$pre" > "$D/$run.$(($(falhas "$run") + 1)).log" 2>&1 < /dev/null; rc=$?
    printf '%s\t%s\t%s\t%s\t%s\n' "$ini" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$run" "$rc" "$COMMIT" >> "$EST"
    if valida "$run"; then say "$run válida"
    elif [ -e "experiments/runs/$run" ] || no_pod test -e "/workspace/runs/$run"; then guarda "$run"
    else say "$run nem começou (código $rc); campanha parada"; exit 5; fi
  done
  valida "$run" || say "$run: duas tentativas sem valor; fica sem resposta"
}

say "$MODO: ${CENARIOS[*]}, commit ${COMMIT:0:8}"
if declare -F ao_comecar > /dev/null; then ao_comecar; fi       # campanha com preparo próprio (campanha_pr31.sh)
for sc in "${CENARIOS[@]}"; do
  falta=0
  while read -r braco semente rep; do pendente "$PRE${rep}_${sc}_${braco}_seed$semente" && falta=1; done < <(plano "$sc")
  [ "$falta" = 1 ] || { say "$sc completo"; continue; }
  say "$sc: implantando"
  prepara "$sc" > "$D/prepara_$sc.log" 2>&1 || { say "$sc: a implantação falhou (prepara_$sc.log); campanha parada"; exit 6; }
  em_ordem || { say "$sc: a bancada não ficou em ordem (ordem.txt); campanha parada"; exit 4; }
  filas_isoladas || { say "$sc: endereços ou rotas de uma fila na outra (isolamento.txt); campanha parada"; exit 7; }
  while read -r braco semente rep <&3; do executa "$sc" "$braco" "$semente" "$rep"; done 3< <(plano "$sc")
done
say "FIM $MODO"
