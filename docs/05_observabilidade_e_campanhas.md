# 05 — Observabilidade e campanhas

Este documento mostra como acompanhar uma execução ao vivo no terminal do Ubuntu (WSL), aba por aba. Ele cobre:

- o cenário NORI;
- o protocolo E2AP;
- a xApp;
- o RIC;
- o Kubernetes;
- o registro de UEs;
- as séries no InfluxDB e o dashboard do Grafana (seção 2.7), e o Rancher, que não cabe neste ambiente (seção 2.8).

Também explica como rodar as duas campanhas, a da bancada NORI (S0–S8 com E2 real e a cadeia certificável) e a nativa (S0–S7 sem E2), e como certificar o resultado.

Todos os comandos rodam no Ubuntu do WSL, a partir da raiz do repositório:

```bash
cd <raiz-do-repositório>          # ex.: o caminho /mnt/c/... do clone no WSL
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
```

Pré-requisitos:

- RIC O-RAN SC Release J (Release I com `RIC_RELEASE=i`) nos namespaces `ricplt`/`ricxapp`;
- bancada NORI em `ricsim` (chart `deploy/helm/nori-ns3`);
- tshark 4.2.2 local (ver docs/04);
- `tmux`, só para o painel.

## 1. Painel padrão de 6 abas e abas avulsas

Cada aba é um shell de `scripts/observe/` que roda sozinho num terminal. O catálogo
[`scripts/observe/abas.sh`](../scripts/observe/abas.sh) dá a cada uma um nome curto e define o **painel padrão**: as
6 abas que, juntas, mostram a cadeia inteira de uma execução em malha fechada (RAN simulada, E2, RIC, decisão da
RDL, ação na RAN e laço Non-RT). As outras são **avulsas**: sobem uma a uma, quando a análise pede.

### 1.1 Painel padrão (6 abas)

| Aba | Script | O que mostra |
| :-- | :-- | :-- |
| `nori` | `nori_live.sh` | execução NORI corrente: vazão por fatia, `[RDL-UE]`, E2 Setup, Subscription e Control recebido |
| `rdl` | `rdl_live.sh` | pipeline da RDL: percepção, propostas, conflitos, Safety Guard, refinamento, decisão, cortes, ação na RAN e ACK, com o tempo percepção→ação |
| `kpm` | `kpm_cotas_live.sh` | medidas KPM do nó e por UE (RSRP, RSRQ, SINR, vazão entregue, fila e atraso do RLC, descarte, PEE) e cotas de PRB em vigor |
| `ric` | `ric_live.sh` | logs filtrados de E2Term, E2Mgr, SubMgr e RtMgr (RMR, rotas, subscrições) |
| `rapps` | `rapps_live.sh` | Non-RT RIC: A1-PMS, rApps Resource_Optimizer_GR e governança, e as políticas A1 aplicadas pela RDL |
| `e2ap` | `e2ap_live.sh` | E2AP decodificado ao vivo pelo tshark (Setup, Subscription, Indication, Control, ACK) |

Três formas de abrir as 6 de uma vez:

```bash
bash scripts/observe/panel.sh            # tmux no Ubuntu do WSL: janela 0 = campanha, 1–6 = abas; Ctrl-b <n>; Ctrl-b d sai
bash scripts/observe/panel.sh completo   # padrão + todas as avulsas (influx e grafana só com o monitoramento instalado)
bash scripts/observe/panel.sh rdl kpm    # só as abas escolhidas
bash scripts/observe/abas.sh abrir-wt    # Windows Terminal (a partir do WSL): uma aba do Windows por aba
```

O `abrir-wt` usa a interoperabilidade do WSL (`cmd.exe /c wt.exe`). Cada aba do Windows Terminal roda
`wsl.exe -d Ubuntu --cd <raiz> -e bash scripts/observe/abas.sh <aba>`. O repositório não leva scripts `.ps1`
(`.gitignore`), e por isso o lançador fica no próprio catálogo. No terminal do Claude Code
(app desktop), as 6 abas são abertas com `bash scripts/observe/abas.sh <aba>` em cada uma. Para encerrar o painel
tmux: `tmux kill-session -t rdl`.

### 1.2 Abas avulsas

| Aba | Script | O que mostra |
| :-- | :-- | :-- |
| `xapp` | `xapp_live.sh` | eventos brutos da kpm-probe: subscrição, KPM por UE, decisão do RDL-N1, Control e ACK |
| `ric_nodes` | `ric_nodes.sh` | nós E2 no E2Mgr, subscrições no SubMgr e xApps no AppMgr (a cada 3 s) |
| `k8s` | `k8s_live.sh` | deployments, statefulsets e pods de ricplt, ricxapp e ricsim (a cada 2 s) |
| `ues` | `ue_live.sh` | linhas `[RDL-UE]` da execução NORI (RRC, célula, IMSI, IP e fatia) |
| `pods` | `pods_memory.sh` | memória por pod e limite, mais o disponível no WSL |
| `influx` | `influx_live.sh` | alimenta o InfluxDB com NORI, xApp e campanhas (exige `deploy_observability.sh`, seção 2.7) |
| `grafana` | `grafana.sh` | port-forward do Grafana em http://localhost:3000 (idem) |

Para subir uma aba avulsa, no terminal que estiver aberto:

```bash
bash scripts/observe/abas.sh               # lista as abas (padrão e avulsas)
bash scripts/observe/abas.sh k8s           # roda a aba k8s neste terminal; Ctrl-C encerra
bash scripts/observe/abas.sh ric e2term    # argumentos depois do nome vão para o script (aqui, só o E2Term)
bash scripts/observe/k8s_live.sh           # equivalente: o script direto
bash scripts/observe/abas.sh abrir-wt k8s ric_nodes   # abas avulsas, cada uma numa aba do Windows Terminal
```

`deploy_observability.sh` e `deploy_rancher.sh` não são abas: instalam o InfluxDB e o Grafana (seção 2.7) e o
Rancher (seção 2.8).

### 1.3 Painel da malha fechada nativa (8 abas)

As 6 abas do painel padrão olham a bancada NORI (pod do NORI, stdout da kpm-probe, pods do RIC e do Non-RT RIC). Na
malha fechada nativa (ns-3 com o orquestrador por socket, docs/08; pré-registro 11), nada disso entra no laço e
elas ficam mudas. Este painel mostra os mesmos papéis a partir do que o orquestrador grava a cada janela
(`raw/closed_loop_log.jsonl` e `raw/e2_chain.jsonl` das execuções em curso), mais o grafo de conhecimento e o RIC,
cujo DBaaS é o SDL das execuções. As abas de visão só leem.

| Aba | Comando | O que mostra |
| :-- | :-- | :-- |
| `fila_impar` | `campanha_pr11.sh fila impar` | a fila de sementes ímpares da campanha, em primeiro plano (Ctrl-C para; a campanha é retomável) |
| `fila_par` | `campanha_pr11.sh fila par` | a fila de sementes pares, em primeiro plano |
| `cl_ran` | `cl_live.py ran` | por célula: potência ou dormindo, cota de PRB, ocupação, UEs e vazão; UEs sem conexão |
| `cl_rdl` | `cl_live.py rdl` | propostas por xApp, regra, selecionadas, recusas por motivo, resoluções (tipo, estratégia, nível N1/N2, motivo da rota), tempo de decisão e ações na RAN |
| `cl_grafo` | `cl_live.py grafo` | consultas e escritas no grafo por decisão, acumulado, contagem N1/N2 e motivo da rota (o N12G aparece com o critério do grafo desligado) |
| `cl_ric` | `cl_live.py ric` | pods do RIC (a cada mudança) e, no DBaaS do RIC, as chaves de cada execução no seu namespace do SDL (`cl-<run_id>`), por tipo |
| `cl_e2` | `cl_live.py e2` | E2 Setup, Subscription, Indications, Control, ACK ou Failure e o efeito da ação no KPM seguinte |
| `cl_a1` | `cl_live.py a1` | políticas A1 iniciais, mudanças de política, entregas da rApp e governança |

```bash
bash scripts/closed_loop/campanha_pr11.sh preparar     # proveniência, compilação única e port-forward ao DBaaS do RIC
bash scripts/observe/abas.sh fila_impar                # em um terminal; fila_par em outro
bash scripts/observe/abas.sh cl_rdl                    # cada visão em um terminal (cl_ran, cl_grafo, cl_ric, cl_e2, cl_a1)
bash scripts/observe/abas.sh abrir-wt $(bash scripts/observe/abas.sh malha)   # as 8 no Windows Terminal
bash scripts/closed_loop/campanha_pr11.sh estado       # execuções concluídas e em curso
```

## 2. Comandos de cada aba (para subir manualmente)

Abra um terminal Ubuntu por aba, entre na raiz do repositório e exporte o `KUBECONFIG` em cada um.

### 2.1 Execução NORI: o cenário rodando ao vivo

Para rodar um cenário com a saída ao vivo nesta mesma aba:

```bash
bash scripts/run_nori_scenario.sh S1 1001
```

Para só acompanhar (por exemplo, enquanto a campanha roda em outra aba):

```bash
bash scripts/observe/nori_live.sh
```

A aba mostra:

- a vazão por fatia a cada 2 s simulados (`[t = …] Per-Slice Performance Monitoring`, `Slice 0 (eMBB…)`, `Slice 1 (URLLC…)`);
- as linhas `[RDL-UE]`;
- o E2 Setup e a Subscription (`E2SimMod`, `SETUP`, `ubscription`);
- o recebimento do Control (`RICcontrol`);
- os marcos `=== [...]` do `run.sh`.

O `nori_live.sh` segue a execução mais recente até ela gravar `hashes.sha256` e então espera a próxima. Ele não reexibe uma execução já encerrada, a menos que você use `FOLLOW_LAST=1`. Para trocar o filtro, passe uma regex: `bash scripts/observe/nori_live.sh 'Slice|RICcontrol'`.

O comando manual equivalente, para uma execução em andamento:

```bash
kubectl -n ricsim exec deploy/nori-ns3 -- sh -c 'tail -F /workspace/runs/$(ls -t /workspace/runs | head -1)/logs/stdout.log'
```

### 2.2 Protocolo E2AP: tcpdump do pod direto para o tshark local

```bash
bash scripts/observe/e2ap_live.sh
```

O script passa o `tcpdump -i any -U -s 0 -w - sctp` do pod do NORI direto para o tshark local. O tshark decodifica E2AP na porta SCTP 36422 (`-o sctp.reassembly:TRUE -d sctp.port==36422,e2ap`) e imprime uma linha por mensagem:

- horário;
- sentido;
- procedimento (E2 Setup, RIC Subscription, Indication, RIC Control, ACK);
- RICrequestID (requestor/instance);
- RAN function (4 e 200 = KPM, 300 = RC).

Para usar outro executável: `TSHARK=/caminho/tshark bash scripts/observe/e2ap_live.sh`.

O comando manual equivalente:

```bash
kubectl -n ricsim exec -i deploy/nori-ns3 -- tcpdump -i any -U -s 0 -w - sctp 2>/dev/null \
  | ~/.local/tshark-4.2.2/root/usr/bin/tshark -l -n -r - -o sctp.reassembly:TRUE -d sctp.port==36422,e2ap -Y e2ap \
      -T fields -e frame.time -e sctp.dstport -e e2ap.procedureCode -e e2ap.ricRequestorID -e e2ap.ricInstanceID -e e2ap.ranFunctionID
```

A dissecação completa, com hashes, concordância com o tshark e papéis da cadeia, continua sendo feita depois, sobre o PCAP da execução (`scripts/certification/e2_pcap_dissect.py`). A aba ao vivo serve para acompanhar; não é evidência.

### 2.3 xApp: subscrição, KPM por UE, decisão do RDL-N1, Control e ACK

```bash
bash scripts/observe/xapp_live.sh                 # também cada Indication RMR: --indications
```

O script formata os eventos JSON da kpm-probe (`scripts/observe/format_xapp_events.py`) em linhas legíveis e coloridas:

- início da xApp (modo, commit do `src/`), registro no AppMgr, RMR pronto;
- RIC Subscription (HTTP do SubMgr e `SubscriptionId`) e Subscription Response do nó;
- `KPM nó`: PRBs usados e disponíveis, UEs ativos, RRC conectados;
- `KPM UEs`: UE, SST da fatia, PRBs, vazão e TBs;
- a decisão do RDL-N1: cenário, tipo de conflito → estratégia, propostas selecionadas, não atuáveis e não selecionadas;
- `RIC Control -> nó` (RICrequestID, função 300, teto por SST) e `RIC Control ACK do nó`, com a latência.

O comando manual equivalente:

```bash
kubectl -n ricxapp logs -f deploy/kpm-probe --since=1s | python3 -u scripts/observe/format_xapp_events.py
```

O arquivo completo de eventos fica no volume da xApp: `kubectl -n ricxapp exec deploy/kpm-probe -- tail -f /data/logs/kpm_probe_events.jsonl`.

### 2.4 RIC: E2Term, E2Mgr, SubMgr, RtMgr e o estado dos nós

```bash
bash scripts/observe/ric_live.sh                  # ou só alguns: bash scripts/observe/ric_live.sh e2term submgr
bash scripts/observe/ric_nodes.sh                 # estado: nós E2 no E2Mgr, subscrições no SubMgr, xApps no AppMgr
```

O `ric_live.sh` segue os logs dos quatro componentes, prefixa cada linha com o componente e filtra a mensageria RMR, as rotas e as subscrições. Ele descarta o polling REST da xApp ao E2Mgr, que de outra forma inundaria a aba a cada segundo.

O comando manual de um componente:

```bash
kubectl -n ricplt logs -f deploy/deployment-ricplt-e2term-alpha --since=5s | grep -E 'RIC_INDICATION|RIC_CONTROL|RIC_SUB|SETUP'
kubectl -n ricplt logs -f deploy/deployment-ricplt-submgr --since=5s | grep -E 'SubReq|SubResp|SubDel|REST'
kubectl -n ricplt logs -f deploy/deployment-ricplt-rtmgr --since=5s | grep -E 'Update Routes|Push policy|Endpoint'
```

O `ric_nodes.sh` consulta, a cada 3 s e de dentro do pod da xApp:

- o E2Mgr: nós, estado da conexão e RAN functions;
- o SubMgr: subscrições ativas, na porta 8088;
- o AppMgr: xApps registradas.

### 2.5 Kubernetes: pods e deployments ao vivo

```bash
bash scripts/observe/k8s_live.sh
```

O comando manual equivalente:

```bash
watch -n 2 'kubectl get deploy,statefulset,pods -n ricplt; kubectl get deploy,pods -n ricxapp; kubectl get deploy,pods -n ricsim; free -m'
```

### 2.6 Registro de UEs

```bash
bash scripts/observe/ue_live.sh
```

No build otimizado do ns-3, os `NS_LOG` desaparecem, e o NORI não imprime a conexão dos UEs. Por isso, a variante `nori-rc-slicing-flowmon`, gerada pelo entrypoint do chart `deploy/helm/nori-ns3`, liga callbacks aos traces RRC do 5G-LENA. Cada callback imprime uma linha `[RDL-UE]`:

| Trace | Linha |
| :-- | :-- |
| `NrGnbRrc/NewUeContext` | novo contexto no gNB (célula, RNTI) |
| `NrUeRrc/InitialCellSelectionEndOk` | seleção de célula pelo UE (IMSI, célula) |
| `NrGnbRrc/ConnectionEstablished` | conexão RRC confirmada no gNB (IMSI, célula, RNTI) |
| `NrUeRrc/ConnectionEstablished` | conexão RRC no UE |
| resumo a t = 0,3 s | UE i → IMSI, IP e fatia |

No início da execução, cada trace aparece como "conectado" ou "indisponível". Para mudar a variante, basta recompilá-la (cerca de 20 s, no próprio `run.sh`); o resto do ns-3 não muda.

### 2.7 InfluxDB e Grafana: séries das simulações

InfluxDB 2.7.4 e Grafana 12.3.1 rodam via Helm no namespace `monitoring`, com versões fixadas e cerca de 200 MB de memória no total. O InfluxDB guarda as séries no bucket `simulacoes` (org `rdl`, retenção de 90 dias, volume de 2 GiB). O Grafana lê o InfluxDB e mostra o dashboard "xApp RDL — simulações" com acesso anônimo somente de leitura.

| Peça | O que é | Onde |
| :-- | :-- | :-- |
| `deploy_observability.sh` | instala ou atualiza InfluxDB e Grafana | `scripts/observe/` |
| `influx_live.sh` | alimentador: lê NORI, xApp e campanhas e envia ao InfluxDB | `scripts/observe/` (chama `influx_feeder.py`) |
| `grafana.sh` | port-forward do Grafana para http://localhost:3000 | `scripts/observe/` |
| valores Helm e dashboard | `values-influxdb2.yaml`, `values-grafana.yaml`, `dashboards/rdl_simulacoes.json` | `deploy/helm/observability/` |

#### 2.7.1 Antes de começar

O WSL desliga sozinho quando nenhum terminal o usa, e com ele caem o k3s, o RIC, o NORI e o monitoramento. Deixe aberto um terminal do Windows (PowerShell) que mantém o Ubuntu ligado:

```powershell
wsl -d Ubuntu -- bash -c 'echo Mantendo o Ubuntu ligado; exec sleep infinity'
```

Confira disco e memória antes de instalar ou de rodar campanhas. O host tem 7,7 GB de RAM, e com o C: cheio o WSL dá erro de E/S (achado 50 de docs/07):

```powershell
Get-PSDrive C | Select-Object @{n='LivreGB';e={[math]::Round($_.Free/1GB,1)}}
```

```bash
free -m                                    # memória do WSL (limite de 5 GB)
kubectl -n monitoring get pods             # influxdb2-0 e grafana-... devem estar 1/1 Running
```

#### 2.7.2 Instalar ou atualizar (uma vez)

```bash
bash scripts/observe/deploy_observability.sh
```

O roteiro adiciona os repositórios Helm e baixa os charts `influxdata/influxdb2` 2.1.2 e `grafana/grafana` 10.5.15 para um cache local (`~/.cache/xapp-rdl/charts`, com até 5 tentativas). Depois instala os dois, publica o dashboard no ConfigMap `grafana-dash-rdl` e reinicia o Grafana para relê-lo. Rodar de novo é seguro: atualiza no lugar.

#### 2.7.3 Ligar: alimentador e Grafana (uma aba para cada)

```bash
bash scripts/observe/influx_live.sh       # alimentador; Ctrl-C encerra
bash scripts/observe/grafana.sh           # Grafana em http://localhost:3000; Ctrl-C encerra
```

Abra http://localhost:3000 no navegador do Windows (o WSL2 encaminha o `localhost`). No painel tmux (seção 1), as janelas 7 e 8 já rodam esses dois comandos.

O alimentador abre um port-forward para o InfluxDB, lê o token do Secret `influxdb2-auth` e envia os pontos novos a cada 2 s. Ele só lê: não altera o repositório nem o cluster. Cada linha da aba mostra quantos pontos foram enviados e qual execução está sendo lida, por exemplo `[14:40:53] 59 pontos | execução nori_S3_B3_smoke_seed9004`.

| Opção | Efeito |
| :-- | :-- |
| `--once` | envia campanhas e certificado uma vez e sai (carrega o histórico sem execução em andamento) |
| `--no-campaign` | não envia os vereditos das campanhas, só a execução corrente e a xApp |
| `--interval 5` | intervalo entre envios, em segundos (padrão 2) |
| `INFLUX_LOCAL_PORT=18090` | porta local do port-forward do InfluxDB (padrão 18086) |
| `GRAFANA_LOCAL_PORT=3001` | porta local do Grafana em `grafana.sh` (padrão 3000) |

Exemplo: `INFLUX_LOCAL_PORT=18090 bash scripts/observe/influx_live.sh --no-campaign --interval 5`.

#### 2.7.4 Conferir que está funcionando

```bash
kubectl -n monitoring get pods                                            # os dois pods 1/1 Running
curl -s http://localhost:3000/api/health                                  # Grafana: "database": "ok"
curl -s http://localhost:3000/api/datasources/uid/influxdb-rdl/health     # Grafana -> InfluxDB: "datasource is working"
curl -s "http://localhost:3000/api/search?type=dash-db"                   # dashboard "xApp RDL — simulações" (uid xapp-rdl-sim)
```

Medições presentes no InfluxDB, pelo CLI `influx` de dentro do pod:

```bash
TOK=$(kubectl -n monitoring get secret influxdb2-auth -o jsonpath='{.data.admin-token}' | base64 -d)
kubectl -n monitoring exec influxdb2-0 -- influx query --org rdl --token "$TOK" --raw \
  'import "influxdata/influxdb/schema" schema.measurements(bucket:"simulacoes", start:-30d)'
```

O esperado é `campanha_execucao`, `certificado`, `nori_slice`, `xapp_control`, `xapp_control_outcome`, `xapp_indication`, `xapp_kpm_node` e `xapp_kpm_ue`, além de `xapp_decision` depois de execuções com decisão registrada.

#### 2.7.5 Ver uma execução no dashboard

Os pontos usam a hora da simulação, não a hora do envio. Para uma execução em andamento, use "Last 15 minutes". Para uma execução antiga, escolha o horário dela no seletor de tempo e a execução na variável **Execução**, no alto da página. Pela URL, os horários vão em milissegundos desde 1970:

```bash
date -d '2026-11-09 14:39:30' +%s000      # hora local -> milissegundos
# http://localhost:3000/d/xapp-rdl-sim/xapp-rdl-e28094-simulacoes?from=<ms>&to=<ms>&var-run=<execução>
```

O dashboard tem três blocos:

- **Execução NORI ao vivo:** vazão e atraso por fatia, e a execução escolhida com o tempo simulado no eixo X, onde a queda da fatia restrita aparece no instante de aplicação do Control.
- **xApp:** KPM do nó, Indications por 10 s, latência do ACK e tabela dos RIC Control. O Control também aparece como anotação nos gráficos.
- **Campanhas e certificação:** gates do certificado, vereditos por baseline e regra, URLLC antes, depois e prevista, e as execuções mais recentes.

Os painéis de RIC Control ficam vazios em execuções sem Control, como as execuções curtas de verificação (`*_smoke_*`).

#### 2.7.6 O que o alimentador envia

| Measurement | Fonte | Campos principais | Tags |
| :-- | :-- | :-- | :-- |
| `nori_slice` | `raw/slice_series.csv` da execução NORI corrente | `throughput_mbps`, `delay_ms` | `run`, `scenario`, `baseline`, `condition`, `seed`, `ue`, `sst`, `slice` |
| `xapp_kpm_node` | eventos `kpm` da kpm-probe | `prb_used_dl`, `prb_avail_dl`, UEs ativos | `run` |
| `xapp_kpm_ue` | eventos `kpm` da kpm-probe | PRBs por UE | `run`, `ue`, `sst` |
| `xapp_indication` | `rmr_message` (RIC Indication) | `count`, `length` | `run` |
| `xapp_control` | `control_request` | cotas por fatia, ordem do Control (B0), intervalo do par KPM | `run`, `source`, `rmr_ok` |
| `xapp_control_outcome` | `control_outcome` | latência e correlação do ACK | `run`, `outcome` |
| `xapp_decision` | `control_decision` | decisão do RDL-N1 | `run`, `source` |
| `campanha_execucao` | `slice_effect*.json` e manifestos (histórico completo na primeira passada) | `verdict_code`, `embb_before_mbps`, `embb_after_mbps`, `urllc_before_mbps`, `urllc_after_mbps`, `urllc_predicted_mbps` | `run`, `rule`, `verdict` |
| `certificado` | certificado mais recente | `certified`, `verdict_code`, `reason` | `gate`, `verdict`, `certificate` |

#### 2.7.7 Consultar o InfluxDB pela linha de comando

Com `TOK` definido como na seção 2.7.4:

```bash
# vazão média por fatia de uma execução
kubectl -n monitoring exec influxdb2-0 -- influx query --org rdl --token "$TOK" \
  'from(bucket:"simulacoes") |> range(start:-30d)
   |> filter(fn:(r)=> r._measurement=="nori_slice" and r.run=="nori_S3_B3_smoke_seed9004" and r._field=="throughput_mbps")
   |> group(columns:["slice"]) |> mean()'

# quantas execuções em cada veredito, por regra
kubectl -n monitoring exec influxdb2-0 -- influx query --org rdl --token "$TOK" \
  'from(bucket:"simulacoes") |> range(start:-30d)
   |> filter(fn:(r)=> r._measurement=="campanha_execucao" and r._field=="verdict_code")
   |> group(columns:["rule","verdict"]) |> count()'

# buckets e retenção
kubectl -n monitoring exec influxdb2-0 -- influx bucket list --org rdl --token "$TOK"
```

#### 2.7.8 Credenciais

```bash
kubectl -n monitoring get secret influxdb2-auth -o jsonpath='{.data.admin-password}' | base64 -d   # InfluxDB, usuário admin
kubectl -n monitoring get secret influxdb2-auth -o jsonpath='{.data.admin-token}'    | base64 -d   # token da API do InfluxDB
kubectl -n monitoring get secret grafana        -o jsonpath='{.data.admin-password}' | base64 -d   # Grafana, usuário admin
```

Para ler o dashboard não é preciso entrar, porque o acesso anônimo é de leitura. A senha do Grafana só é necessária para editar painéis.

#### 2.7.9 Mudar o dashboard

O JSON é gerado; não edite `rdl_simulacoes.json` à mão.

```bash
python3 scripts/observe/make_grafana_dashboard.py      # regenera deploy/helm/observability/dashboards/rdl_simulacoes.json
bash scripts/observe/deploy_observability.sh           # republica o ConfigMap e reinicia o Grafana
```

#### 2.7.10 Desligar e remover

Para desligar, tecle Ctrl-C nas abas do alimentador e do Grafana. Os pods continuam no cluster, com os dados.

```bash
helm -n monitoring uninstall grafana influxdb2         # remove os dois
kubectl -n monitoring delete pvc influxdb2             # apaga também os dados do InfluxDB (permanente)
```

#### 2.7.11 Problemas comuns

| Sintoma | Causa provável | O que fazer |
| :-- | :-- | :-- |
| http://localhost:3000 não abre | aba do `grafana.sh` fechada, ou WSL desligado | deixe aberto o terminal da seção 2.7.1 e rode `bash scripts/observe/grafana.sh` |
| `kubectl` sem resposta ou "Input/output error" | o WSL caiu ou o C: lotou | confira o C: (seção 2.7.1); com o C: perto de zero, rode `wsl --shutdown` e libere espaço antes de religar (achado 50) |
| painéis com "No data" | janela de tempo errada: os pontos usam a hora da simulação | escolha o horário da execução (seção 2.7.5) |
| só os painéis de RIC Control vazios | a execução não teve Control | normal em execuções curtas de verificação |
| alimentador mostra "falha ao enviar" | o port-forward do InfluxDB caiu (pod reiniciado) | Ctrl-C e rode `influx_live.sh` de novo; ele reabre o port-forward |
| "address already in use" na porta 3000 ou 18086 | um port-forward antigo ainda está aberto | feche a aba antiga ou use `GRAFANA_LOCAL_PORT` / `INFLUX_LOCAL_PORT` |
| `influxdb2-0` ou `grafana` não ficam prontos depois de religar o WSL | o k3s ainda está subindo | `kubectl -n monitoring get pods -w` e espere 1/1; o RIC também precisa voltar (achado 51 e docs/04 §9) |

### 2.8 Rancher (opcional, fora deste WSL)

**Não instale o Rancher no WSL da bancada.** Na tentativa de 2026-11-09 (cert-manager v1.14.7 + Rancher 2.8.5), a máquina virtual do WSL reiniciou durante o download e a descompactação da imagem do Rancher (cerca de 1,4 GB). A causa foi o disco C: do Windows, que guarda o `ext4.vhdx` do Ubuntu e estava praticamente cheio: o `.vhdx` cresceu até esgotar o C:, e o WSL passou a dar erro de E/S. Os 7,7 GB de RAM do host agravam o problema. A queda derrubou o RIC, o NORI e a xApp, e a recuperação foi manual (achado 50 de docs/07). O Rancher e o cert-manager foram removidos. Para acompanhar a bancada, use as abas da seção 2 e o Grafana da seção 2.7.

O roteiro continua no repositório para um ambiente com folga (outra máquina, ou um WSL com 8 GB ou mais), onde o Rancher roda e importa o cluster k3s:

```bash
free -m                                                    # o roteiro exige 4,5 GB livres (MemAvailable)
bash scripts/observe/deploy_rancher.sh                     # instala ou atualiza: cert-manager v1.14.7 + Rancher 2.8.5, uma réplica, limite de 1,25 GiB
kubectl -n cattle-system port-forward svc/rancher 8443:443 # https://localhost:8443 (certificado autoassinado)
kubectl -n cattle-system get secret bootstrap-secret -o jsonpath='{.data.bootstrapPassword}' | base64 -d   # senha inicial
bash scripts/observe/deploy_rancher.sh --uninstall         # remove Rancher e cert-manager
```

- O chart do Rancher 2.8.x é o último que aceita o Kubernetes da bancada (k3s v1.26).
- Sem memória suficiente, o roteiro para sem instalar nada (código de saída 3) e mostra quanto há livre. O limite pode ser mudado com `MIN_FREE_MB=<MB>`, mas abaixo de 4.500 MB a bancada corre o risco de cair de novo.

Para conferir que o Rancher não está no cluster da bancada:

```bash
kubectl get ns | grep -E 'cattle|cert-manager|fleet' || echo "Rancher ausente"
helm list -A | grep -E 'rancher|cert-manager' || echo "nenhum release do Rancher"
```

### 2.9 RDL: pipeline de decisão

```bash
bash scripts/observe/rdl_live.sh                 # ou: bash scripts/observe/abas.sh rdl
bash scripts/observe/rdl_live.sh --kpm-cada 5    # percepção (KPM) a cada 5 s, em vez de 1 s
```

Lê o stdout da kpm-probe (`ricxapp`) e o formata com `format_rdl_pipeline.py`, uma linha por etapa:

- PERCEPÇÃO (KPM recebido);
- PROPOSTA (xApp, parâmetro, valor, prioridade);
- CONFLITO (tipo, estratégia, nível);
- SAFETY (proposta bloqueada pelo Safety Guard);
- REFINAMENTO;
- DECISÃO (selecionada e cotas);
- CORTE (propostas não selecionadas, com o motivo);
- AÇÃO RAN (RIC Control enviado, com o tempo percepção→ação);
- ACK;
- A1 (política recebida do Non-RT RIC);
- RDL (decisão formalizada).

Reconecta sozinho quando o pod da kpm-probe reinicia.

### 2.10 KPM e cotas

```bash
bash scripts/observe/kpm_cotas_live.sh           # ou: bash scripts/observe/abas.sh kpm
```

Quadro redesenhado a cada 2 s (`painel_kpm_cotas.py`) com todas as medidas do evento `kpm` da kpm-probe:

- do nó: PRBs, PEE e fila do RLC;
- por UE: RSRP por célula, RSRQ, SINR, vazão entregue, atraso e descarte do RLC.

Mostra também as cotas de PRB por fatia em vigor na RAN, do último RIC Control com ACK. As medidas vêm do patch
0005 do NORI (docs/09 §A.5).

### 2.11 rApps e A1 (Non-RT RIC)

```bash
bash scripts/observe/rapps_live.sh               # ou: bash scripts/observe/abas.sh rapps
```

Mostra os pods do `nonrtric` e os logs ao vivo, com a origem de cada linha:

- `[a1pms]`: sincronização com o RIC e PUT das políticas;
- `[Resource_Optimizer_GR]`: políticas 20001, 21000 e 21001;
- `[governanca]`: política 20000;
- `[A1->RDL]`: políticas que a RDL recebeu e aplicou.

O laço Non-RT está fechado quando os três aparecem em sequência: o rApp publica com HTTP 201/200, o A1-PMS tem o
`ric1` AVAILABLE e a RDL registra `a1_policy` com `applied: true`. O passo 6 de `bash scripts/bancada_ordem.sh
verificar` confere isso antes de cada execução (docs/07, achado 82).

## 3. Campanha NORI: S0–S8 × 5 sementes, com a cadeia certificada

```bash
bash scripts/run_nori_campaign.sh                                          # 45 execuções, ~3 min cada (~2,5 h)
bash scripts/run_nori_campaign.sh --scenarios "S1 S7" --seeds "1001 1002"  # subconjunto
bash scripts/run_nori_campaign.sh --no-deploy                              # reaproveita a xApp já implantada
bash scripts/run_nori_campaign.sh --tag _bw50 --args "--bandwidth=50e6"   # outra condição do cenário (run_id nori_<S>_B3_bw50_seed<N>)
bash scripts/run_nori_campaign.sh --scenarios S8 --baselines "B0 B1 B2 B3" --seeds "$(seq -s ' ' 5001 5030)"   # campanha do G5
```

O script:

1. implanta a kpm-probe em modo `catalog`, com o `src/` e o catálogo do commit atual (`scripts/deploy_kpm_probe.sh` recusa alterações não commitadas);
2. roda cada cenário × semente com `scripts/run_nori_scenario.sh`. Execuções que já existem são puladas, então a campanha é retomável;
3. no fim, roda o certificador (`scripts/certification/certify_chain.py`) e o resumo (`scripts/certification/nori_campaign_summary.py`), que grava `reports/nori/resumo_campanha_nori_<UTC>.md`.

O resumo tem uma linha por execução, com:

- os papéis da cadeia no PCAP;
- a concordância com o tshark;
- as Indications casadas com a xApp;
- as estratégias do RDL-N1;
- o que foi atuado e o que não foi atuável;
- o veredito do efeito na RAN.

Ele traz também uma tabela por cenário.

Cada execução fica em três lugares:

- `experiments/runs/nori_<S>_B3_seed<semente>/`: manifesto, PCAP, FlowMonitor, `slice_series.csv` e hashes;
- `experiments/xapp_logs/<run>/`: eventos da xApp recortados;
- `experiments/e2_dissection/<run>/`: dissecação E2 e `slice_effect.json`.

Na bancada NORI, o baseline padrão é o B3 (RDL-N1 real). Para a campanha do G5, a xApp também decide como B0 (sem coordenação: toda proposta atuável vai à RAN na ordem de chegada, vale a última), B1 (FIFO por alvo) e B2 (prioridade estática por alvo), com a mesma semântica da pilha nativa (`src/closed_loop/catalog_loop.decide_baseline`). O baseline é escolhido com `--baselines` ou `BASELINE=B0..B3`, gravado em `/data/rdl_baseline` e no `run_id` (`nori_<S>_<B>_seed<N>`). A fonte da decisão registrada é `BASELINE_B0`, `BASELINE_B1`, `BASELINE_B2` ou `H_RDL` ([pré-registro do G5](preregistros/07_campanha_g5_s8.md)).

Para acompanhar a campanha ao vivo, abra o painel (seção 1) ou as abas da seção 2. Rode a campanha em primeiro plano em uma delas.

## 4. Campanha nativa: S0–S7 × B0–B3 × 5 sementes, seguida de análise, certificação e relatório

```bash
bash scripts/run_native_campaign.sh                               # 160 execuções
bash scripts/run_native_campaign.sh --seeds 1001-1002 --jobs 1
```

O script ativa o venv (`$VENV`, padrão `~/.venvs/xapp-rdl`, ver docs/04) e roda, em sequência:

1. `scripts/certification/run_conflict_campaign.py`: as execuções, mostrando ao vivo as linhas `[RDL-ACT]` (cada ação aplicada na RAN) e `[RDL-KPI]` (vazão e atraso por segundo simulado), com o run_id;
2. `scripts/certification/analyze_conflict_runs.py`: a análise de conflitos;
3. `scripts/certification/certify_chain.py`: a certificação (só G0 é avaliável sem E2);
4. `scripts/certification/generate_campaign_report.py`: o relatório.

A campanha é retomável.

## 5. Certificação

```bash
python3 scripts/certification/certify_chain.py          # certificado em reports/certification/certificate_<UTC>.{json,md}
```

| Gate | Fonte |
| :-- | :-- |
| G0 | execuções nativas e NORI com manifesto e hashes íntegros |
| G1 | KPM_t0 e Subscription no PCAP de uma execução NORI |
| G3 | RIC Control e ACK no PCAP, enviados e recebidos pela xApp |
| G4 | cadeia completa, decisão `H_RDL` cujas entradas incluem o KPM_t0, e efeito na RAN `CONSISTENT`: regra v6 (previsão relativa) nas execuções iniciadas depois do pré-registro v6; regra v5 nas anteriores, sem efeito retroativo |
| G5 | ≥ 30 (cenário, semente) pareados nos quatro baselines B0–B3, cada um com cadeia E2 completa, Control decidido pelo próprio baseline e disparado pelo KPM_t0 (só bancada NORI) |

## 6. Limites

- O NORI tem um único gNB e só atua cota de PRB por fatia. Nos cenários que dependem de potência, handover ou de vários gNBs (S3, S4, S5), ou nas propostas desse tipo dos demais cenários, a decisão do RDL-N1 é registrada, mas não há efeito na RAN para medir.
- A decisão é única por execução: não há rearbitragem periódica, como no cronograma da pilha nativa.
- A previsão de efeito usa a curva v5 (teto → vazão, `experiments/calibration/slice_cap_curve_v5.json`), calibrada com 2 UEs e tráfego de 300 Mb/s. Fora dessa configuração, o veredito de efeito não vale.

