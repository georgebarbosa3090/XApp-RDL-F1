#!/usr/bin/env bash
# Campanha do laço completo no NORI v3.00 em fila dupla: por cenário, implanta a RDL e as xApps dele na fila 1, copia
# para a fila 2, confere a ordem e o isolamento das duas e roda as sementes, uma fila para cada metade.
# Só começa um cenário com as duas filas em ordem. Uma execução inválida fica registrada e não é repetida.
# Pré-requisito: bash scripts/fila_nori3.sh plataforma 2
# Uso (Ubuntu do WSL): RDL_LEVEL=N12 bash scripts/campanha_nori3.sh <braço> <prefixo> "<cenários>" "<sementes>"
#   S6E, no lugar do S6 nesta campanha: cenários "S6Ex02 S6Ex04 S6Ex06 S6Ex08 S6Ex10 S6Ex12"
#   ex.: bash scripts/campanha_nori3.sh N12 nori3 "S1 S2 S3 S4 S7" "9901 9902 9903 9904 9905"
# Registro: experiments/campanhas_nori3/<prefixo>/estado.tsv (retoma pulando o que já tem evidência).
set -uo pipefail
[ $# = 4 ] || { grep -A1 -m1 '^# Uso' "$0" >&2; exit 64; }
ARM="$1"; PRE="$2"; read -ra CENARIOS <<<"$3"; read -ra SEMENTES <<<"$4"
REPO="$(cd "$(dirname "$0")/.." && pwd)"; cd "$REPO"
export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/config}" NORI=nori3 RDL_LEVEL="${RDL_LEVEL:-N12}"
PY="${PYTHON:-python3}"; D="experiments/campanhas_nori3/$PRE"; mkdir -p "$D"
EST="$D/estado.tsv"; [ -s "$EST" ] || printf 'inicio\tfim\tcenario\tbraco\tsemente\tfila\tcodigo\trun_id\tcommit\n' > "$EST"
COMMIT="$(git rev-parse HEAD)"
say() { echo "[$(date '+%d/%m %H:%M:%S')] $*" | tee -a "$D/campanha.log"; }

em_ordem() {  # em_ordem <fila>
  FILA="$1" bash scripts/bancada_ordem.sh verificar > "$D/ordem_fila$1.txt" 2>&1 && return 0
  FILA="$1" bash scripts/bancada_ordem.sh reparar > "$D/reparo_fila$1.txt" 2>&1
  FILA="$1" bash scripts/bancada_ordem.sh verificar > "$D/ordem_fila$1.txt" 2>&1
}

prepara() {  # prepara <cenário>
  local sc="$1" v="$D/valores"; mkdir -p "$v"
  "$PY" scripts/closed_loop/valores_ric.py "$sc" sonda > "$v/$sc-sonda.yaml" || return 1
  "$PY" scripts/closed_loop/valores_ric.py "$sc" xapps > "$v/$sc-xapps.yaml" || return 1
  bash scripts/deploy_kpm_probe.sh -f deploy/helm/xapp-kpm-probe/values-rdl-pods.yaml \
    -f deploy/helm/xapp-kpm-probe/values-window.yaml -f "$v/$sc-sonda.yaml" || return 1
  bash scripts/deploy_xapps.sh -f "$v/$sc-xapps.yaml" || return 1
  bash scripts/deploy_rapps.sh -f deploy/helm/rapps/values-window.yaml || return 1
  bash scripts/fila_nori3.sh apps 2 || return 1
}

fila() {  # fila <nº> <cenário> <sementes...>
  local f="$1" sc="$2" ini rc run; shift 2
  for s in "$@"; do
    run="${PRE}_${sc}_${ARM}_seed${s}"
    [ -e "experiments/runs/$run" ] && { say "fila $f: $run já tem evidência"; continue; }
    em_ordem "$f" || { say "fila $f: fora de ordem; $run não rodou"; continue; }
    ini="$(date -u +%Y-%m-%dT%H:%M:%SZ)"; say "fila $f: $run"
    FILA="$f" bash scripts/run_nori3.sh "$sc" "$ARM" "$s" "$PRE" > "$D/$run.log" 2>&1; rc=$?
    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$ini" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$sc" "$ARM" "$s" "$f" "$rc" "$run" "$COMMIT" >> "$EST"
    say "fila $f: $run terminou com código $rc"
  done
}

say "campanha $PRE: ${CENARIOS[*]} x ${#SEMENTES[@]} sementes, braço $ARM, commit ${COMMIT:0:8}"
for sc in "${CENARIOS[@]}"; do
  falta=0; for s in "${SEMENTES[@]}"; do [ -e "experiments/runs/${PRE}_${sc}_${ARM}_seed$s" ] || falta=1; done
  [ "$falta" = 1 ] || { say "$sc completo"; continue; }
  say "$sc: implantando nas duas filas"
  if ! prepara "$sc" > "$D/prepara_$sc.log" 2>&1; then say "$sc: a implantação falhou (prepara_$sc.log); cenário pulado"; continue; fi
  if ! { em_ordem 1 && em_ordem 2; }; then say "$sc: filas fora de ordem; cenário pulado"; continue; fi
  if ! bash scripts/fila_nori3.sh conferir 2 > "$D/isolamento_$sc.txt" 2>&1; then
    say "$sc: as filas NÃO estão isoladas (isolamento_$sc.txt); campanha parada"; exit 6
  fi
  a=(); b=(); for i in "${!SEMENTES[@]}"; do if [ $((i % 2)) = 0 ]; then a+=("${SEMENTES[$i]}"); else b+=("${SEMENTES[$i]}"); fi; done
  fila 1 "$sc" "${a[@]}" & p1=$!
  fila 2 "$sc" ${b[@]+"${b[@]}"} & p2=$!
  wait $p1 $p2
  bash scripts/fila_nori3.sh conferir 2 > "$D/isolamento_${sc}_fim.txt" 2>&1 || say "$sc: isolamento com falha no fim (isolamento_${sc}_fim.txt)"
done
say "FIM da campanha $PRE"
