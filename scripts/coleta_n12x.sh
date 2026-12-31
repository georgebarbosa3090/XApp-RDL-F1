#!/usr/bin/env bash
# Coleta N12X, parte 3 (docs/09_bancada_nori.md): famílias C (S2), D (S6Ex04) e M (S5), para o treino da RDL-N2.
# As partes 1 e 2, no S6E, só trouxeram as famílias B e E em quantidade. Nunca entra em comparação de braços.
# Duas filas: sementes ímpares na fila 1, pares na 2, de 9961 a 9984. Cada cenário para quando a família tem 25 decisões com
# probabilidade registrada nas execuções válidas, ou quando as sementes acabam; o que já começou termina.
# Execução inválida vai para experiments/runs_failed e é repetida uma vez. Cinco falhas param a coleta.
# Uso (Ubuntu do WSL): bash scripts/coleta_n12x.sh <validar|coletar|contar>
#   validar: primeiro cenário, sementes 9959 (fila 1) e 9960 (fila 2), fora do treino; coletar: a coleta; contar: decisões por família
# Parte 4, só a família M: PARES="S5:M" NOME=coleta_n12x_m VAL=val_n12x_p4 F2_COMMIT=<commit da Fase 2>
# Plano fechado (pré-registro 33): bash scripts/campanha_pr33.sh. Com PLANO="<cenário>:<primeira>-<última semente> ...", roda
#   todas as sementes de cada cenário, sem parar por número de decisões. A semente que falha duas vezes dá lugar à próxima da
#   RESERVA, no mesmo cenário. FILAS=1 usa só a primeira fila.
# Registro: experiments/campanhas_nori3/coleta_n12x/ (rodar de novo retoma de onde parou)
set -uo pipefail
MODO="${1:-}"; [[ "$MODO" =~ ^(validar|coletar|contar)$ ]] || { grep -m1 '^# Uso' "$0" >&2; exit 64; }
REPO="$(cd "$(dirname "$0")/.." && pwd)"; cd "$REPO"
export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/config}" NORI=nori3 RDL_LEVEL=N12 PYTHON="${PYTHON:-python3}"
export F2_REPO="${F2_REPO:-$REPO/../XApp-RDL-F2}"
F2_COMMIT="${F2_COMMIT:-a9498f5064e0838f963f18156093339478722c25}"   # padrão: o mesmo das partes 1 e 2
ALVO=25; PRE="${PREFIXO:-coleta_n12x}"; PLANO="${PLANO:-}"; RESERVA="${RESERVA:-}"; FILAS="${FILAS:-2}"; read -r VS1 VS2 <<<"${SEM_VAL:-9959 9960}"
D="experiments/campanhas_nori3/${NOME:-$PRE}"; PARES="${PARES:-S2:C S6Ex04:D S5:M}"; VAL="${VAL:-val_n12x_p3}"
[ -z "$PLANO" ] || { PARES=""; for p in $PLANO; do PARES+="${p%:*}:* "; done; }
mkdir -p "$D/valores" experiments/runs experiments/runs_failed

contar() {  # contar <cenário> <família> [prefixo]
  "$PYTHON" - "$1" "$2" "${3:-$PRE}" <<'PY'
import glob, gzip, json, sys
cenario, familia, prefixo = sys.argv[1:]
n = 0
for d in glob.glob(f"experiments/runs/{prefixo}_{cenario}_N12X_seed*"):
    try:
        if not json.load(open(d + "/ric/conferencia.json"))["valida"]:
            continue
        with gzip.open(d + "/ric/kpm-probe_events.jsonl.gz", "rt") as f:
            for linha in f:
                if '"window_decision"' in linha:
                    for r in (json.loads(linha).get("decision") or {}).get("resolutions") or []:
                        n += familia in ("*", r.get("family")) and r.get("propensity") is not None
    except (OSError, KeyError, ValueError):
        continue
print(n)
PY
}
if [ "$MODO" = contar ]; then for p in $PARES; do echo "$p $(contar "${p%:*}" "${p#*:}")"; done; exit 0; fi

exec 9>"$D/trava"; flock -n 9 || { echo "a coleta já está rodando" >&2; exit 75; }
say() { echo "[$(date '+%d/%m %H:%M:%S')] $*" | tee -a "$D/campanha.log"; }
para() { say "PAROU: $*"; touch "$D/parar"; exit 1; }
rm -f "$D/parar"; : > "$D/falhas"
COMMIT="$(git rev-parse HEAD)"; EST="$D/estado.tsv"
[ -s "$D/commit" ] || echo "$COMMIT" > "$D/commit"
[ "$(cat "$D/commit")" = "$COMMIT" ] || para "o commit mudou desde o início"
[ "$(git -C "$F2_REPO" rev-parse HEAD)" = "$F2_COMMIT" ] || para "a Fase 2 não está em ${F2_COMMIT:0:8}"
[ -z "$(git -C "$F2_REPO" status --porcelain -- cardl experiments/training)" ] || para "a Fase 2 tem alterações locais"
[ -s "$EST" ] || printf 'inicio\tfim\tfila\texecucao\tcodigo\tcommit\n' > "$EST"

sufixo() { [ "$1" = 1 ] || echo "$1"; }
no_pod() { local x; x="$(sufixo "$1")"; shift; kubectl -n "ricsim$x" exec deploy/nori3 -- "$@" < /dev/null; }
imagem() { kubectl -n "ricsim$(sufixo "$1")" get pod -l app.kubernetes.io/name=nori3 \
  -o jsonpath='{.items[0].status.containerStatuses[0].imageID}'; }
[ -n "$(imagem 1)" ] || para "a fila 1 não tem o NORI implantado"
[ "$FILAS" = 1 ] || [ "$(imagem 1)" = "$(imagem 2)" ] || para "as duas filas não usam a mesma imagem do NORI"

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
filas_em_ordem() { local f; for f in $(seq "$FILAS"); do em_ordem "$f" || para "fila $f fora de ordem"; done; }
isoladas() { [ "$FILAS" = 1 ] || bash scripts/fila_nori3.sh conferir 2 > "$D/isolamento.txt" 2>&1; }

prepara() {  # prepara <cenário>: implanta na fila 1, copia para a 2 e confere portas, rotas e endereços
  local v="$D/valores"
  "$PYTHON" scripts/closed_loop/valores_ric.py "$1" sonda > "$v/$1-sonda.yaml" || return 1
  "$PYTHON" scripts/closed_loop/valores_ric.py "$1" xapps > "$v/$1-xapps.yaml" || return 1
  # a Fase 2 deste commit só tem o modelo na família A; o valor fica declarado como é
  bash scripts/deploy_kpm_probe.sh -f deploy/helm/xapp-kpm-probe/values-rdl-pods.yaml \
    -f deploy/helm/xapp-kpm-probe/values-window.yaml -f "$v/$1-sonda.yaml" --set rdl.familiaA=modelo || return 1
  bash scripts/deploy_xapps.sh -f "$v/$1-xapps.yaml" || return 1
  bash scripts/deploy_rapps.sh -f deploy/helm/rapps/values-window.yaml || return 1
  [ "$FILAS" = 1 ] || bash scripts/fila_nori3.sh apps 2
}

valida() { "$PYTHON" -c 'import json,sys; sys.exit(not json.load(open(sys.argv[1]))["valida"])' \
  "experiments/runs/$1/ric/conferencia.json" 2>/dev/null; }
guarda() {  # guarda <fila> <execução>: a tentativa sem valor sai do caminho, sem ser apagada
  local nome; nome="$2__$(date -u +%Y%m%dT%H%M%SZ)"
  [ -e "experiments/runs/$2" ] && mv "experiments/runs/$2" "experiments/runs_failed/$nome"
  if no_pod "$1" test -e "/workspace/runs/$2"; then no_pod "$1" mv "/workspace/runs/$2" "/workspace/runs/$nome"; fi
}
executa() {  # executa <fila> <cenário> <semente> <prefixo>
  local f=$1 sc=$2 s=$3 pre=$4 t ini rc; local run="${pre}_${sc}_N12X_seed$s"
  for t in 1 2; do
    valida "$run" && return 0
    [ -e "$D/parar" ] && return 1
    em_ordem "$f" || para "a fila $f não ficou em ordem (ordem$f.txt)"
    if [ -e "experiments/runs/$run" ] || no_pod "$f" test -e "/workspace/runs/$run"; then guarda "$f" "$run"; fi
    ini="$(date -u +%Y-%m-%dT%H:%M:%SZ)"; say "fila $f: $run"
    FILA=$f bash scripts/run_nori3.sh "$sc" N12X "$s" "$pre" > "$D/$run.$t.log" 2>&1 < /dev/null; rc=$?
    printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$ini" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$f" "$run" "$rc" "$COMMIT" >> "$EST"
    if [ "$rc" = 0 ] && valida "$run"; then say "fila $f: $run válida"; return 0; fi
    say "fila $f: $run sem valor (código $rc, tentativa $t)"; guarda "$f" "$run"; echo "$run" >> "$D/falhas"
    [ "$(wc -l < "$D/falhas")" -lt 5 ] || para "cinco falhas"
  done
  return 1
}

say "$MODO: commit ${COMMIT:0:8}, Fase 2 ${F2_COMMIT:0:8}, NORI $(imagem 1 | grep -o 'sha256:.\{12\}')"
if [ "$MODO" = validar ]; then
  sc="${PARES%%:*}"; say "$sc: implantando nas duas filas"; prepara "$sc" > "$D/prepara_$sc.log" 2>&1 || para "implantação do $sc (prepara_$sc.log)"
  filas_em_ordem
  isoladas || para "as filas não estão isoladas (isolamento.txt)"
  executa 1 "$sc" "$VS1" "$VAL" & a=$!
  if [ "$FILAS" = 1 ]; then rb=0; else executa 2 "$sc" "$VS2" "$VAL" & b=$!; wait "$b"; rb=$?; fi
  wait "$a"; ra=$?
  [ "$ra$rb" = 00 ] || para "validação sem as $FILAS execuções válidas"
  isoladas || para "as filas se misturaram durante a validação (isolamento.txt)"
  n="$(contar "$sc" "*" "$VAL")"; say "validação: $FILAS execuções válidas, $n decisões com probabilidade, $(contar "$sc" "${PARES#*:}" "$VAL") da família procurada"
  [ "$n" -gt 0 ] || para "nenhuma decisão com probabilidade registrada"
  say "FIM validar"; exit 0
fi

faltam() {  # faltam <cenário> <primeira> <última>: quantas execuções válidas faltam, contando as da reserva
  local s n=$(($3 - $2 + 1)); for s in $(seq "$2" "$3") $(seq ${RESERVA/-/ }); do valida "${PRE}_$1_N12X_seed$s" && n=$((n - 1)); done; echo "$n"
}
if [ -n "$PLANO" ]; then
  for par in $PLANO; do
    sc="${par%:*}"; de="${par#*:}"; ate="${de#*-}"; de="${de%-*}"
    if [ "$(faltam "$sc" "$de" "$ate")" -gt 0 ]; then
      say "$sc: implantando nas filas (${de} a ${ate})"
      prepara "$sc" > "$D/prepara_$sc.log" 2>&1 || para "implantação do $sc (prepara_$sc.log)"
      filas_em_ordem; isoladas || para "as filas não estão isoladas (isolamento.txt)"
      for f in $(seq "$FILAS"); do
        ( for s in $(seq $((de + f - 1)) "$FILAS" "$ate"); do [ -e "$D/parar" ] && exit 1; executa "$f" "$sc" "$s" "$PRE"; done ) &
      done
      wait $(jobs -p)
      [ -e "$D/parar" ] && exit 1
      for s in $(seq ${RESERVA/-/ }); do   # semente que falhou duas vezes: a próxima da reserva, ainda não usada
        [ "$(faltam "$sc" "$de" "$ate")" -gt 0 ] || break
        compgen -G "experiments/runs*/${PRE}_*_N12X_seed${s}*" > /dev/null && continue
        say "$sc: a semente de reserva $s entra no lugar de uma que falhou"; executa 1 "$sc" "$s" "$PRE"
        [ -e "$D/parar" ] && exit 1
      done
      isoladas || para "as filas se misturaram no $sc (isolamento.txt)"
      [ "$(faltam "$sc" "$de" "$ate")" -le 0 ] || para "$sc: faltam execuções e a reserva acabou"
    fi
    say "$sc: completo, $(contar "$sc" B) decisões da família B e $(contar "$sc" E) da E"
  done
  say "FIM coletar"; exit 0
fi

for par in $PARES; do
  sc="${par%:*}"; fam="${par#*:}"
  if [ "$(contar "$sc" "$fam")" -lt "$ALVO" ]; then
    say "$sc: implantando nas duas filas"
    prepara "$sc" > "$D/prepara_$sc.log" 2>&1 || para "implantação do $sc (prepara_$sc.log)"
    filas_em_ordem
    isoladas || para "as filas não estão isoladas (isolamento.txt)"
    for f in 1 2; do
      ( for s in $(seq $((9960 + f)) 2 9984); do
          [ -e "$D/parar" ] && exit 1
          [ "$(contar "$sc" "$fam")" -lt "$ALVO" ] || break
          executa "$f" "$sc" "$s" "$PRE"
        done ) &
    done
    wait $(jobs -p)
    [ -e "$D/parar" ] && exit 1
    isoladas || para "as filas se misturaram no $sc (isolamento.txt)"
  fi
  say "família $fam: $(contar "$sc" "$fam") decisões com probabilidade no $sc"
done
say "FIM coletar"
