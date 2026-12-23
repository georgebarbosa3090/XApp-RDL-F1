# 05 — Observabilidade e campanhas

Como acompanhar uma execução ao vivo no terminal do Ubuntu (WSL), rodar as campanhas (NORI, com E2 real, e nativa) e certificar o resultado. Todos os comandos rodam na raiz do repositório:

```bash
cd <raiz-do-repositório>          # ex.: o caminho /mnt/c/... do clone no WSL
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
```

Pré-requisitos: RIC O-RAN SC Release J em `ricplt`/`ricxapp`, bancada NORI em `ricsim`, tshark 4.2.2 local ([04](04_instalacao_e_operacao.md)) e `tmux` para o painel.

> Texto resumido em 2026-12-15; a versão completa, com o comando manual equivalente de cada aba, está no histórico do git (commit `9b153425`).

## 1. Painel padrão de 6 abas e abas avulsas

Cada aba é um shell de `scripts/observe/`. O catálogo [`abas.sh`](../scripts/observe/abas.sh) define o **painel padrão**, que mostra a cadeia inteira de uma execução em malha fechada; as outras são **avulsas**.

### 1.1 Painel padrão (6 abas)

| Aba | Script | O que mostra |
| :-- | :-- | :-- |
| `nori` | `nori_live.sh` | execução NORI corrente: vazão por fatia, `[RDL-UE]`, E2 Setup, Subscription e Control recebido |
| `rdl` | `rdl_live.sh` | pipeline da RDL: percepção, propostas, conflitos, Safety Guard, refinamento, decisão, cortes, ação na RAN e ACK, com o tempo percepção→ação |
| `kpm` | `kpm_cotas_live.sh` | medidas KPM do nó e por UE (RSRP, RSRQ, SINR, vazão entregue, fila e atraso do RLC, descarte, PEE) e cotas de PRB em vigor |
| `ric` | `ric_live.sh` | logs filtrados de E2Term, E2Mgr, SubMgr e RtMgr (RMR, rotas, subscrições) |
| `rapps` | `rapps_live.sh` | Non-RT RIC: A1-PMS, rApps RO e governança, e as políticas A1 aplicadas pela RDL |
| `e2ap` | `e2ap_live.sh` | E2AP decodificado ao vivo pelo tshark (Setup, Subscription, Indication, Control, ACK) |

```bash
bash scripts/observe/panel.sh            # tmux no Ubuntu do WSL: janela 0 = campanha, 1–6 = abas; Ctrl-b <n>; Ctrl-b d sai
bash scripts/observe/panel.sh completo   # padrão + todas as avulsas (influx e grafana só com o monitoramento instalado)
bash scripts/observe/panel.sh rdl kpm    # só as abas escolhidas
bash scripts/observe/abas.sh abrir-wt    # Windows Terminal (a partir do WSL): uma aba do Windows por aba
```

Para encerrar o painel tmux: `tmux kill-session -t rdl`.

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

```bash
bash scripts/observe/abas.sh               # lista as abas (padrão e avulsas)
bash scripts/observe/abas.sh k8s           # roda a aba k8s neste terminal; Ctrl-C encerra
bash scripts/observe/abas.sh ric e2term    # argumentos depois do nome vão para o script (aqui, só o E2Term)
bash scripts/observe/k8s_live.sh           # equivalente: o script direto
bash scripts/observe/abas.sh abrir-wt k8s ric_nodes   # abas avulsas, cada uma numa aba do Windows Terminal
```

### 1.3 Painel da malha fechada nativa (8 abas)

Na malha fechada nativa (ns-3 com o orquestrador por socket, [08](08_malha_fechada.md)), as abas da bancada ficam mudas. Este painel lê o que o orquestrador grava a cada janela (`raw/closed_loop_log.jsonl` e `raw/e2_chain.jsonl`). As abas de visão só leem.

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

## 2. O que cada aba mostra

Todas sobem com `bash scripts/observe/abas.sh <aba>`. A aba ao vivo serve para acompanhar; não é evidência. A dissecação com hashes é feita depois, sobre o PCAP da execução (`scripts/certification/e2_pcap_dissect.py`).

### 2.1 Execução NORI (`nori`)

Segue a execução mais recente até ela gravar `hashes.sha256` e espera a próxima. `FOLLOW_LAST=1` reexibe uma já encerrada, e uma regex troca o filtro: `bash scripts/observe/nori_live.sh 'Slice|RICcontrol'`. Para rodar um cenário com a saída na própria aba: `bash scripts/run_nori_scenario.sh S1 1001`.

### 2.2 Protocolo E2AP (`e2ap`)

Passa o `tcpdump` do pod do NORI direto para o tshark local: horário, sentido, procedimento, RICrequestID e RAN function (4 e 200 = KPM, 300 = RC). Outro executável: `TSHARK=/caminho/tshark`.

### 2.3 xApp (`xapp`)

Eventos da kpm-probe formatados: subscrição, KPM por UE, decisão, Control e ACK com a latência. `--indications` mostra cada Indication RMR. O arquivo completo fica no volume da xApp: `kubectl -n ricxapp exec deploy/kpm-probe -- tail -f /data/logs/kpm_probe_events.jsonl`.

### 2.4 RIC (`ric` e `ric_nodes`)

`ric_live.sh` segue E2Term, E2Mgr, SubMgr e RtMgr, filtrando RMR, rotas e subscrições (só alguns: `bash scripts/observe/ric_live.sh e2term submgr`). `ric_nodes.sh` consulta, a cada 3 s, os nós no E2Mgr, as subscrições no SubMgr (porta 8088) e as xApps no AppMgr.

### 2.5 Kubernetes (`k8s`)

Deployments, statefulsets e pods de `ricplt`, `ricxapp` e `ricsim`.

### 2.6 Registro de UEs (`ues`)

O build otimizado do ns-3 não tem `NS_LOG`. Por isso, a variante `nori-rc-slicing-flowmon` imprime linhas `[RDL-UE]` a partir dos traces RRC: contexto no gNB, seleção de célula, conexão RRC e, em t = 0,3 s, o resumo UE → IMSI, IP e fatia.

### 2.7 InfluxDB e Grafana (`influx` e `grafana`)

InfluxDB 2.7.4 e Grafana 12.3.1 rodam via Helm no namespace `monitoring`, com cerca de 200 MB de memória no total. As séries ficam no bucket `simulacoes` (org `rdl`, retenção de 90 dias), e o dashboard "xApp RDL — simulações" tem acesso anônimo de leitura.

```bash
bash scripts/observe/deploy_observability.sh   # instala ou atualiza (pode repetir)
bash scripts/observe/influx_live.sh            # alimentador; Ctrl-C encerra
bash scripts/observe/grafana.sh                # http://localhost:3000; Ctrl-C encerra
```

O WSL desliga quando nenhum terminal o usa. Deixe um PowerShell aberto com:

```powershell
wsl -d Ubuntu -- bash -c 'echo Mantendo o Ubuntu ligado; exec sleep infinity'
```

Opções do alimentador e do Grafana:

| Opção | Efeito |
| :-- | :-- |
| `--once` | envia campanhas e certificado uma vez e sai (carrega o histórico sem execução em andamento) |
| `--no-campaign` | não envia os vereditos das campanhas, só a execução corrente e a xApp |
| `--interval 5` | intervalo entre envios, em segundos (padrão 2) |
| `INFLUX_LOCAL_PORT=18090` | porta local do port-forward do InfluxDB (padrão 18086) |
| `GRAFANA_LOCAL_PORT=3001` | porta local do Grafana em `grafana.sh` (padrão 3000) |

**Ver uma execução.** Os pontos usam a hora da simulação, não a do envio: para uma execução antiga, escolha o horário dela no seletor de tempo e a execução na variável **Execução**.

**O que o alimentador envia:**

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

**Credenciais:** no Secret `influxdb2-auth` (InfluxDB, `admin-password` e `admin-token`) e no Secret `grafana` (`admin-password`), namespace `monitoring`. A senha do Grafana só é necessária para editar painéis.

**Mudar o dashboard.** O JSON é gerado; não o edite à mão. Rode `python3 scripts/observe/make_grafana_dashboard.py` e depois `deploy_observability.sh`.

**Remover:**

```bash
helm -n monitoring uninstall grafana influxdb2         # remove os dois
kubectl -n monitoring delete pvc influxdb2             # apaga também os dados do InfluxDB (permanente)
```

**Problemas comuns:**

| Sintoma | Causa provável | O que fazer |
| :-- | :-- | :-- |
| http://localhost:3000 não abre | aba do `grafana.sh` fechada, ou WSL desligado | deixe aberto o terminal da seção 2.7 e rode `bash scripts/observe/grafana.sh` |
| `kubectl` sem resposta ou "Input/output error" | o WSL caiu ou o C: lotou | confira o C: (seção 2.7); com o C: perto de zero, rode `wsl --shutdown` e libere espaço antes de religar (achado 50) |
| painéis com "No data" | janela de tempo errada: os pontos usam a hora da simulação | escolha o horário da execução (seção 2.7) |
| só os painéis de RIC Control vazios | a execução não teve Control | normal em execuções curtas de verificação |
| alimentador mostra "falha ao enviar" | o port-forward do InfluxDB caiu (pod reiniciado) | Ctrl-C e rode `influx_live.sh` de novo; ele reabre o port-forward |
| "address already in use" na porta 3000 ou 18086 | um port-forward antigo ainda está aberto | feche a aba antiga ou use `GRAFANA_LOCAL_PORT` / `INFLUX_LOCAL_PORT` |
| `influxdb2-0` ou `grafana` não ficam prontos depois de religar o WSL | o k3s ainda está subindo | `kubectl -n monitoring get pods -w` e espere 1/1; o RIC também precisa voltar (achado 51 e docs/04 §9) |

### 2.8 Rancher (opcional, fora deste WSL)

**Não instale o Rancher no WSL da bancada.** Em 2026-11-09, a instalação encheu o disco C: e derrubou o RIC, o NORI e a xApp (achado 50 de [07](07_certificacao_e_achados.md)). O roteiro `scripts/observe/deploy_rancher.sh` continua no repositório para um ambiente com folga: exige 4,5 GB de memória livre e remove tudo com `--uninstall`.

### 2.9 RDL: pipeline de decisão (`rdl`)

Uma linha por etapa: percepção, proposta, conflito, Safety Guard, refinamento, decisão, corte (com o motivo), ação na RAN (com o tempo percepção→ação), ACK e política A1. `--kpm-cada 5` mostra o KPM a cada 5 s, em vez de 1 s.

### 2.10 KPM e cotas (`kpm`)

Quadro redesenhado a cada 2 s com as medidas do nó (PRBs, PEE, fila do RLC) e por UE (RSRP, RSRQ, SINR, vazão entregue, atraso e descarte), mais as cotas em vigor, do último RIC Control com ACK. As medidas vêm do patch 0005 do NORI ([09 §A.5](09_bancada_nori.md)).

### 2.11 rApps e A1 (Non-RT RIC)

```bash
bash scripts/observe/rapps_live.sh               # ou: bash scripts/observe/abas.sh rapps
```

Mostra os pods do `nonrtric` e os logs ao vivo, com a origem de cada linha:

- `[a1pms]`: sincronização com o RIC e PUT das políticas;
- `[RO]`: políticas 20001, 21000 e 21001;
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
O script implanta a kpm-probe em modo `catalog` com o `src/` do commit atual (recusa alterações não commitadas), roda cada cenário × semente e, no fim, certifica e grava `reports/nori/resumo_campanha_nori_<UTC>.md`. Execuções que já existem são puladas, então a campanha é retomável.

Cada execução fica em três lugares:

- `experiments/runs/nori_<S>_<B>_seed<N>/`: manifesto, PCAP, FlowMonitor, `slice_series.csv` e hashes;
- `experiments/xapp_logs/<run>/`: eventos da xApp recortados;
- `experiments/e2_dissection/<run>/`: dissecação E2 e `slice_effect.json`.

O baseline padrão é o B3. B0, B1 e B2 têm a mesma semântica da pilha nativa e são escolhidos com `--baselines` ou `BASELINE=B0..B3`; a fonte da decisão registrada é `BASELINE_B0`, `BASELINE_B1`, `BASELINE_B2` ou `H_RDL` (pré-registro do G5, fora do repositório).

## 4. Campanha nativa: S0–S7 × B0–B3 × 5 sementes, seguida de análise, certificação e relatório

```bash
bash scripts/run_native_campaign.sh                               # 160 execuções
bash scripts/run_native_campaign.sh --seeds 1001-1002 --jobs 1
```

O script ativa o venv (`$VENV`, padrão `~/.venvs/xapp-rdl`) e roda, em sequência, `run_conflict_campaign.py`, `analyze_conflict_runs.py`, `certify_chain.py` (só G0 é avaliável sem E2) e `generate_campaign_report.py`, todos em `scripts/certification/`. É retomável.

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
- A previsão de efeito usa a curva v5 (teto → vazão, `slice_cap_curve_v5.json`, fora do repositório desde 2026-12-23: informe o caminho em `CURVE`; sem ela, o coletor não faz a previsão), calibrada com 2 UEs e tráfego de 300 Mb/s. Fora dessa configuração, o veredito de efeito não vale.
