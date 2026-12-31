#!/usr/bin/env bash
# Repetição sem RIC (docs/preregistros/34, emenda 1): os comandos gravados de cada execução publicada, com o módulo nr original
# e com o corrigido. Roda no pod rdl-testes/nori-fix, duas por vez, com prioridade baixa.
# Uso: bash scripts/repeticoes_pr34.sh <pasta com cmd/*.txt> ; saída em <pasta>/runs/pr34r_<original|corrigido>_<execução>
set -uo pipefail
R="$1"; mkdir -p "$R/runs"
k() { kubectl -n rdl-testes exec -i nori-fix -- "$@"; }
uma() {  # uma <original|corrigido> <execução>
  local m=$1 e=$2 n="pr34r_$1_$2" s="${2##*seed}" ini rc; [ -s "$R/runs/$n/hashes.sha256" ] && return 0
  ini="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  k bash -c "rm -rf /tmp/rep/$n; mkdir -p /tmp/rep/$n; cat > /tmp/rep/$n/comandos.txt; chown -R developer: /tmp/rep" < "$R/cmd/$e.txt"
  local cmd="nori-nli --execucao=$s --e2=false --arquivo=/tmp/S6.json --comandos=/tmp/rep/$n/comandos.txt"
  k su developer -c "cd /tmp/rep/$n && LD_LIBRARY_PATH=/tmp/mod/$m nice -n 10 /workspace/ns-3-dev/build/contrib/nori/examples/ns3.48-$cmd > stdout.log 2>&1" < /dev/null; rc=$?
  k tar -C /tmp/rep -czf - "$n" < /dev/null | tar xz -C "$R/runs"
  python3 - "$R/runs/$n" "$m" "$e" "$s" "$rc" "$ini" "$cmd" "$(k sha256sum "/tmp/mod/$m/libns3.48-nr.so" < /dev/null | cut -c1-64)" <<'PY'
import datetime, hashlib, json, pathlib, sys
d, m, e, s, rc, ini, cmd, lib = sys.argv[1:]
d = pathlib.Path(d)
(d / "manifesto.json").write_text(json.dumps({"tipo": "repetição sem RIC dos comandos gravados", "execucao_de_origem": e, "modulo_nr": m,
    "sha256_modulo_nr": lib, "seed": int(s), "exit_code": int(rc), "command": cmd, "inicio_utc": ini,
    "fim_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
(d / "hashes.sha256").write_text("".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in sorted(d.iterdir())), encoding="utf-8")
PY
  echo "[$(date '+%d/%m %H:%M:%S')] repetição $m $e terminou com código $rc"
}
k bash -c 'cat > /tmp/S6.json' < simulations/nori/cenarios/S6.json
k bash -c 'mkdir -p /tmp/mod/original /tmp/mod/corrigido; cp /tmp/orig/libns3.48-nr.so /tmp/mod/original/; cp /workspace/ns-3-dev/build/lib/libns3.48-nr.so /tmp/mod/corrigido/; chmod -R a+rX /tmp/mod' < /dev/null
for e in pr27_S6_B3F_seed27008 pr32_S6_B3FR_seed27018 pr27_S6_B2_seed27008 pr27_S6_B2_seed27018 pr32_S6_B3FRD_seed27008 \
         pr32_S6_B3FRD_seed27018 pr27_S6_B3F_seed27018 pr32_S6_B3FR_seed27008; do
  uma original "$e" & uma corrigido "$e" & wait
done
