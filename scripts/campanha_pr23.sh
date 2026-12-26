#!/usr/bin/env bash
# Campanha do pré-registro 23 (docs/preregistros/23_variacoes_mappo.md): o que o MAPPO acrescenta à RDL hierárquica.
# N12 no S6E com 6, 8, 10 e 12 xApps, sementes 9901 a 9905: ímpares na fila 1, pares na 2. A referência roda primeiro; cada
# variação só roda nos degraus em que a recontagem (scripts/closed_loop/refazer_mappo.py) mostrou outra decisão.
# Execução inválida vai para experiments/runs_failed e é repetida uma vez. Cinco falhas param a campanha.
# Uso (Ubuntu do WSL): bash scripts/campanha_pr23.sh validar | rodar <ref|limiar12|limiar24|conf0|nt> [degraus]
#   validar: S6Ex06, semente 9900, fora da comparação: referência na fila 1 e depois não treinada na fila 2
# F2_TREINADA e F2_NAO_TREINADA: pastas da Fase 2 nos ramos campanha/pr23-treinada e campanha/pr23-nao-treinada.
# Registro: experiments/campanhas_nori3/pr23/ (rodar de novo retoma de onde parou)
set -uo pipefail
MODO="${1:-}"; VAR="${2:-ref}"; DEGRAUS="${3:-S6Ex06 S6Ex08 S6Ex10 S6Ex12}"
[[ "$MODO" =~ ^(validar|rodar)$ && "$VAR" =~ ^(ref|limiar12|limiar24|conf0|nt)$ ]] || { grep -m1 '^# Uso' "$0" >&2; exit 64; }
REPO="$(cd "$(dirname "$0")/.." && pwd)"; cd "$REPO"
export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/config}" NORI=nori3 RDL_LEVEL=N12 PYTHON="${PYTHON:-python3}"
F2_TREINADA="${F2_TREINADA:?pasta da Fase 2 com as políticas treinadas}"
F2_NAO_TREINADA="${F2_NAO_TREINADA:?pasta da Fase 2 com as políticas não treinadas}"
D="experiments/campanhas_nori3/pr23"; mkdir -p "$D/valores" experiments/runs experiments/runs_failed

exec 9>"$D/trava"; flock -n 9 || { echo "a campanha já está rodando" >&2; exit 75; }
say() { echo "[$(date '+%d/%m %H:%M:%S')] $*" | tee -a "$D/campanha.log"; }
para() { say "PAROU: $*"; touch "$D/parar"; exit 1; }
rm -f "$D/parar"; : > "$D/falhas"
COMMIT="$(git rev-parse HEAD)"; EST="$D/estado.tsv"
[ -z "$(git status --porcelain -- src scripts deploy)" ] || para "a Fase 1 tem alterações locais"
[ -s "$D/commit" ] || echo "$COMMIT" > "$D/commit"
[ "$(cat "$D/commit")" = "$COMMIT" ] || para "o commit mudou desde o início"
for f2 in "$F2_TREINADA" "$F2_NAO_TREINADA"; do
  [ -z "$(git -C "$f2" status --porcelain -- cardl experiments/training)" ] || para "a Fase 2 em $(basename "$f2") tem alterações locais"
done
[ -s "$EST" ] || printf 'inicio\tfim\tfila\texecucao\tcodigo\tcommit\n' > "$EST"

sufixo() { [ "$1" = 1 ] || echo "$1"; }
no_pod() { local x; x="$(sufixo "$1")"; shift; kubectl -n "ricsim$x" exec deploy/nori3 -- "$@" < /dev/null; }
imagem() { kubectl -n "ricsim$(sufixo "$1")" get pod -l app.kubernetes.io/name=nori3 \
  -o jsonpath='{.items[0].status.containerStatuses[0].imageID}'; }
[ -n "$(imagem 1)" ] && [ "$(imagem 1)" = "$(imagem 2)" ] || para "as duas filas não usam a mesma imagem do NORI"

arquivos_submgr() { kubectl -n "ricplt$(sufixo "$1")" exec deploy/deployment-ricplt-submgr -- \
  sh -c 'ls /proc/1/fd | wc -l' 2>/dev/null | tr -d '[:space:]'; }
em_ordem() {  # em_ordem <fila>; o SubMgr perde arquivos abertos a cada execução e cai em 1024: recria antes disso
  local f=$1 t n; n="$(arquivos_submgr "$f")"
  if [ "${n:-0}" -gt 700 ]; then
    say "fila $f: SubMgr com $n arquivos abertos; recriando os componentes RMR"
    FILA=$f bash scripts/bancada_ordem.sh recriar-rmr > "$D/recriar$f.txt" 2>&1; sleep 120
  fi
  for t in 1 2 3; do
    FILA=$f bash scripts/bancada_ordem.sh verificar > "$D/ordem$f.txt" 2>&1 && return 0
    FILA=$f bash scripts/bancada_ordem.sh reparar > "$D/reparo$f.txt" 2>&1; sleep 120
  done
  FILA=$f bash scripts/bancada_ordem.sh verificar > "$D/ordem$f.txt" 2>&1
}
isoladas() { bash scripts/fila_nori3.sh conferir 2 > "$D/isolamento.txt" 2>&1; }

prepara() {  # prepara <cenário> <variação>: implanta na fila 1 e copia para a 2
  local v="$D/valores" sets=(--set rdl.familiaA=modelo) go=0.5; export F2_REPO="$F2_TREINADA"
  case "$2" in
    limiar12) sets+=(--set-string rdl.limiarComplexidade=1.2) ;;
    limiar24) sets+=(--set-string rdl.limiarComplexidade=2.4) ;;
    conf0) sets+=(--set-string rdl.confiancaMinima=0); go=0 ;;
    nt) F2_REPO="$F2_NAO_TREINADA" ;;
  esac
  "$PYTHON" scripts/closed_loop/valores_ric.py "$1" sonda > "$v/$1-sonda.yaml" || return 1
  "$PYTHON" scripts/closed_loop/valores_ric.py "$1" xapps > "$v/$1-xapps.yaml" || return 1
  # a confiança da política A1 20002 (rApp GO) vale mais que a do pod: muda nas duas
  sed "s/\"--n2-min-confidence\", \"0.5\"/\"--n2-min-confidence\", \"$go\"/" deploy/helm/rapps/values-window.yaml > "$v/rapps-$2.yaml"
  grep -q "\"--n2-min-confidence\", \"$go\"" "$v/rapps-$2.yaml" || return 1
  bash scripts/deploy_kpm_probe.sh -f deploy/helm/xapp-kpm-probe/values-rdl-pods.yaml \
    -f deploy/helm/xapp-kpm-probe/values-window.yaml -f "$v/$1-sonda.yaml" "${sets[@]}" || return 1
  bash scripts/deploy_xapps.sh -f "$v/$1-xapps.yaml" || return 1
  bash scripts/deploy_rapps.sh -f "$v/rapps-$2.yaml" || return 1
  bash scripts/fila_nori3.sh apps 2
}
confere() {  # confere <execução> <variação>: a RDL-N2 registrada é a da variação?
  "$PYTHON" - "experiments/runs/$1/ric/conferencia.json" "$2" "$(git -C "$F2_REPO" rev-parse HEAD)" \
    "$F2_REPO/experiments/training" <<'PY'
import json, sys
arq, var, commit, treino = sys.argv[1:]
n2 = json.load(open(arq))["rdl_n2"]
esperado = {"f2_git_sha": commit, "family_a": "modelo", "complexity_threshold": {"limiar12": 1.2, "limiar24": 2.4}.get(var, 1.8),
            "min_confidence": 0.0 if var == "conf0" else 0.5,
            "policy_loaded_sha256": json.load(open(treino + "/selection.json"))["selected"]["sha256"]}
ruim = {k: (n2.get(k), v) for k, v in esperado.items() if n2.get(k) != v}
fam = json.load(open(treino + "/familias/selection.json"))["families"]
texto = json.dumps(n2.get("families") or {})
ruim.update({f"família {f}": "fora do pod" for f, e in fam.items() if e.get("selected") and e["selected"]["sha256"] not in texto})
print(ruim or "configuração conferida"); sys.exit(bool(ruim))
PY
}
valida() { "$PYTHON" -c 'import json,sys; sys.exit(not json.load(open(sys.argv[1]))["valida"])' \
  "experiments/runs/$1/ric/conferencia.json" 2>/dev/null; }
guarda() {  # guarda <fila> <execução>: a tentativa sem valor sai do caminho, sem ser apagada
  local nome; nome="$2__$(date -u +%Y%m%dT%H%M%SZ)"
  [ -e "experiments/runs/$2" ] && mv "experiments/runs/$2" "experiments/runs_failed/$nome"
  if no_pod "$1" test -e "/workspace/runs/$2"; then no_pod "$1" mv "/workspace/runs/$2" "/workspace/runs/$nome"; fi
}
executa() {  # executa <fila> <cenário> <semente> <prefixo>
  local f=$1 sc=$2 s=$3 pre=$4 t ini rc; local run="${pre}_${sc}_N12_seed$s"
  for t in 1 2; do
    valida "$run" && return 0
    [ -e "$D/parar" ] && return 1
    em_ordem "$f" || para "a fila $f não ficou em ordem (ordem$f.txt)"
    if [ -e "experiments/runs/$run" ] || no_pod "$f" test -e "/workspace/runs/$run"; then guarda "$f" "$run"; fi
    ini="$(date -u +%Y-%m-%dT%H:%M:%SZ)"; say "fila $f: $run"
    FILA=$f bash scripts/run_nori3.sh "$sc" N12 "$s" "$pre" > "$D/$run.$t.log" 2>&1 < /dev/null; rc=$?
    printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$ini" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$f" "$run" "$rc" "$COMMIT" >> "$EST"
    if [ "$rc" = 0 ] && valida "$run"; then say "fila $f: $run válida"; return 0; fi
    say "fila $f: $run sem valor (código $rc, tentativa $t)"; guarda "$f" "$run"; echo "$run" >> "$D/falhas"
    [ "$(wc -l < "$D/falhas")" -lt 5 ] || para "cinco falhas"
  done
  return 1
}
pronta() {  # pronta <cenário> <variação>
  say "$1, $2: implantando nas duas filas"
  prepara "$1" "$2" > "$D/prepara_$1_$2.log" 2>&1 || para "implantação do $1, $2 (prepara_$1_$2.log)"
  em_ordem 1 || para "fila 1 fora de ordem"; em_ordem 2 || para "fila 2 fora de ordem"
  isoladas || para "as filas não estão isoladas (isolamento.txt)"
}

say "$MODO $VAR: Fase 1 ${COMMIT:0:8}, Fase 2 $(git -C "$F2_TREINADA" rev-parse --short=8 HEAD) e $(git -C "$F2_NAO_TREINADA" rev-parse --short=8 HEAD), NORI $(imagem 1 | grep -o 'sha256:.\{12\}')"
if [ "$MODO" = validar ]; then
  for par in ref:1 nt:2; do
    v="${par%:*}"; f="${par#*:}"; pronta S6Ex06 "$v"
    executa "$f" S6Ex06 9900 "val_pr23$v" || para "validação sem execução válida ($v)"
    say "validação $v: $(confere "val_pr23${v}_S6Ex06_N12_seed9900" "$v")" ; confere "val_pr23${v}_S6Ex06_N12_seed9900" "$v" > /dev/null || para "a RDL-N2 do pod não é a da variação $v"
  done
  say "FIM validar"; exit 0
fi

PRE="pr23$VAR"; ruins=0
for sc in $DEGRAUS; do
  falta=0; for s in 9901 9902 9903 9904 9905; do valida "${PRE}_${sc}_N12_seed$s" || falta=1; done
  [ "$falta" = 1 ] || continue
  pronta "$sc" "$VAR"
  for f in 1 2; do
    ( for s in $(seq $((9900 + f)) 2 9905); do
        [ -e "$D/parar" ] && exit 1
        executa "$f" "$sc" "$s" "$PRE" && { confere "${PRE}_${sc}_N12_seed$s" "$VAR" > "$D/confere$f.txt" || para "RDL-N2 errada na fila $f (confere$f.txt)"; }
      done ) &
  done
  wait $(jobs -p)
  [ -e "$D/parar" ] && exit 1
  isoladas || para "as filas se misturaram no $sc (isolamento.txt)"
  n=0; for s in 9901 9902 9903 9904 9905; do valida "${PRE}_${sc}_N12_seed$s" && n=$((n + 1)); done
  say "$sc, $VAR: $n de 5 execuções válidas"; [ "$n" = 5 ] || ruins=1
done
say "FIM $VAR$([ "$ruins" = 0 ] || echo ", com degrau incompleto")"
