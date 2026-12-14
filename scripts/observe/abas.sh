#!/usr/bin/env bash
# Catálogo das abas de observação ao vivo (docs/05 §1). Cada aba é um shell de scripts/observe que roda sozinho,
# num terminal próprio ("avulso"); este script dá a cada uma um nome curto e define quais formam o painel padrão.
#
#   bash scripts/observe/abas.sh                 # lista as abas (padrão e avulsas)
#   bash scripts/observe/abas.sh <aba> [args]    # roda uma aba neste terminal (Ctrl-C encerra)
#   bash scripts/observe/abas.sh padrao          # imprime os nomes das 6 abas do painel padrão
#   bash scripts/observe/abas.sh avulsas         # imprime os nomes das demais
#   bash scripts/observe/abas.sh abrir-wt [aba...]   # abre as abas no Windows Terminal (padrão: as 6)
#
# Painel padrão (6 abas): bash scripts/observe/panel.sh (tmux, no WSL) ou
#   bash scripts/observe/abas.sh abrir-wt (Windows Terminal, uma aba do Windows por aba).
set -uo pipefail
O="$(cd "$(dirname "$0")" && pwd)"
export KUBECONFIG="${KUBECONFIG:-$(systemctl is-active --quiet k3s 2>/dev/null && echo /etc/rancher/k3s/k3s.yaml || echo "$HOME/.kube/config")}"   # cluster ativo: k3s ou k8s (scripts/cluster_mode.sh)

# nome|script|título da aba|o que mostra
PADRAO=(
  "nori|nori_live.sh|NORI execucao|execução NORI corrente: vazão por fatia, [RDL-UE], E2 Setup, Subscription e Control recebido"
  "rdl|rdl_live.sh|RDL decisao|pipeline da RDL: percepção, propostas, conflitos, Safety Guard, refinamento, decisão, cortes, ação na RAN e ACK"
  "kpm|kpm_cotas_live.sh|KPM e cotas|medidas KPM do nó e por UE (RSRP, RSRQ, SINR, vazão, fila e atraso do RLC, descarte, PEE) e cotas de PRB em vigor"
  "ric|ric_live.sh|RIC logs|logs filtrados de E2Term, E2Mgr, SubMgr e RtMgr (RMR, rotas, subscrições)"
  "rapps|rapps_live.sh|rApps e A1|Non-RT RIC: A1-PMS, rApps Resource_Optimizer_GR e governança, e políticas A1 aplicadas pela RDL"
  "e2ap|e2ap_live.sh|Cadeia E2AP|E2AP decodificado ao vivo pelo tshark (Setup, Subscription, Indication, Control, ACK)"
)
# Painel da malha fechada nativa (ns-3 + orquestrador; pré-registro 11): as 6 abas do painel padrão olham a bancada
# NORI e ficam mudas nessas execuções. Estas 8 mostram os mesmos papéis a partir do que o orquestrador grava, mais o
# grafo de conhecimento e o RIC (o SDL das execuções é o DBaaS do RIC).
MALHA=(
  "fila_impar|../closed_loop/campanha_pr11.sh fila impar|Fila impar|campanha cl_pr11, sementes 17001/17003/17005, em primeiro plano"
  "fila_par|../closed_loop/campanha_pr11.sh fila par|Fila par|campanha cl_pr11, sementes 17002/17004, em primeiro plano"
  "cl_ran|cl_live.py ran|RAN simulada|por célula: potência, estado, cota, ocupação, UEs e vazão; UEs sem conexão"
  "cl_rdl|cl_live.py rdl|RDL decisao|propostas por xApp, regra, selecionadas, recusas, resoluções, rota N1/N2, tempo, grafo e ações"
  "cl_grafo|cl_live.py grafo|Grafo|grafo de conhecimento: consultas e escritas por decisão, nível N1/N2, complexidade e motivo da rota"
  "cl_ric|cl_live.py ric|RIC|pods do RIC e as chaves que cada execução grava no SDL (DBaaS do RIC, namespace cl-<run_id>)"
  "cl_e2|cl_live.py e2|Cadeia E2|E2 Setup, Subscription, Indications, Control, ACK/Failure e efeito no KPM"
  "cl_a1|cl_live.py a1|rApps e A1|políticas A1 entregues pela rApp, mudanças de política e governança"
)
AVULSAS=(
  "xapp|xapp_live.sh|xApp eventos|eventos brutos da kpm-probe: subscrição, KPM por UE, decisão do RDL-N1, Control e ACK"
  "ric_nodes|ric_nodes.sh|Estado do RIC|nós E2 no E2Mgr, subscrições no SubMgr e xApps no AppMgr (a cada 3 s)"
  "k8s|k8s_live.sh|Kubernetes|deployments, statefulsets e pods de ricplt, ricxapp e ricsim (a cada 2 s)"
  "ues|ue_live.sh|Registro de UEs|linhas [RDL-UE] da execução NORI (RRC, célula, IMSI, IP e fatia)"
  "pods|pods_memory.sh|Memoria pods|memória por pod e limite, mais o disponível no WSL"
  "influx|influx_live.sh|InfluxDB|alimenta o InfluxDB com NORI, xApp e campanhas (exige deploy_observability.sh)"
  "grafana|grafana.sh|Grafana|port-forward do Grafana em http://localhost:3000 (exige deploy_observability.sh)"
)

campo() { echo "$1" | cut -d'|' -f"$2"; }
lista() {
  echo "Painel padrão (bash scripts/observe/panel.sh, ou no Windows Terminal: bash scripts/observe/abas.sh abrir-wt):"
  for a in "${PADRAO[@]}"; do printf "  %-10s %-20s %s\n" "$(campo "$a" 1)" "$(campo "$a" 2)" "$(campo "$a" 4)"; done
  echo "Avulsas (bash scripts/observe/abas.sh <aba>, ou bash scripts/observe/abas.sh abrir-wt <aba> ...):"
  for a in "${AVULSAS[@]}"; do printf "  %-10s %-20s %s\n" "$(campo "$a" 1)" "$(campo "$a" 2)" "$(campo "$a" 4)"; done
  echo "Malha fechada nativa (bash scripts/observe/abas.sh malha; cada uma: bash scripts/observe/abas.sh <aba>):"
  for a in "${MALHA[@]}"; do printf "  %-10s %-20s %s\n" "$(campo "$a" 1)" "$(campo "$a" 2 | cut -c1-20)" "$(campo "$a" 4)"; done
  echo "Instaladores (não são abas): deploy_observability.sh (InfluxDB + Grafana), deploy_rancher.sh (só k3s < 1.29)"
}

case "${1:-lista}" in
  lista|-h|--help) lista ;;
  padrao) for a in "${PADRAO[@]}"; do campo "$a" 1; done ;;
  avulsas) for a in "${AVULSAS[@]}"; do campo "$a" 1; done ;;
  malha) for a in "${MALHA[@]}"; do campo "$a" 1; done ;;
  titulo)  # titulo <aba>: título da aba (usado pelos lançadores)
    for a in "${PADRAO[@]}" "${AVULSAS[@]}" "${MALHA[@]}"; do [ "$(campo "$a" 1)" = "${2:-}" ] && { campo "$a" 3; exit 0; }; done
    echo "${2:-}" ;;
  abrir-wt)  # abrir-wt [aba...]: uma aba do Windows Terminal por aba (padrão: as 6), pela interoperabilidade do WSL
    shift
    [ $# -eq 0 ] && set -- $(bash "$0" padrao)
    command -v cmd.exe >/dev/null || { echo "cmd.exe inacessível: rode no Ubuntu do WSL com a interoperabilidade ligada" >&2; exit 3; }
    raiz="$(cd "$O/../.." && pwd)"
    for aba in "$@"; do
      bash "$0" titulo "$aba" >/dev/null
      ( cd /mnt/c 2>/dev/null; cmd.exe /c wt.exe -w 0 new-tab --title "$(bash "$O/abas.sh" titulo "$aba")" \
          --suppressApplicationTitle wsl.exe -d "${WSL_DISTRO_NAME:-Ubuntu}" --cd "$raiz" -e bash scripts/observe/abas.sh "$aba" )
      sleep 0.4
    done
    echo "abertas no Windows Terminal: $*" ;;
  *)
    nome="$1"; shift
    for a in "${PADRAO[@]}" "${AVULSAS[@]}" "${MALHA[@]}"; do
      if [ "$(campo "$a" 1)" = "$nome" ]; then
        printf '\033]0;%s\007' "$(campo "$a" 3)"   # título do terminal
        cmd=( $(campo "$a" 2) )
        case "${cmd[0]}" in
          *.py) exec python3 "$O/${cmd[0]}" "${cmd[@]:1}" "$@" ;;
          *)    exec bash "$O/${cmd[0]}" "${cmd[@]:1}" "$@" ;;
        esac
      fi
    done
    echo "aba desconhecida: $nome" >&2; lista >&2; exit 64 ;;
esac
