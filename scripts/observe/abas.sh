#!/usr/bin/env bash
# Catálogo das abas de observação ao vivo (docs/05 §1). Cada aba é um shell de scripts/observe que roda sozinho,
# num terminal próprio ("avulso"); este script dá a cada uma um nome curto e define quais formam o painel padrão.
#
#   bash scripts/observe/abas.sh                 # lista as abas (padrão e avulsas)
#   bash scripts/observe/abas.sh <aba> [args]    # roda uma aba neste terminal (Ctrl-C encerra)
#   bash scripts/observe/abas.sh padrao          # imprime os nomes das 6 abas do painel padrão
#   bash scripts/observe/abas.sh avulsas         # imprime os nomes das demais
#
# Painel padrão (6 abas): bash scripts/observe/panel.sh (tmux, no WSL) ou
#   powershell -File scripts\observe\abrir_abas.ps1 (Windows Terminal, uma aba do Windows por aba).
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
  echo "Painel padrão (bash scripts/observe/panel.sh ou scripts\\observe\\abrir_abas.ps1):"
  for a in "${PADRAO[@]}"; do printf "  %-10s %-20s %s\n" "$(campo "$a" 1)" "$(campo "$a" 2)" "$(campo "$a" 4)"; done
  echo "Avulsas (bash scripts/observe/abas.sh <aba>, ou abrir_abas.ps1 <aba> ...):"
  for a in "${AVULSAS[@]}"; do printf "  %-10s %-20s %s\n" "$(campo "$a" 1)" "$(campo "$a" 2)" "$(campo "$a" 4)"; done
  echo "Instaladores (não são abas): deploy_observability.sh (InfluxDB + Grafana), deploy_rancher.sh (só k3s < 1.29)"
}

case "${1:-lista}" in
  lista|-h|--help) lista ;;
  padrao) for a in "${PADRAO[@]}"; do campo "$a" 1; done ;;
  avulsas) for a in "${AVULSAS[@]}"; do campo "$a" 1; done ;;
  titulo)  # titulo <aba>: título da aba (usado pelos lançadores)
    for a in "${PADRAO[@]}" "${AVULSAS[@]}"; do [ "$(campo "$a" 1)" = "${2:-}" ] && { campo "$a" 3; exit 0; }; done
    echo "${2:-}" ;;
  *)
    nome="$1"; shift
    for a in "${PADRAO[@]}" "${AVULSAS[@]}"; do
      if [ "$(campo "$a" 1)" = "$nome" ]; then
        printf '\033]0;%s\007' "$(campo "$a" 3)"   # título do terminal
        exec bash "$O/$(campo "$a" 2)" "$@"
      fi
    done
    echo "aba desconhecida: $nome" >&2; lista >&2; exit 64 ;;
esac
