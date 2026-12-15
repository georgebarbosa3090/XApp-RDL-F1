# 04 — Instalação e operação

Este documento reúne: [Parte A — Implantação da bancada completa em servidor](#parte-a--implantação-da-bancada-completa-em-servidor); [Parte B — Comandos para rodar no servidor](#parte-b--comandos-para-rodar-no-servidor); [Parte C — Bancada em k3s ou em Kubernetes (kubeadm): duas modalidades de cluster](#parte-c--bancada-em-k3s-ou-em-kubernetes-kubeadm-duas-modalidades-de-cluster).

Como preparar o ambiente, executar cenários e experimentos, rodar campanhas, certificar a evidência e implantar a bancada NORI. O que cada componente faz e como eles se registram está em [01](01_componentes_e_fluxos.md); os resultados, em [06](06_metodologia_e_resultados.md). Os comandos foram usados neste projeto em Windows 11 com WSL2 (Ubuntu 24.04).

## 1. Ambiente

| Item | Valor usado |
| :-- | :-- |
| Sistema | Windows 11 + WSL2 Ubuntu 24.04 (GCC 13.3, CMake 3.28) |
| Memória do WSL | 5 GB (`%UserProfile%\.wslconfig`: `[wsl2]` / `memory=5GB`; era 4,5 GB até 2026-11-08, quando a pilha RIC + NORI passou a rodar) |
| Python | 3.10+ com [`uv`](https://docs.astral.sh/uv/) |
| Git | Git para Windows (o Git Bash também é usado por ferramentas de automação) |
| Espaço em disco | ≥ 5 GB livres no disco do repositório e do WSL |

Depois de alterar o `.wslconfig`, aplique com `wsl --shutdown` (encerra tudo o que roda no WSL).

```bash
git clone https://github.com/georgebarbosa3090/XApp-RDL-F1.git
cd XApp-RDL-F1
uv sync --extra test --extra oran
uv run pytest -q
```

**Os testes e os executores de experimento usam o SDL real:** um DBaaS do O-RAN SC acessível por `DBAAS_SERVICE_HOST` e `DBAAS_SERVICE_PORT` (doc 02 §2). Sem ele, o pytest para na partida. Cada teste grava num namespace próprio do SDL e o apaga no fim.

Há dois jeitos de ter o DBaaS, e um ajuste para o Python 3.12:

- **Docker, como o CI:** a mesma imagem do Release J com o `redis.conf` do ConfigMap da plataforma (`deploy/ric/dbaas/redis.conf`, que carrega o módulo `exstrings`).

  ```bash
  docker run -d --name dbaas -p 127.0.0.1:6379:6379 -v "$PWD/deploy/ric/dbaas:/conf:ro" \
    nexus3.o-ran-sc.org:10002/o-ran-sc/ric-plt-dbaas:0.6.4 redis-server /conf/redis.conf
  export DBAAS_SERVICE_HOST=127.0.0.1 DBAAS_SERVICE_PORT=6379
  ```

  A configuração vai em `/conf`, como no StatefulSet do DBaaS da bancada (o post-renderer `deploy/ric/helm-postrenderer/` a move para lá). Com o arquivo montado dentro de `/data`, o contêiner sai na partida.

- **Cluster, sem Docker:** uma cópia do pod do DBaaS da plataforma num namespace à parte (`rdl-testes`), acessada por `port-forward`. Assim os testes não escrevem no DBaaS do RIC da bancada.

  ```bash
  kubectl -n rdl-testes port-forward pod/dbaas-teste 16379:6379 &
  export DBAAS_SERVICE_HOST=127.0.0.1 DBAAS_SERVICE_PORT=16379
  ```

- **Python 3.12:** o `ricsdl` 3.1.3 fixa o `hiredis==2.0.0`, que não tem wheel para essa versão. Instale o `ricsdl` sem dependências e o `redis` à parte: `uv pip install --no-deps ricsdl==3.1.3` e `uv pip install redis==4.3.6`. O `hiredis` é só um acelerador opcional do `redis`.

## 2. Pilha nativa: ns-3.48 + 5G-LENA v5.1

Usada pelos cenários de conflito S0–S7. Não tem E2. Instalação com versões fixadas, sem `sudo` (as dependências de compilação do Ubuntu já precisam estar presentes: `build-essential`, `cmake`, `ninja-build`, `libsqlite3-dev`, `libboost-dev`; `libeigen3-dev` habilita MIMO no 5G-LENA):

```bash
mkdir -p ~/ns3-oran-workspace && cd ~/ns3-oran-workspace
git clone --branch ns-3.48 --depth 1 https://gitlab.com/nsnam/ns-3-dev.git ns-3-oran
git clone --branch v5.1 --depth 1 https://gitlab.com/cttc-lena/nr.git ns-3-oran/contrib/nr
cd ns-3-oran
./ns3 configure -d optimized --disable-examples --disable-tests --disable-werror
./ns3 build -j3        # ~16 min (medido com 4,5 GB); mais processos podem estourar a memória
```

O 5G-LENA v5.1 declara compatibilidade com ns-3.48 (`contrib/nr/RELEASE_NOTES.md`). Commits usados: ns-3 `d2add90`, nr `cedcead`.

> `scripts/setup_ns3.sh` (legado) usa `sudo apt`, recai na branch padrão se a versão pedida não existir, altera o launcher `ns3` para rodar como root e remove o NORI quando falta `libe2sim.a`. Não o use para gerar evidência.

O executor certificado copia os cenários e cabeçalhos para `scratch/` automaticamente. Para compilar à mão:

```bash
cp simulations/ns3/*.h simulations/ns3/scenario_rdl_direct_prb_conflict.cc ~/ns3-oran-workspace/ns-3-oran/scratch/
cd ~/ns3-oran-workspace/ns-3-oran && ./ns3 build scenario_rdl_direct_prb_conflict
```

## 3. Executar um cenário com proveniência

[`scripts/certification/run_ns3_certified.sh`](../scripts/certification/run_ns3_certified.sh) roda **um** cenário com **uma** semente, mostra a saída ao vivo e grava a evidência em `experiments/runs/<run_id>/`:

```bash
bash scripts/certification/run_ns3_certified.sh \
  --scenario scenario_rdl_direct_prb_conflict --seed 1001 --run-id meu_teste \
  [--action-schedule cronograma.csv] [--attach arquivo] [--extra-source HRDL_RUNTIME] [--no-build] \
  -- --simTime=10
```

| Arquivo gravado | Conteúdo |
| :-- | :-- |
| `execution_manifest.json` | backend (`NS3_5GLENA` ou `NORI_NS3`), versões e commits lidos dos checkouts, comando, argumentos de semente, horários, código de saída, SHA-256 do cenário e dos cabeçalhos |
| `logs/stdout.log`, `logs/stderr.log` | saída completa do simulador |
| `raw/` | FlowMonitor, `rdl_kpi_timeseries.csv`, `rdl_actuation_log.csv`, cronograma e anexos |
| `hashes.sha256` | SHA-256 de todos os arquivos (integridade, não prova de execução) |

Regras do executor: nunca sobrescreve uma execução existente; recusa rodar com menos de 1 GB livre (`MIN_FREE_MB`); com `--no-build`, só roda se a fonte em `scratch/` for idêntica à do repositório e o binário for mais novo que ela; passa a semente por `--seed` (os cenários chamam `SeedManager::SetSeed` depois de ler a linha de comando, o que anula `--RngRun`).

No WSL a partir do Windows, use caminhos `/mnt/c/...`; no Git Bash, defina `MSYS_NO_PATHCONV=1` antes de chamar `wsl`.

## 4. Experimentos de conflito

[`scripts/certification/run_conflict_experiment.py`](../scripts/certification/run_conflict_experiment.py) lê as propostas do catálogo ([`simulations/ns3/conflicts/catalog.json`](../simulations/ns3/conflicts/catalog.json)), aplica o baseline, gera o cronograma de ações e chama o executor:

```bash
python scripts/certification/run_conflict_experiment.py --scenario S1 --baseline B3 --seed 1001
python scripts/certification/run_conflict_experiment.py --scenario S7 --baseline B0 --seed 1001 --dry-run   # só mostra o cronograma
```

A execução fica em `experiments/runs/nr_<S>_<B>_seed<N>/`, com `raw/action_schedule.csv` e `raw/decision_log.json` (propostas, conflitos, resoluções e decisões) cobertos pelos hashes. No B3 o manifesto declara também a origem `HRDL_RUNTIME`.

Durante a execução aparecem, ao vivo, as linhas `[RDL-ACT]` (cada ação aplicada na RAN, com o efeito) e `[RDL-KPI]` (vazão e atraso a cada segundo simulado).

## 5. Campanhas

[`scripts/certification/run_conflict_campaign.py`](../scripts/certification/run_conflict_campaign.py) roda cenários × baselines × sementes:

```bash
python scripts/certification/run_conflict_campaign.py --seeds 1001-1005 --jobs 2
python scripts/certification/run_conflict_campaign.py --scenarios S1 S7 --baselines B0 B3 --seeds 1001 --jobs 1
python scripts/certification/run_conflict_campaign.py --seeds 1001-1005 --jobs 2 --retry-failed
```

- Compila os cenários uma vez e roda as execuções com `--no-build`, em paralelo (`--jobs 2` é o máximo recomendado; medido com 4,5 GB).
- É retomável: execuções com `hashes.sha256` são puladas; execuções interrompidas (sem hashes) são removidas e refeitas; com `--retry-failed`, as que falharam são movidas para `experiments/runs_failed/<run_id>__<UTC>` e refeitas.
- Ordena por semente, de modo que cada semente concluída forma um conjunto pareado completo.
- Para sozinha se o disco ficar com menos de 1 GB livre.
- Ao final roda a análise e o certificador.

Tempos medidos (20–30 s simulados, `--jobs 2`): S3 ~0,8 min; S7 ~1,5 min; S0 ~2 min; S5 ~2,5 min; S4 ~4 min; S1 4–7 min; S2 ~5,5 min. Em 2026-11-08, 96 execuções (S0–S7 × B0–B3 × 3 sementes) levaram 2 h 20 min; as 160 da campanha completa, cerca de 4 horas.

Rode campanhas longas num terminal visível para acompanhar ao vivo; os logs completos de cada execução ficam na própria evidência.

### 5.1 Direto no terminal WSL/Ubuntu

Os scripts rodam nativamente no Ubuntu, sem passar pelo Windows (fora do Windows o driver chama `bash` direto, em vez de `wsl`). No B3 o driver usa a `RDLxApp` real, que precisa das dependências do projeto. O Ubuntu 24.04 não traz `python3-venv` e o pip do sistema é gerenciado externamente; sem `sudo`, crie o venv sem pip e instale com o pip do sistema (uma vez):

```bash
python3 -m venv --without-pip ~/.venvs/xapp-rdl
python3 -m pip --python ~/.venvs/xapp-rdl/bin/python install "pydantic>=2.0.0" "structlog>=23.1.0" "prometheus-client>=0.19.0" "pycrate>=0.7.0" "requests>=2.31.0" "numpy>=1.24.0" "fastapi>=0.100.0" "uvicorn>=0.20.0" "PyYAML>=6.0.1"
```

Em cada terminal novo:

```bash
cd <raiz-do-repositório>          # o caminho do clone visto pelo WSL, ex.: /mnt/c/.../XApp-RDL-F1
source ~/.venvs/xapp-rdl/bin/activate
python scripts/certification/run_conflict_campaign.py --scenarios S0 S1 S2 S3 S4 S5 S6 S7 --baselines B0 B1 B2 B3 --seeds 1001-1005 --jobs 2
```

Verificado em 2026-11-08: os cronogramas gerados no Ubuntu são idênticos aos das 160 execuções (32 combinações cenário × baseline), e uma execução real pelo Ubuntu (S0/B0/1003) reproduziu byte a byte `rdl_kpi_timeseries.csv`, `rdl_actuation_log.csv` e `action_schedule.csv` da execução da campanha. No B3, as mensagens de porta 8080/8081 em uso vêm dos servidores de saúde e métricas da `RDLxApp` e não afetam a decisão.

## 6. Análise e certificação

```bash
python scripts/certification/analyze_conflict_runs.py      # reports/conflicts/conflict_analysis_<UTC>.{md,json}
python scripts/certification/certify_chain.py              # reports/certification/certificate_<UTC>.{md,json}
python scripts/certification/certify_chain.py --run nr_S1_B3_seed1001
python scripts/certification/generate_campaign_report.py   # reports/conflicts/relatorio_campanha_<UTC>.md
```

O relatório da campanha ([`generate_campaign_report.py`](../scripts/certification/generate_campaign_report.py)) é gerado só a partir da análise, dos manifestos, do catálogo e do certificado: hipóteses e critérios, comandos de execução, ambiente, resultados agregados, uma tabela por semente com todas as métricas, diferenças pareadas B3 − Bx, cronogramas idênticos entre baselines, avaliação das hipóteses, conclusões, ameaças à validade, falhas preservadas e o comando ns-3 de cada execução.

O certificador avalia cada execução contra [`reproducibility/provenance_policy.yaml`](../reproducibility/provenance_policy.yaml) e [`reproducibility/versions.lock`](../reproducibility/versions.lock) e emite os vereditos G0–G6. A análise considera só execuções elegíveis no certificador. Critérios em [`07_certificacao_e_achados.md`](07_certificacao_e_achados.md).

Evidências e relatórios não guardam caminhos locais. O executor ns-3, o dissecador e o relatório da campanha gravam a raiz do clone como `<repo>` e o HOME como `~`. Para conferir o repositório inteiro:

```bash
python scripts/certification/redact_local_paths.py --check    # código 1 se algum arquivo versionado tiver caminho local
python scripts/certification/redact_local_paths.py --apply    # redige, recalcula hashes.sha256 e propaga os sha256; log em reports/redaction/
```

Validadores mais antigos, complementares: `scripts/validate_provenance.py`, `scripts/verify_provenance_and_integrity.py`, `scripts/validate_experiment_tree.py --check-gate1`, `scripts/check_no_synthetic_results.py`.

## 7. Bancada E2 real: Near-RT RIC, NORI e xApp

### 7.0 Sequência de implantação (manual e automatizada)

A cadeia E2 só sobe se os componentes subirem e reiniciarem numa ordem certa. As tentativas `nori_S8_B3_simtime_seed9306` a `9308` (29/11) saíram sem cadeia E2 por três quebras dessa ordem ([doc 01](01_componentes_e_fluxos.md) §B.6.4, achado 75).

| Ordem | Componente | Depende de | Por quê | Sinal de pronto |
| --: | :-- | :-- | :-- | :-- |
| 1 | k3s | WSL com memória livre | todo o resto roda nele | `kubectl get nodes` em `Ready` |
| 2 | DBaaS | k3s | RNIB, subscrições e estado das xApps | pod `statefulset-ricplt-dbaas-server-0` pronto |
| 3 | AppMgr | DBaaS | registro das xApps | pod pronto |
| 4 | RtMgr (com patch) | AppMgr | lê as xApps no AppMgr e distribui as rotas; os E2T chegam quando o E2Term sobe (passo 6) | pod pronto; `sha256sum /rtmgr` = binário do patch |
| 5 | E2Mgr, SubMgr, A1 Mediator | DBaaS, RtMgr | E2 Setup, subscrições e A1 | pods prontos |
| 6 | E2Term | E2Mgr e RtMgr já de pé | ao subir, registra-se no E2Mgr, que repassa ao RtMgr (`AddE2T`) | log do RtMgr com `AddE2T Request Success` depois do início do E2Term |
| 7 | rotas no E2Term | RtMgr e E2Term | o E2 Setup (12001) precisa de rota para o E2Mgr | tabela completa com `mse|12001|-1|...e2mgr` depois do início do E2Term |
| 8 | xApps | AppMgr e RtMgr | registram-se no AppMgr; o RtMgr gera as rotas delas | AppMgr lista exatamente as xApps que têm pod |
| 9 | NORI | tudo acima | ao conectar, manda o E2 Setup | `/workspace/READY` no pod e nenhuma simulação rodando |

Descrição: cada linha é um passo da subida, do primeiro ao último. A coluna "Sinal de pronto" diz o que conferir antes de seguir.

**Regras de reinício** (valem também depois de reiniciar o WSL ou de uma sobrecarga):
- **Reiniciou o RtMgr:** reinicie em seguida o E2Term e as xApps. Senão, o RtMgr não conhece o E2T e recusa a associação do nó: o E2Mgr responde E2 Setup Failure, com "E2TAddress doesn't exist" no log do RtMgr.
- **Reiniciou o E2Term:** espere a próxima tabela do RtMgr chegar antes de rodar o NORI, coisa de 10 a 30 s. Senão, o E2Term descarta o E2 Setup com `RMR_ERR_NOENDPT` para o tipo 12001.
- **Escalou uma xApp para zero:** confira se ela saiu do AppMgr. Uma xApp registrada sem pod faz o RtMgr esperar cerca de 12 s por ela a cada distribuição ("invalid Wormhole ID"), o que atrasa as rotas das subscrições além do prazo do SubMgr.

**Sequência manual:**

```bash
bash scripts/deploy_ric.sh                         # passos 2 a 6, na ordem de COMPONENTS (RtMgr antes do E2Term)
bash scripts/bancada_ordem.sh reparar             # recria o E2Term se o RtMgr reiniciou depois dele (escala 0 e 1; achado 85)
bash scripts/deploy_kpm_probe.sh ...               # passo 8 (e os charts das demais xApps)
helm upgrade --install nori-ns3 deploy/helm/nori-ns3 -n ricsim   # passo 9 (só na primeira vez ou ao mudar patches)
bash scripts/bancada_ordem.sh verificar            # confere os passos 1 a 9 antes de rodar
```

**Comando, tempo de espera medido e erros possíveis de cada item**, inclusive o Non-RT RIC, os tipos A1, os rApps, o grafo e o NORI, e a sequência depois de reiniciar o WSL: [04 §C.9](04_instalacao_e_operacao.md#c9-ordem-de-subida-comando-espera-e-erros-por-item).

**Sequência automatizada:** [`bancada_ordem.sh`](../scripts/bancada_ordem.sh).
- `verificar` só lê. Ele confere os nove passos pelos instantes de início dos contêineres, pela última tabela completa do RtMgr, pelo registro do AppMgr e pelo estado do NORI. Termina com código 0 quando está tudo em ordem.
- `reparar` reinicia, na ordem, só o que estiver fora dela: primeiro o E2Term, se for anterior ao RtMgr, esperando a tabela com a rota 12001; depois as xApps anteriores ao RtMgr. No fim, verifica de novo.
- O [`run_nori_scenario.sh`](../scripts/run_nori_scenario.sh) chama o `verificar` antes de cada execução e para com código 5 se a bancada estiver fora de ordem. `SKIP_ORDER_CHECK=1` pula a verificação.
- A checagem de "simulação rodando" ignora processos zumbis (`<defunct>`), que sobram no pod do NORI quando uma execução é interrompida.

```bash
bash scripts/bancada_ordem.sh verificar
bash scripts/bancada_ordem.sh reparar
```

**Bancada completa numa estação maior.** [`implantar_servidor.sh`](../scripts/implantar_servidor.sh) sobe todos os componentes nessa ordem, inclusive o Non-RT RIC, os rApps, a observabilidade, o grafo e o NORI, depois de conferir a estação (`pre`). Requisitos e preparação estão no [docs/04, Parte A](04_instalacao_e_operacao.md#parte-a--implantação-da-bancada-completa-em-servidor).

### 7.1 Cluster: k3s nativo ou Kubernetes (kubeadm)

A bancada roda em duas modalidades de cluster, instaladas lado a lado e alternadas com `scripts/cluster_mode.sh {k3s|k8s|status}` (só uma ativa por vez). Esta seção descreve o k3s; a modalidade **k8s** (Kubernetes upstream v1.36 via `kubeadm`, com Flannel, kube-router para NetworkPolicy e `local-path`), a manutenção do cluster e o diagnóstico de erros estão em [20 — Clusters k3s e k8s](04_instalacao_e_operacao.md). Os scripts escolhem o `KUBECONFIG` pelo cluster ativo.

O k3s v1.26.5 do WSL roda como serviço systemd permanente, instalado uma vez com [`install_k3s_service.sh`](../scripts/install_k3s_service.sh) (requer `systemd=true` em `/etc/wsl.conf`; kubeconfig legível sem sudo):

```bash
sudo bash scripts/install_k3s_service.sh
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
kubectl get nodes
```

**Mantenha uma sessão do Ubuntu aberta enquanto o cluster estiver em uso.** O WSL encerra a distribuição quando nenhuma sessão fica conectada, mesmo com serviços systemd ativos, e a religa no próximo `wsl`: o k3s reinicia a cada vez e o nó não chega a `Ready` (observado em 2026-11-08: `ActiveEnterTimestamp` do k3s sempre igual à hora do comando). Um terminal Ubuntu aberto basta, ou uma sessão dedicada:

```bash
wsl -d Ubuntu -- sleep infinity      # no PowerShell; feche para liberar o WSL
```

Clusters k3d e o Rancher (Docker) que existam no WSL disputam a memória com o RIC e o NORI; pare-os antes (`sudo k3d cluster stop --all`, `sudo docker stop <rancher>`; reversível). Não use `sudo k3s server ... &`: em segundo plano o `sudo` não consegue pedir a senha.

### 7.2 Near-RT RIC O-RAN SC Release J

[`deploy_ric.sh`](../scripts/deploy_ric.sh) implanta, sem sudo e em primeiro plano, só os componentes da cadeia E2 (DBaaS, AppMgr, RtMgr, E2Mgr, E2Term, SubMgr) e o A1 Mediator a partir do `ric-dep`. O padrão é o Release J (branch `j-release`, commit `505e5ef`, receita [`recipe_ric_j_release_e2.yaml`](../deploy/ric/recipe_ric_j_release_e2.yaml)); com `RIC_RELEASE=i`, o Release I (commit `0a6f18e`, [`recipe_ric_i_release_e2.yaml`](../deploy/ric/recipe_ric_i_release_e2.yaml)). As receitas têm as mesmas imagens e tags das receitas oficiais; no J mudam E2Term e E2Mgr (6.0.6), SubMgr (0.10.2) e AppMgr (0.5.8), e RtMgr, A1 Mediator e DBaaS ficam iguais ao I ([docs/01](01_componentes_e_fluxos.md) §B.2):

```bash
bash deploy/ric/rtmgr-rdl/build_rtmgr_rdl.sh tudo   # uma vez: RtMgr 0.9.6 com o patch das rotas de ACK
bash scripts/deploy_ric.sh                    # implanta ou atualiza (Release J)
RIC_RELEASE=i bash scripts/deploy_ric.sh      # Release I
RTMGR_PATCHED=0 bash scripts/deploy_ric.sh    # RtMgr com o binário da imagem oficial
RIC_DBAAS_STORAGECLASS=<classe> bash scripts/deploy_ric.sh   # DBaaS persistente numa StorageClass escolhida
RIC_DBAAS_PERSIST=0 bash scripts/deploy_ric.sh                # DBaaS sem disco (chart oficial)
bash scripts/deploy_ric.sh --status           # pods, serviços e releases
```

- **DBaaS persistente (padrão desde 3/12/2026; achado 85, gate GA1).** O pós-renderizador monta o ConfigMap do DBaaS em `/conf`, cria um PVC `data` em `/data` (`RIC_DBAAS_PERSIST_SIZE`, padrão `1Gi`; StorageClass padrão do cluster ou `RIC_DBAAS_STORAGECLASS`) e liga o AOF do Redis. Tipos e políticas A1, RNIB, subscrições e estado da RDL sobrevivem ao reinício do pod. Quando a persistência muda, o script recria o StatefulSet do DBaaS (o DBaaS reinicia); depois rode `bash scripts/bancada_ordem.sh reparar`. No testbed, use uma StorageClass com `reclaimPolicy: Retain`. Detalhes e verificação no docs/09 §A.6.6.

- **RtMgr com patch** ([docs/01](01_componentes_e_fluxos.md) §B.6.2): o pod usa a imagem oficial 0.9.6 com um binário montado sobre `/rtmgr`, compilado do j-release com o patch [`0001-rotas-ack-so-para-quem-declara.patch`](../deploy/ric/rtmgr-rdl/0001-rotas-ack-so-para-quem-declara.patch).
  - Com o patch, as rotas de ACK sem subscrição ficam só para a xApp que declara recebê-las.
  - [`build_rtmgr_rdl.sh`](../deploy/ric/rtmgr-rdl/build_rtmgr_rdl.sh) baixa o Go 1.18.10 e o go-swagger v0.19.0, e compila num pod temporário com a própria imagem oficial (Ubuntu 20.04, glibc 2.31). Ele instala só o gcc pelo apt.
  - Sem o binário compilado, o `deploy_ric.sh` para com erro, a menos que se use `RTMGR_PATCHED=0`.
- Os charts do I e do J usam APIs removidas no Kubernetes 1.22 (RBAC e Ingress `v1beta1`). O plugin pós-renderizador do Helm 4 [`deploy/ric/helm-postrenderer`](../deploy/ric/helm-postrenderer/plugin.yaml) troca o RBAC para `v1` e remove os Ingress (usados só com o Kong, que não é implantado); os charts oficiais não são alterados.
- O chart `ric-common` é servido por HTTP local (127.0.0.1:8879) em vez do `chartmuseum` do instalador oficial, que exige sudo.
- O A1 Mediator não participa da cadeia E2, mas o RtMgr o tem fixo em `PlatformComponents`. Sem ele, cada distribuição de rotas espera o timeout do *wormhole* para o A1, e a criação da rota de uma subscrição (`/ric/v1/handles/xapp-subscription-handle`) estoura o prazo do SubMgr: a subscrição volta com `ErrorSource: RTMGR`, "context deadline exceeded" (observado em 2026-11-08 antes de incluí-lo).
- Fora da receita: Kong, Prometheus, O1, VES, alarmes, InfluxDB e Jaeger.
- O E2Term SCTP fica em `service-ricplt-e2term-sctp-alpha.ricplt:36422` (NodePort 32222), o endereço padrão do chart do NORI. O kernel do WSL2 (6.6) tem o módulo `sctp`.
- Verificado em 2026-11-08: 7 pods prontos, rotas distribuídas pelo RtMgr a todos os endpoints (inclusive xApps registradas), ~3,4 GB livres no WSL com RIC, NORI e xApp ativos.
- API REST de subscrição do SubMgr: porta **8088** (`service-ricplt-submgr-http.ricplt:8088/ric/v1/subscriptions`); a 8080 só responde ao *health check*.

### 7.3 Bancada NORI

O NORI oficial exige ns-3.42, 5G-LENA `78b7179`, e2sim `da6f82f` e E2AP/E2SM v3.01. O chart [`deploy/helm/nori-ns3`](../deploy/helm/nori-ns3/README.md) compila tudo dentro de um pod, sem Docker, reproduzindo o Dockerfile oficial do NORI com versões fixadas:

```bash
helm upgrade --install nori-ns3 deploy/helm/nori-ns3 -n ricsim --create-namespace
kubectl -n ricsim logs -f deploy/nori-ns3                               # preparo e compilação (horas na 1ª vez)
```

O chart aplica os patches do projeto sobre o NORI listados no `versions.lock`, na ordem do nome, e recompila incrementalmente. O `BUILD_INFO.json` e cada manifesto registram `nori_patches`. Patch no NORI só entra pelo chart, nunca à mão no pod (achado 74).

| Patch | O que faz |
| :-- | :-- |
| [`0001-rc-control-ack`](../deploy/helm/nori-ns3/files/patches/0001-rc-control-ack.patch) | a função E2SM-RC responde ao RIC Control com ACK ([06 §5.3](06_metodologia_e_resultados.md#53-fase-3-ric-control-e2sm-rc-com-ack-2026-11-08)) |
| [`0002-rdl-controles-e2`](../deploy/helm/nori-ns3/files/patches/0002-rdl-controles-e2.patch) | controles da RDL em várias células: handover, offset A3 e peso do escalonador (E2SM-RC); estado e potência da célula (E2SM-CCC), com ACK ou Failure ([01 §B.4](01_componentes_e_fluxos.md)) |
| [`0003-rdl-cenarios-multicelula`](../deploy/helm/nori-ns3/files/patches/0003-rdl-cenarios-multicelula.patch) | exemplo `nori-rdl-multicell`, com um nó E2 por gNB ([01 §B.4](01_componentes_e_fluxos.md)) |
| [`0004-rdl-control-no-tempo-simulado`](../deploy/helm/nori-ns3/files/patches/0004-rdl-control-no-tempo-simulado.patch) | o RIC Control e o primeiro relatório de cada subscrição rodam no tempo simulado corrente, e não no de parede ([01 §B.6.2](01_componentes_e_fluxos.md), achado 73) |
| [`0005-rdl-medidas-kpm`](../deploy/helm/nori-ns3/files/patches/0005-rdl-medidas-kpm.patch) | medidas do KPM para as xApps em malha fechada: RSRP por célula e RSRQ pelo modelo de propagação, fila e descarte do RLC, atraso do SDU com a espera na fila, PRBs reais da BWP, `PEE.AvgPower` e vazão por UE pela janela real ([09 §A.5](09_bancada_nori.md)) |

Descrição: cada linha é um patch do projeto sobre o NORI `8a30867`, na ordem em que o chart os aplica.

Os patches se sobrepõem: o 0002 e o 0004 alteram linhas do 0001. Por isso o entrypoint não testa "já aplicado" um a um. Ele conta quantos, na ordem, já estão na árvore, desfazendo do último para o primeiro numa cópia, e aplica só o restante (achado 86 de [07](07_certificacao_e_achados.md)). Para conferir, só lendo, que a árvore compilada no volume é o NORI fixado mais os quatro patches e que os sha256 são os do lock:

```bash
bash scripts/conferir_patches_nori.sh   # no host do cluster; saída 0 = idêntica e no lock
```

Resultado em 2026-12-02, na bancada kubeadm:

```text
lock ok  0001-rc-control-ack.patch 94a1d0911eb276ec
lock ok  0002-rdl-controles-e2.patch a91f7aa9a44813e2
lock ok  0003-rdl-cenarios-multicelula.patch cece4d9304ac5bbe
lock ok  0004-rdl-control-no-tempo-simulado.patch 08fd7889ea0fa362
IDÊNTICA: contrib/nori = NORI 8a30867 + 4 patches, na ordem
```

O exemplo `nori-rc-slicing-demo` instala um FlowMonitor mas nunca o grava. O chart gera, em `scratch/`, a variante `nori-rc-slicing-flowmon`, idêntica ao exemplo exceto por gravar `flowmonitor.xml` ao fim de `Simulator::Run()` (os fontes do NORI ficam intactos; o manifesto registra o sha256 do fonte compilado em `scenario_source`). Execução ao vivo, com o período de relatório E2 alinhado ao da subscrição:

```bash
kubectl -n ricsim exec -it deploy/nori-ns3 -- bash /scripts/run.sh nori-rc-slicing-flowmon nori_kpm_flowmon_seed1_p1s \
  --seed 1 -- --simTime=40 --ns3::E2Interface::E2Periodicity=1
```

O NORI ignora o *Event Trigger* da subscrição e reporta a cada `E2Interface::E2Periodicity` (padrão 0,01 s de tempo simulado: duas Indications, nó e UE, a cada 10 ms). Sem o ajuste, 60 s geram ~12 mil Indications e um PCAP de ~16 MB.

Trazer a evidência para o repositório, recortar os eventos da xApp e dissecar o E2 (Ubuntu do WSL):

```bash
bash scripts/collect_nori_run.sh nori_kpm_flowmon_seed1_p1s
python scripts/certification/certify_chain.py
```

### 7.4 xApp `kpm-probe` (assinatura E2SM-KPM)

O chart [`deploy/helm/xapp-kpm-probe`](../deploy/helm/xapp-kpm-probe/README.md) implanta, sem Docker, uma xApp mínima no namespace `ricxapp`: registra-se no AppMgr, assina E2SM-KPM v3.00 pelo SubMgr em cada nó E2 que fica `CONNECTED` no E2Mgr e registra cada RIC Indication recebida por RMR (tipo, subscription id, tamanho e sha256 do payload) em JSON Lines. O *Event Trigger* (Format 1, 1000 ms) e a *Action Definition* (estilo 1, Format 1) são codificados em APER com `asn1tools` a partir do ASN.1 do próprio NORI, baixado no commit fixado e conferido por sha256. A xApp não decide nada: materializa os elos Subscription e KPM da cadeia.

```bash
bash scripts/deploy_kpm_probe.sh            # pacote do src/ do commit atual (recusa src/ não commitado)
kubectl -n ricxapp logs -f deploy/kpm-probe | grep --line-buffered -v "RMR \[INFO\] sends"
```

O script gera o pacote do `src/` com `git archive` do commit atual; a xApp registra o commit no evento `start` e em cada decisão.

**Pacotes fora da release do Helm (29/11).** O segredo de uma release do Helm tem limite de 1 MiB. Com os pacotes nos valores e no manifesto, o `helm upgrade` da `kpm-probe` N12 passou a falhar ("data: Too long").
- O script aplica os pacotes, com *server-side apply*, nos ConfigMaps `kpm-probe-bundle-src` (o `src/`) e `kpm-probe-bundle-f2` (a RDL-N2, com `RDL_LEVEL=N12`), com o commit e o sha256 em anotações.
- À release vão só o commit e o sha256 (`srcCommit`, `srcSha256`, `rdl.f2Commit`, `rdl.f2Sha256`).
- O pod monta os pacotes em `/bundle` e `/f2`, confere o sha256 de cada um ao subir e reinicia quando ele muda.
- O `.helmignore` do chart deixa de fora `__pycache__` e outros arquivos gerados.
- Resultado: os valores da release caíram de cerca de 312 KB (os dois pacotes em base64) para 366 B, e o manifesto de 397 KB para 88 KB. O `helm upgrade --reuse-values`, que falhava, voltou a funcionar (revisões 33 a 35).
- O mesmo vale para os charts `xapps-proponentes` (ConfigMap `xapps-proponentes-bundle-src`, [`deploy_xapps.sh`](../scripts/deploy_xapps.sh)) e `xapp-ts-original` (ConfigMap `xapp-ts-adqp-bundle-src`, [`deploy_ts_original.sh`](../scripts/deploy_ts_original.sh)). Os três scripts usam a função comum de [`lib_pacote.sh`](../scripts/lib_pacote.sh) e mostram o tamanho do segredo da release no fim.

| Release | Segredo antes | Manifesto antes → depois | Pacote do chart depois |
| :-- | --: | :-- | --: |
| `kpm-probe` | — | 397 KB → 88 KB | 28 KB |
| `xapps-proponentes` | 589 KB | 266 KB → 78 KB | 11 KB |
| `xapp-ts-original` | 583 KB | 221 KB → 34 KB | 12 KB |

Descrição: tamanhos das releases antes da mudança (medidos no cluster) e depois (por `helm template` e `helm package`). O segredo da `kpm-probe` antes da mudança não foi registrado.
- O `xapps-proponentes` foi reimplantado com o chart novo em 29/11 (o `helm upgrade` terminou com código 0 e trouxe as 10 xApps de volta).
- Com as 10 xApps no ar, a estação de 8 GB ficou sem memória e o WSL parou de responder. Por isso o tamanho da release nova e o registro no AppMgr não foram conferidos.
- O `xapp-ts-original` não foi reimplantado. A bancada completa vai para uma estação maior ([docs/04, Parte A](04_instalacao_e_operacao.md#parte-a--implantação-da-bancada-completa-em-servidor)).

Desde a fase 3, a xApp também envia, depois da N-ésima Indication de cada conexão (`rc.afterIndications`), um RIC Control E2SM-RC v3.01 por RMR (tipo 12040, MEID do nó) com cotas de PRB por fatia, e registra o ACK/Failure. Com `rc.decision: hrdl` (fase 4, padrão) as cotas são decididas pelo RDL-N1 sobre o KPM_t0 (`decision_source: H_RDL`); com `rc.decision: fixed`, vêm de `rc.sliceQuotas` (`FIXED_PROBE`).

### 7.5 Dissecação E2 do PCAP

[`e2_pcap_dissect.py`](../scripts/certification/e2_pcap_dissect.py) separa o tráfego SCTP de uma execução NORI em mensagens E2AP, classifica cada uma pelo papel (Setup, Subscription, Indication, Control, ACK...) e identifica a cadeia KPM_t0 → Control → ACK → KPM_t1. Dois decodificadores de origens distintas:

1. o próprio script (só biblioteca padrão; não usa o codec da xApp): PCAP, remontagem SCTP e cabeçalho APER do E2AP-PDU com os IEs de identificação;
2. o `tshark` (Wireshark 4.2.2, gerado do ASN.1 oficial), comparado mensagem a mensagem em tipo de PDU, código de procedimento, RICrequestID e RANfunctionID.

O certificador só aceita a dissecação (R14 `PASS`) quando os dois concordam e o hash do PCAP de origem confere; sem tshark, R14 fica `WARN` e os gates E2 não são certificados. A saída vai para `experiments/e2_dissection/<run_id>/` (o diretório da execução não é alterado): `e2_messages.json` (resumo, papéis da cadeia, resultado do tshark e cruzamento com a xApp), `messages.tsv` (uma linha por mensagem), `messages/*.aper` (bytes das mensagens notáveis), `tshark_fields.tsv` e `hashes.sha256`. Com `experiments/xapp_logs/<run_id>/kpm_probe_events.jsonl`, cada Indication do PCAP é casada por sha256 com as recebidas pela xApp.

O tshark pode ser instalado com `sudo apt-get install -y tshark` ou, sem sudo, extraído do pacote oficial do Ubuntu na mesma versão das bibliotecas do Wireshark já instaladas (é o caminho padrão de `collect_nori_run.sh`):

```bash
mkdir -p ~/.local/tshark-4.2.2 && cd ~/.local/tshark-4.2.2
apt-get download tshark=4.2.2-1.1build3
dpkg-deb -x tshark_4.2.2-1.1build3_amd64.deb root
root/usr/bin/tshark --version | head -1
```

### 7.6 Cenários de conflito S0–S8 na bancada NORI e observabilidade ao vivo

Os cenários do catálogo também rodam na bancada NORI, com a cadeia E2 real e a decisão do RDL-N1 sobre o KPM (só a cota de PRB no gNB 0 é atuável). Um cenário: `bash scripts/run_nori_scenario.sh S1 1001`; a campanha S0–S8 × 5 sementes, com certificação e resumo: `bash scripts/run_nori_campaign.sh`. Os comandos de cada aba ao vivo (execução NORI, E2AP pelo tshark, xApp, RIC, Kubernetes, registro de UEs), o painel tmux e a campanha nativa com análise, certificação e relatório estão em [docs/05](05_observabilidade_e_campanhas.md).

## 8. Implantação da xApp no Kubernetes

| Chart | Conteúdo |
| :-- | :-- |
| `deploy/helm/iqos-xapp-rdl` | xApp RDL (portas 4560 RMR, 8080 HTTP, 8081 métricas) |
| `deploy/helm/xapp-qslice` (até 2026-11-22, `xapp-urllc-slice-guard`; até 2026-11-21, `xapp-qos-xslice`), `xapp-energy-saving`, `xapp-traffic-steering` | xApps de referência |
| `deploy/helm/nori-ns3` | bancada NORI |
| `deploy/helm/xapp-kpm-probe` | xApp de assinatura E2SM-KPM (fase 2) |

```bash
helm upgrade --install rdl deploy/helm/iqos-xapp-rdl -n ricxapp --create-namespace
```

A imagem `iqos-xapp-rdl:1.1.0` precisa estar disponível para o cluster; o `docker/Dockerfile` existe, mas o projeto evita Docker, e a forma de construir a imagem sem ele (por exemplo, um builder no próprio cluster) ainda não foi definida. Os manifestos em `deploy/kubernetes/` e `deploy/openran-br-v3/` são alternativas sem Helm.

## 9. Solução de problemas

| Sintoma | Causa e solução |
| :-- | :-- |
| `No space left on device` | Disco cheio. Os traces completos do 5G-LENA geram GB por execução; em S2/S3 eles só são ativados com `--nrTraces=true`. Libere espaço e rode a campanha de novo. |
| ns-3 aborta com `Not allowed state for starting SRS reception` | Limitação do 5G-LENA v5.1 em handover em massa. Use `--disableSrs=true` (já definido no catálogo para S2, S4 e S5). |
| Nenhuma saída `NS_LOG` | O perfil otimizado remove `NS_LOG`; os cenários imprimem `[RDL-ACT]`/`[RDL-KPI]` via `std::cout`. |
| Variáveis vazias em `wsl -- bash -c '...'` | O `wsl` expande `$X` antes do bash; grave um script e rode-o por caminho `/mnt/c/...`. |
| Caminhos `C:/Program Files/Git/mnt/...` | Conversão de caminho do Git Bash; defina `MSYS_NO_PATHCONV=1`. |
| Hashes de execuções antigas não conferem | Conversão CRLF do Git no Windows; `experiments/runs/** -text` em `.gitattributes` preserva os bytes. Para restaurar, apague os arquivos e rode `git checkout -- experiments/runs`. |
| `scratch/ desatualizado` ao usar `--no-build` | A fonte mudou depois da compilação; rode a campanha (que recompila) ou compile o cenário. |
| Porta 8080 ocupada nos testes | Cada `RDLxApp` sobe um servidor HTTP; o erro de bind é apenas registrado. |
| E2 Setup do NORI sem resposta depois de reiniciar o WSL (só o Setup Request no PCAP) | Os pods do RIC subiram fora de ordem: o RtMgr não recebeu o registro do E2Term e não há rota para a mensagem 1101. Reinicie em ordem e confira os logs: `kubectl -n ricplt rollout restart deploy/deployment-ricplt-rtmgr`, espere ficar pronto, depois o E2Mgr e o E2Term (achado 51 de [07](07_certificacao_e_achados.md)). |

---

## Parte A — Implantação da bancada completa em servidor

Como levar a bancada inteira para uma estação Linux com mais recursos e implantá-la na ordem certa. A bancada inclui:
- Near-RT RIC J, com o RtMgr corrigido;
- Non-RT RIC;
- RDL F1 e F2;
- xApps, TS original com AD/QP e rApps;
- observabilidade e grafo;
- NORI (ns-3 e 5G-LENA).

O passo a passo detalhado de cada componente continua no [docs/04](04_instalacao_e_operacao.md) §7; aqui ficam a preparação da estação, a sequência completa e o que levar da estação atual. Os comandos, prontos para copiar na ordem, estão em [04_instalacao_e_operacao.md](04_instalacao_e_operacao.md).

### A.1 Por que mudar de estação

A estação de desenvolvimento tem 8 GB de RAM, com 5 GB para o WSL. Em 29/11, com o RIC, a RDL N12, as 10 xApps proponentes, o TS, o NORI, o Neo4j, o Grafana e o InfluxDB no ar ao mesmo tempo:
- sobraram cerca de 100 MB livres para o Windows, com cerca de 3 GB comprimidos;
- o WSL passou a recusar conexões (`Wsl/Service/0x8007274c`).

Para caber, a bancada rodava com 7 das 10 xApps e os dois rApps escalados para zero. Num servidor Linux nativo não há a camada do WSL, e todos os componentes sobem juntos.

### A.2 Requisitos da estação

| Item | Mínimo | Recomendado | Observação |
| :-- | :-- | :-- | :-- |
| Sistema | Ubuntu 22.04 LTS | Ubuntu 24.04 LTS | x86_64. O RtMgr e o TS são compilados para x86_64 |
| Memória | 16 GB | 32 GB | com 32 GB o NORI compila com mais processos (§A.5) |
| CPU | 8 vCPUs | 16 vCPUs | a compilação do NORI e a simulação em tempo real são os maiores consumidores |
| Disco | 60 GB livres | 100 GB | volume do NORI de 25 GiB, imagens do RIC e evidência das execuções |
| Kernel | módulo `sctp` | igual | o E2 Setup do NORI ao E2Term é SCTP |
| Rede | saída para GitHub, GitLab, gerrit.o-ran-sc.org, nexus3.o-ran-sc.org, Docker Hub, go.dev, PyPI | igual | as fontes e imagens são baixadas nos commits e tags fixados |
| Nós do cluster | 1 | 1 | o RtMgr corrigido e o pacote do TS são montados por `hostPath` |
| Bancada NORI pronta | Ubuntu 22.04.5, g++ 11.4 da distribuição, os quatro patches do lock aplicados (`0001-rc-control-ack` a `0004-rdl-control-no-tempo-simulado`, [04](04_instalacao_e_operacao.md), seção do NORI), E2AP v3.01 | igual | sem acesso ao PPA do Launchpad, a base 20.04 do Dockerfile oficial não tem gcc-11: use `NORI_IMAGE=ubuntu:22.04 NORI_GCC11=distro` ([docs/04](04_instalacao_e_operacao.md) §C.2 e §A.5, achado 80). Referência: pronto em 35 min com `build.jobs: 2` numa estação de 4 vCPUs. Conferir no `BUILD_INFO.json` do pod (`os`, `compiler`, `gcc11_source`, `nori_patches`, `e2ap`) e com `bash scripts/conferir_patches_nori.sh` (a árvore compilada é o NORI fixado mais os quatro patches) |

Descrição: cada linha é um requisito da estação nova. "Mínimo" sobe tudo com folga pequena; "Recomendado" deixa espaço para compilar o NORI mais rápido e rodar campanhas.

### A.3 Preparação (uma vez)

#### A.3.1 Pacotes do sistema e SCTP

```bash
sudo apt-get update
sudo apt-get install -y git curl build-essential cmake ninja-build python3 python3-venv python3-pip tshark
sudo modprobe sctp
echo sctp | sudo tee /etc/modules-load.d/sctp.conf      # carrega o SCTP em cada boot
```

O `tshark` é usado pela dissecação E2 ([docs/04](04_instalacao_e_operacao.md) §7.5). Sem ele, o R14 fica em `WARN`.

#### A.3.2 k3s

A bancada usa o k3s v1.26.5 ([docs/04](04_instalacao_e_operacao.md) §7.1). Num servidor, o instalador oficial já cria o serviço systemd. O [`install_k3s_service.sh`](../scripts/install_k3s_service.sh) é só para o WSL.

```bash
curl -sfL https://get.k3s.io | INSTALL_K3S_VERSION=v1.26.5+k3s1 sh -s - --write-kubeconfig-mode 644
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml       # ponha no ~/.bashrc
kubectl get nodes                                  # Ready
```

#### A.3.3 Helm 4

O pós-renderizador dos charts do RIC é um plugin no formato do Helm 4 ([docs/04](04_instalacao_e_operacao.md) §7.2):

```bash
curl -fsSL -o get_helm.sh https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-4
bash get_helm.sh
helm version                                       # v4.x
```

#### A.3.4 Repositórios e venv

Os dois repositórios ficam lado a lado: o script da RDL procura a Fase 2 em `../XApp-RDL-F2`, ou em `F2_REPO`.

```bash
mkdir -p ~/rdl && cd ~/rdl
git clone --branch malha-fechada https://github.com/georgebarbosa3090/XApp-RDL-F1.git
git clone --branch main https://github.com/georgebarbosa3090/XApp-RDL-F2.git
python3 -m venv ~/.venvs/xapp-rdl
~/.venvs/xapp-rdl/bin/pip install "pydantic>=2.0.0" "structlog>=23.1.0" "prometheus-client>=0.19.0" "pycrate>=0.7.0" \
  "requests>=2.31.0" "numpy>=1.24.0" "fastapi>=0.100.0" "uvicorn>=0.20.0" "PyYAML>=6.0.1"
```

O venv roda os scripts auxiliares: registro dos tipos A1, grafo do catálogo, certificação. As xApps rodam no cluster, com o venv delas no volume da `kpm-probe`.

#### A.3.5 Pacote do TS original

O TS original (`ric-app-ts` `beb44e0`) roda num pod com um pacote montado por `hostPath`. O pacote leva o binário, as bibliotecas e o carregador dinâmico ([docs/01](01_componentes_e_fluxos.md) §B.5). Há dois caminhos:

- **Copiar da estação atual.** O pacote leva o próprio carregador, então serve em qualquer Linux x86_64.

  ```bash
  # na estação atual (Ubuntu do WSL)
  tar -C ~/xapps-originais -czf ts-pod-bundle.tgz ts-pod-bundle
  # no servidor
  mkdir -p ~/xapps-originais && tar -C ~/xapps-originais -xzf ts-pod-bundle.tgz
  (cd ~/xapps-originais/ts-pod-bundle && sha256sum --quiet -c MANIFEST.sha256)
  ```

- **Compilar no servidor:**
  1. clonar em `~/xapps-originais` o `ric-app-ts` no commit `beb44e0` e as dependências listadas no [docs/08](08_malha_fechada.md) §4.3 (RMR, xapp-frame-cpp, rapidjson, gRPC/protobuf e curl);
  2. rodar `bash xapps-originais/ts/build.sh`;
  3. rodar `bash scripts/build_ts_pod_bundle.sh`.

#### A.3.6 RtMgr corrigido

A fase `rtmgr` compila o binário se ele não existir ([docs/04](04_instalacao_e_operacao.md) §7.2). Ela baixa o Go 1.18.10 e o go-swagger v0.19.0 e compila num pod com a imagem oficial. Outra opção é copiar `~/oran/rtmgr-rdl/rtmgr` da estação atual para o mesmo caminho no servidor e conferir o sha256, que deve começar por `4e1527ff602f`. Os comandos da cópia estão no [§A.5 dos comandos](04_instalacao_e_operacao.md#b5-pacote-do-ts-original-e-binário-do-rtmgr).

### A.4 Implantação

#### A.4.1 Automatizada

[`implantar_servidor.sh`](../scripts/implantar_servidor.sh) chama os scripts de cada componente na ordem do [docs/04](04_instalacao_e_operacao.md) §7.0 (achado 75):

```bash
cd ~/rdl/XApp-RDL-F1
bash scripts/implantar_servidor.sh pre       # só confere; termina com código 1 se faltar algo obrigatório
bash scripts/implantar_servidor.sh tudo      # todas as fases, na ordem
bash scripts/implantar_servidor.sh xapps ts  # só as fases dadas
```

| Ordem | Fase | O que faz | Script chamado | Namespace |
| --: | :-- | :-- | :-- | :-- |
| 1 | `pre` | confere ferramentas, Helm 4, cluster, SCTP, memória, disco, os arquivos da bancada no git, o venv, o RtMgr e o pacote do TS | (o próprio) | |
| 2 | `rtmgr` | compila o RtMgr 0.9.6 com o patch, se faltar | `deploy/ric/rtmgr-rdl/build_rtmgr_rdl.sh tudo` | `rtmgr-build` (temporário) |
| 3 | `ric` | DBaaS, AppMgr, RtMgr, E2Mgr, E2Term, SubMgr e A1 Mediator, nessa ordem | `scripts/deploy_ric.sh` | `ricplt` |
| 4 | `nonrtric` | A1-PMS e tipos de política no A1 Mediator | `scripts/smo/deploy_a1pms.sh` | `nonrtric` |
| 5 | `rdl` | `kpm-probe` com a RDL-N1 e a RDL-N2 (`RDL_LEVEL=N12`, `values-rdl-pods.yaml`) | `scripts/deploy_kpm_probe.sh` | `ricxapp` |
| 6 | `xapps` | as 10 xApps proponentes, uma por pod | `scripts/deploy_xapps.sh` | `ricxapp` |
| 7 | `ts` | TS original, pod AD/QP e política A1 20008 | `scripts/deploy_ts_original.sh` | `ricxapp` |
| 8 | `rapps` | rApp Resource_Optimizer_GR e rApp de governança | `scripts/deploy_rapps.sh` | `nonrtric` |
| 9 | `governanca` | NetworkPolicies do `ric-governance` para a bancada de pods e teste da conectividade permitida e bloqueada (§A.6.2) | `helm upgrade --install ric-governance` | `ricplt`, `ricxapp` |
| 10 | `observabilidade` | InfluxDB 2 e Grafana, com o dashboard das simulações | `scripts/observe/deploy_observability.sh` | `monitoring` |
| 11 | `grafo` | Neo4j e o exportador, que lê `GET /kg` da RDL na `kpm-probe` (§A.6.1) | `helm upgrade --install kg-neo4j` | `nonrtric` |
| 12 | `nori` | chart `nori-ns3`, com os patches 0001 a 0004 | `helm upgrade --install nori-ns3` | `ricsim` |
| 13 | `ordem` | repara e verifica a ordem de subida | `scripts/bancada_ordem.sh` | |

Descrição: cada linha é uma fase do script, na ordem de `tudo`.
- O RIC sobe antes das xApps, porque elas se registram no AppMgr e o RtMgr gera as rotas delas.
- A RDL sobe antes das proponentes e do TS, porque os pods deles usam o venv e a RMR do volume da `kpm-probe`.
- O A1-PMS sobe antes do TS e dos rApps, porque os dois publicam políticas por ele.
- A governança sobe depois de todas as xApps e rApps, porque o teste de conectividade dela parte desses pods.
- O NORI pode compilar a qualquer momento: ele só se conecta ao E2Term quando um cenário roda.

**Tempo.**
- Na primeira vez, as fases `ric` e `rtmgr` baixam imagens e fontes.
- A fase `nori` não espera a compilação, que leva horas na primeira vez. Por isso, a fase `ordem` só passa depois que o NORI fica pronto (`/workspace/READY`). Enquanto isso, ela termina apontando só o NORI.
- Depois que o NORI terminar: `bash scripts/implantar_servidor.sh ordem`.

#### A.4.2 Manual

Os mesmos passos, um a um, para quem quer acompanhar cada componente:

```bash
cd ~/rdl/XApp-RDL-F1
bash deploy/ric/rtmgr-rdl/build_rtmgr_rdl.sh tudo
bash scripts/deploy_ric.sh
bash scripts/smo/deploy_a1pms.sh
RDL_LEVEL=N12 bash scripts/deploy_kpm_probe.sh -f deploy/helm/xapp-kpm-probe/values-rdl-pods.yaml
bash scripts/deploy_xapps.sh
bash scripts/deploy_ts_original.sh
bash scripts/deploy_rapps.sh
helm upgrade --install ric-governance deploy/helm/ric-governance -n ricplt -f deploy/helm/ric-governance/values-rdl-pods.yaml
bash scripts/implantar_servidor.sh governanca   # reaplica (idempotente) e testa a conectividade
bash scripts/observe/deploy_observability.sh
helm upgrade --install kg-neo4j deploy/helm/kg-neo4j -n nonrtric --create-namespace
helm upgrade --install nori-ns3 deploy/helm/nori-ns3 -n ricsim --create-namespace --set build.jobs=8 --set resources.limits.memory=12Gi
kubectl -n ricsim logs -f deploy/nori-ns3          # até a compilação terminar
bash scripts/bancada_ordem.sh verificar
```

As regras de reinício do [docs/04](04_instalacao_e_operacao.md) §7.0 valem igual:
- reiniciou o RtMgr: reinicie o E2Term e as xApps;
- reiniciou o E2Term: espere a tabela com a rota 12001;
- escalou uma xApp para zero: ela precisa sair do AppMgr.

### A.5 Ajustes para uma estação maior

| Variável ou valor | Padrão (estação de 8 GB) | Sugestão com 32 GB | Onde |
| :-- | :-- | :-- | :-- |
| `NORI_JOBS` (`build.jobs`) | 2 | 8 | fase `nori`; mais processos encurtam a compilação do 5G-LENA |
| `NORI_MEM` (`resources.limits.memory`) | 3584Mi | 12Gi | fase `nori`; o limite cresce com os processos (com 2 processos, 3,5 GiB) |
| `neo4j.heapMax` e `neo4j.pageCache` | 256m e 64m | 1g e 512m | `deploy/helm/kg-neo4j/values.yaml` |
| xApps proponentes | 10 ativas | 10 ativas | `deploy/helm/xapps-proponentes/values.yaml` (`enabled`) |
| `.wslconfig` | 5 GB | não se aplica | só no WSL |

Descrição: cada linha é um ajuste que a estação de desenvolvimento não comportava. As sugestões de 32 GB são pontos de partida, não medições; confira com `bash scripts/observe/pods_memory.sh` depois de subir.

### A.6 Grafo, governança e versões

#### A.6.1 Grafo das execuções

A RDL da `kpm-probe` serve `GET /kg` na porta 8080, a mesma visão da `RDLxApp` (`src/observability/health_server.py`).
- Sem parâmetro, devolve as contagens por tipo de nó; com `full=true`, o grafo inteiro (`xapp-rdl/knowledge-graph/v1`).
- O grafo é o do decisor persistente (`rdl_pod.knowledge_graph`), que acumula conflitos e decisões durante a vida do pod.
- O CronJob do `kg-neo4j` lê `service-ricxapp-kpm-probe-http.ricxapp:8080` por padrão (`source.url`) e grava no Neo4j a cada minuto. A fase `grafo` usa essa fonte (`KG_FONTE=rdl`).
- `KG_FONTE=teste` continua disponível para conferir o Neo4j sem a RDL no ar: grava o grafo do RDL-N1 decidindo o catálogo, sem ns-3, que não é evidência experimental ([docs/02, Parte B](02_modelo_de_decisao_h_rdl.md#parte-b--governança-hierárquica-das-xapps-sob-a-rdl)).
- Com a xApp RDL autônoma (chart `iqos-xapp-rdl`), use `--set source.url=http://service-ricxapp-iqos-xapp-rdl-http.ricxapp:8080`.
- Teste: `tests/unit/test_kpm_probe_kg.py`.

#### A.6.2 Governança na bancada de pods

O chart `ric-governance` restringe quem manda RIC Control ao E2Term e quem fala com a RDL ([docs/02, Parte B](02_modelo_de_decisao_h_rdl.md#parte-b--governança-hierárquica-das-xapps-sob-a-rdl)). Os valores padrão são da xApp RDL autônoma. [`values-rdl-pods.yaml`](../deploy/helm/ric-governance/values-rdl-pods.yaml) adapta o chart à bancada de pods:
- a RDL e o único controlador do E2Term passam a ser a `kpm-probe` (`app.kubernetes.io/name: kpm-probe`);
- as proponentes e o pod AD/QP já levam o rótulo `rdl.governance/proposer: "true"`, então alcançam a porta RMR da RDL. O TS original não tem o rótulo e não a alcança, como na regra do RMR 30000 ([docs/08](08_malha_fechada.md) §4.3);
- a tabela estática de rotas (`routes`) fica desligada: na bancada de pods as rotas vêm do RtMgr, e o TS tem a própria tabela. A interceptação da RC xApp por essa tabela só vale com a RC xApp implantada, o que a bancada de pods ainda não faz.

A fase `governanca` aplica o chart e testa a conectividade a partir dos próprios pods. Ela termina com código 1 se alguma das cinco ligações não se comportar como esperado, e diz como desfazer (`helm -n ricplt uninstall ric-governance`):

| Origem | Destino | Esperado |
| :-- | :-- | :-- |
| RDL (`kpm-probe`) | E2Term, RMR 38000 | permitida |
| xApp proponente | E2Term, RMR 38000 | bloqueada |
| xApp proponente | RDL, RMR 4560 | permitida |
| TS original | RDL, RMR 4560 | bloqueada |
| rApp (`nonrtric`) | RDL, HTTP 8080 | permitida |

Descrição: cada linha é uma ligação TCP aberta de dentro de um pod de origem, depois de aplicar as políticas. A fase também confere se as políticas selecionam algum pod: o E2Term pelo rótulo `app=ricplt-e2term-alpha` e a RDL pelo rótulo da `kpm-probe`.

Ainda não foi executada em cluster: a estação de 8 GB parou de responder antes. A primeira execução no servidor é o teste. Depois dela, rode um cenário e confira a cadeia E2 completa (§A.7).

#### A.6.3 Versões no `reproducibility/versions.lock`

- **`[infrastructure]`:** k3s `v1.26.5+k3s1` (Kubernetes v1.26.5) e Helm `v4`, os da bancada atual. A versão exata do Helm 4 não foi registrada; anote a do servidor (`helm version`). k3d e Rancher ficam marcados como da bancada anterior.
- **`[oran-sc]`:** as imagens da receita do Release J: SubMgr 0.10.2, E2Mgr e E2Term 6.0.6, AppMgr 0.5.8, A1 Mediator 3.2.2, DBaaS 0.6.4 e RtMgr 0.9.6 com o patch. Também o commit do `ric-dep`.
- **`profile.nori`:** `oran_sc_release = "J"`, o RIC das execuções NORI desde 27/11.
- **Certificador:** só confere os commits, as versões do ns-3 e do 5G-LENA e os patches do NORI (R6), e o SO (R7). O R7 usa o SO de cada perfil: `profile.nori` é o pod (Ubuntu 20.04) e `profile.native` é "Ubuntu 24.04". Num servidor com outro SO, as execuções da pilha nativa terão R7 em `WARN` até o perfil registrar o SO novo.

#### A.6.4 Outras limitações

- **`hostPath`.** O RtMgr corrigido e o pacote do TS precisam estar no nó onde os pods rodam. Num cluster com mais de um nó, use um nó só para a bancada ou fixe os pods nele.
- **Rancher.** Não entra em `tudo`. Com memória sobrando, [`deploy_rancher.sh`](../scripts/observe/deploy_rancher.sh) instala o cert-manager e o Rancher.

### A.7 Verificação depois de subir

```bash
bash scripts/bancada_ordem.sh verificar                 # nove passos da ordem de subida, código 0
RC_MODE=xapps bash scripts/run_nori_scenario.sh S8 9401 # um cenário pela cadeia E2 real (bancada de pods: RC_MODE=xapps)
python scripts/certification/certify_chain.py --run nori_S8_B3_seed9401
bash scripts/observe/grafana.sh                         # Grafana em http://localhost:3000
bash scripts/observe/influx_live.sh                     # alimenta o InfluxDB com a execução corrente
kubectl -n nonrtric port-forward svc/kg-neo4j 7474:7474 # Neo4j Browser em http://localhost:7474
```

Num servidor sem interface gráfica, o `port-forward` escuta em 127.0.0.1. Para abrir de outra máquina, use um túnel SSH, por exemplo `ssh -L 3000:127.0.0.1:3000 <servidor>`.

A semente 9401 é só um exemplo. Os cenários, sementes e regras de campanha seguem os pré-registros em [`docs/preregistros`](preregistros) e as regras do [docs/01, Parte B](01_componentes_e_fluxos.md#parte-b--ric-real-em-todas-as-simulações-e-demonstrações).

### A.8 O que levar da estação atual

1. **Código.** O servidor clona do GitHub, e o `pre` falha se os arquivos da bancada não estiverem no git. Desde 29/11, a bancada está no ramo `malha-fechada` do F1 e no `main` do F2, os dois enviados ao GitHub. Os scripts de implantação empacotam o `src/` pelo `git archive` do commit, então só o que estiver commitado entra nos pods: antes de clonar no servidor, confira que o ramo local não tem commits por enviar (`git status -sb`).
2. **Arquivos fora do git, opcionais:** o pacote do TS (§A.3.5) e o binário do RtMgr (§A.3.6). Os dois podem ser refeitos no servidor.
3. **Dados.** As execuções em `experiments/` e os relatórios seguem as regras de cada campanha. A bancada nova não precisa deles para subir.

---

## Parte B — Comandos para rodar no servidor

Sequência pronta para copiar e colar, na ordem, numa estação Ubuntu 22.04 ou 24.04 (x86_64) com `sudo`. Requisitos, explicações e limitações estão no [docs/04, Parte A](04_instalacao_e_operacao.md#parte-a--implantação-da-bancada-completa-em-servidor).

### B.1 Pacotes do sistema e SCTP

```bash
sudo apt-get update
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y git curl build-essential cmake ninja-build python3 python3-venv python3-pip tshark
sudo modprobe sctp
echo sctp | sudo tee /etc/modules-load.d/sctp.conf
```

### B.2 k3s v1.26.5

```bash
curl -sfL https://get.k3s.io | INSTALL_K3S_VERSION=v1.26.5+k3s1 sh -s - --write-kubeconfig-mode 644
echo 'export KUBECONFIG=/etc/rancher/k3s/k3s.yaml' >> ~/.bashrc
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
kubectl get nodes
```

### B.3 Helm 4

```bash
curl -fsSL -o get_helm.sh https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-4
bash get_helm.sh
helm version
```

Anote a versão que aparecer: o `versions.lock` registra só "v4".

### B.4 Repositórios e venv

```bash
mkdir -p ~/rdl && cd ~/rdl
git clone --branch malha-fechada https://github.com/georgebarbosa3090/XApp-RDL-F1.git
git clone --branch main https://github.com/georgebarbosa3090/XApp-RDL-F2.git
python3 -m venv ~/.venvs/xapp-rdl
~/.venvs/xapp-rdl/bin/pip install "pydantic>=2.0.0" "structlog>=23.1.0" "prometheus-client>=0.19.0" "pycrate>=0.7.0" "requests>=2.31.0" "numpy>=1.24.0" "fastapi>=0.100.0" "uvicorn>=0.20.0" "PyYAML>=6.0.1"
```

### B.5 Pacote do TS original e binário do RtMgr

Os dois ficam fora do git e são copiados da estação de desenvolvimento:
- **Pacote do TS:** leva o próprio carregador dinâmico e serve em qualquer Linux x86_64.
- **Binário do RtMgr:** é o RtMgr 0.9.6 com o patch das rotas de ACK, compilado contra a imagem oficial. Com ele no lugar, a fase `rtmgr` não compila, e o servidor não precisa baixar o Go nem o go-swagger.

#### B.5.1 Na estação de desenvolvimento (Ubuntu do WSL)

Gere o pacote do TS e confira os dois artefatos:

```bash
(cd ~/xapps-originais/ts-pod-bundle && sha256sum --quiet -c MANIFEST.sha256)
tar -C ~/xapps-originais -czf ~/ts-pod-bundle.tgz ts-pod-bundle
(cd ~ && sha256sum ts-pod-bundle.tgz > ts-pod-bundle.tgz.sha256)
(cd ~/oran/rtmgr-rdl && sha256sum rtmgr > rtmgr.sha256 && cat rtmgr.sha256)
```

O sha256 do RtMgr deve começar com `4e1527ff602f`, o valor registrado no [docs/01](01_componentes_e_fluxos.md) §B.6.2.

Envie os quatro arquivos num único `scp` (troque `<servidor>` pelo endereço SSH):

```bash
scp ~/ts-pod-bundle.tgz ~/ts-pod-bundle.tgz.sha256 ~/oran/rtmgr-rdl/rtmgr ~/oran/rtmgr-rdl/rtmgr.sha256 <servidor>:~/
```

#### B.5.2 No servidor

Confira a cópia e coloque cada artefato onde o `implantar_servidor.sh` o procura:

```bash
cd ~ && sha256sum -c ts-pod-bundle.tgz.sha256 && sha256sum -c rtmgr.sha256
mkdir -p ~/xapps-originais && tar -C ~/xapps-originais -xzf ~/ts-pod-bundle.tgz
(cd ~/xapps-originais/ts-pod-bundle && sha256sum --quiet -c MANIFEST.sha256)
mkdir -p ~/oran/rtmgr-rdl && mv ~/rtmgr ~/rtmgr.sha256 ~/oran/rtmgr-rdl/
chmod +x ~/oran/rtmgr-rdl/rtmgr
```

| Artefato | Lugar no servidor | Variável que muda o lugar |
| :-- | :-- | :-- |
| pacote do TS | `~/xapps-originais/ts-pod-bundle` | `TS_BUNDLE_DIR` |
| binário do RtMgr | `~/oran/rtmgr-rdl/rtmgr` | `RTMGR_RDL_DIR` (diretório) |

**Descrição:** cada linha diz onde o script espera o artefato e qual variável de ambiente aponta para outro lugar.

Para compilar no próprio servidor em vez de copiar, veja o [docs/04](04_instalacao_e_operacao.md) §A.3.5 (TS) e §B.3.6 (RtMgr). Sem o binário, a fase `rtmgr` do `tudo` compila sozinha.

### B.6 Conferir a estação e implantar tudo

```bash
cd ~/rdl/XApp-RDL-F1
bash scripts/implantar_servidor.sh pre
NORI_JOBS=8 NORI_MEM=12Gi bash scripts/implantar_servidor.sh tudo
```

- Com 16 GB de RAM, use o padrão (2 processos e 3,5 GiB): tire `NORI_JOBS=8 NORI_MEM=12Gi`.
- O `pre` só confere a estação e termina com código 1 se faltar algo obrigatório.
- O `tudo` compila o RtMgr com o patch só se o binário do §B.5 não estiver no lugar. Depois sobe, na ordem:
  - RIC e A1-PMS;
  - RDL N12, as 10 xApps, o TS e os rApps;
  - a governança, com o teste de conectividade;
  - Grafana e InfluxDB, Neo4j e NORI.

### B.7 Esperar o NORI compilar e fechar a ordem de subida

A primeira compilação leva horas, e o `tudo` não espera por ela.

```bash
kubectl -n ricsim logs -f deploy/nori-ns3
bash scripts/implantar_servidor.sh ordem
```

### B.8 Rodar um cenário e certificar

```bash
bash scripts/bancada_ordem.sh verificar
RC_MODE=xapps bash scripts/run_nori_scenario.sh S8 9401     # já coleta, disseca e mede o efeito
~/.venvs/xapp-rdl/bin/python scripts/certification/certify_chain.py --run nori_S8_B3_seed9401
```

`RC_MODE=xapps` é obrigatório na bancada do `implantar_servidor.sh`: a fase `rdl` implanta a kpm-probe com `rc.decision: xapps` (`values-rdl-pods.yaml`), e sem a variável o script procura o modo `catalog` e para com código 3 ("xApp kpm-probe não está pronta em modo catalog"). Se a dissecação rodou sem o `tshark` (R14 em `WARN`, G1/G3 não certificados), instale-o e refaça só a coleta: `bash scripts/collect_nori_run.sh <run_id>` (mova antes `experiments/e2_dissection/<run_id>`).

A semente 9401 é só um exemplo; as campanhas seguem os pré-registros em [`docs/preregistros`](preregistros).

### B.9 Observabilidade e grafo

No servidor, cada comando num terminal:

```bash
bash scripts/observe/grafana.sh
bash scripts/observe/influx_live.sh
kubectl -n nonrtric port-forward svc/kg-neo4j 7474:7474
```

Para abrir de outra máquina, crie um túnel SSH a partir dela (troque `<servidor>` pelo endereço SSH):

```bash
ssh -L 3000:127.0.0.1:3000 -L 7474:127.0.0.1:7474 <servidor>
```

Depois abra `http://localhost:3000` (Grafana) e `http://localhost:7474` (Neo4j).

### B.10 Se algo falhar

- **Uma fase isolada:** repita só ela, por exemplo `bash scripts/implantar_servidor.sh governanca` ou `bash scripts/implantar_servidor.sh xapps ts`.
- **A governança falhou no teste de conectividade:** desfaça com `helm -n ricplt uninstall ric-governance` e guarde a saída da fase.
- **Depois de reiniciar o RtMgr ou o E2Term:** rode `bash scripts/bancada_ordem.sh reparar`.

---

## Parte C — Bancada em k3s ou em Kubernetes (kubeadm): duas modalidades de cluster

A bancada inteira (Near-RT RIC, xApps, RDL, Non-RT RIC/A1-PMS, rApps, grafo de conhecimento no Neo4j, NORI e a Fase 2) roda em **duas modalidades de cluster**, instaladas lado a lado no mesmo WSL:

| Modalidade | Instalação | KUBECONFIG |
| :-- | :-- | :-- |
| **k3s** (original, [04 §7.1](04_instalacao_e_operacao.md#71-cluster-k3s-nativo-ou-kubernetes-kubeadm)) | `sudo bash scripts/install_k3s_service.sh` | `/etc/rancher/k3s/k3s.yaml` |
| **k8s** (Kubernetes upstream, `kubeadm`) | `sudo bash scripts/install_k8s_kubeadm.sh` | `~/.kube/config` |

Só uma roda por vez (as duas usam a porta 6443 e as interfaces `cni0`/`flannel.1` do Flannel). Alternar:

```bash
bash scripts/cluster_mode.sh status      # qual está ativo, nós e pods
sudo bash scripts/cluster_mode.sh k8s    # para o k3s e liga o k8s
sudo bash scripts/cluster_mode.sh k3s    # para o k8s e liga o k3s
```

Alternar não apaga nada: cada cluster guarda as próprias cargas (o k3s no containerd embutido e em `/var/lib/rancher/k3s`; o k8s no containerd do sistema, no etcd e em `/opt/local-path-provisioner`). A bancada implantada num cluster não aparece no outro; para ter as duas, implante a bancada (§C.4) em cada uma. Os scripts do projeto escolhem o `KUBECONFIG` pelo serviço ativo (`k3s` → arquivo do k3s; senão `~/.kube/config`), e `scripts/deploy_helm.sh` escolhe como importar a imagem da xApp (`CLUSTER_RUNTIME=k8s|k3s|k3d`, detectado). Os charts não mudam entre as modalidades.

O restante deste documento trata da modalidade k8s.

Escrito em 2026-11-30, na primeira instalação em Windows 11 + WSL2 (Ubuntu 24.04, kernel 6.18, 10 GB e 4 CPUs no WSL).

### C.1 O que muda em relação ao k3s

| Peça | k3s (antes) | k8s / kubeadm (agora) |
| :-- | :-- | :-- |
| Plano de controle | binário único `k3s server` (sqlite) | `kube-apiserver`, `controller-manager`, `scheduler` e `etcd` como pods estáticos do kubeadm |
| Versão | k3s v1.36.4 (doc 04 cita v1.26.5) | Kubernetes **v1.36.7** (`kubeadm`, `kubelet`, `kubectl` de `pkgs.k8s.io`, fixados com `apt-mark hold`) |
| Runtime | containerd embutido do k3s (`/run/k3s/containerd`) | containerd do sistema (`/run/containerd/containerd.sock`), o mesmo do Docker; Kubernetes no namespace `k8s.io`, Docker no `moby` |
| CNI | Flannel embutido (10.42.0.0/16) | Flannel **v0.28.11** (10.244.0.0/16) |
| NetworkPolicy | kube-router embutido | kube-router **v2.12.0** só como firewall (`--run-router=false --run-service-proxy=false`), o mesmo arranjo do k3s. Sem ele o chart `ric-governance` seria ignorado em silêncio |
| Volumes | `local-path` embutido | local-path-provisioner **v0.0.37**, StorageClass padrão com o mesmo nome `local-path` (os charts `nori-ns3` e `kg-neo4j` não mudam) |
| Métricas | metrics-server embutido | metrics-server **v0.9.1** (`--kubelet-insecure-tls`) |
| Kubeconfig | `/etc/rancher/k3s/k3s.yaml` | `/etc/kubernetes/admin.conf`, copiado para `~/.kube/config` do usuário |
| IP do nó | IP do `eth0` (muda a cada boot do WSL) | **10.250.0.10** numa interface dummy `k8s0` (unidade `k8s-node-ip.service`), para os certificados do kubeadm continuarem válidos depois de reiniciar o WSL |
| Swap | — | o WSL tem swap; o kubelet roda com `failSwapOn: false` e `swapBehavior: NoSwap` |
| SCTP (E2Term, porta 36422) | módulo `sctp` | módulo `sctp` carregado no boot (`/etc/modules-load.d/k8s-rdl.conf`) |

Os scripts que tinham `KUBECONFIG=/etc/rancher/k3s/k3s.yaml` fixo agora escolhem sozinhos: `KUBECONFIG` do ambiente; senão o arquivo do k3s se o serviço `k3s` estiver ativo; senão `~/.kube/config`. O `scripts/deploy_helm.sh` detecta o cluster ativo (`kubelet` → `k8s`, `k3s` → `k3s`, nenhum → `k3d` legado), só cria cluster k3d no último caso e importa a imagem da xApp no containerd certo (`ctr -n k8s.io` no k8s, `k3s ctr` no k3s).

### C.2 Pré-requisitos

| Item | Valor |
| :-- | :-- |
| WSL | Ubuntu 24.04 com `[boot] systemd=true` em `/etc/wsl.conf` |
| Memória do WSL | 10 GB (`%UserProfile%\.wslconfig`); RIC + A1-PMS + Neo4j + NORI cabem com folga. Com 5 GB, siga os limites de [04 §7](04_instalacao_e_operacao.md#7-bancada-e2-real-near-rt-ric-nori-e-xapp) |
| Disco | ≥ 40 GB livres no disco do Windows que guarda o VHD do WSL (NORI usa ~25 GB) |
| Ferramentas | `helm` 4.x (o pós-renderizador do RIC exige Helm 4), `git`, `curl`, Docker (só para construir a imagem da xApp RDL) |
| Root | os passos de instalação do cluster precisam de root: `sudo`, ou `wsl -d Ubuntu -u root` a partir do Windows |
| **Bancada NORI pronta** | requisito para qualquer execução E2: `BUILD_INFO.json` do pod `nori-ns3` com **Ubuntu 22.04.5**, **g++ 11.4 da distribuição** (`gcc11_source: distro`), o **patch do ACK** (`0001-rc-control-ack.patch`) em `nori_patches` e **E2AP v3.01**. Referência desta estação: pronto em **35 min** com `build.jobs: 2` (achado 80). Conferir: `kubectl -n ricsim exec deploy/nori-ns3 -- cat /workspace/BUILD_INFO.json` e `kubectl -n ricsim exec deploy/nori-ns3 -- test -f /workspace/READY && echo pronto` |

**Mantenha uma sessão do Ubuntu aberta** enquanto o cluster estiver em uso: sem sessão o WSL desliga a distribuição e o cluster cai (mesma observação do k3s em [04 §7.1](04_instalacao_e_operacao.md#71-cluster-k3s-nativo-ou-kubernetes-kubeadm)). No PowerShell:

```powershell
wsl -d Ubuntu -- sleep infinity      # feche para liberar o WSL
```

### C.3 Instalar o cluster

```bash
cd ~/XApp-RDL-F1
sudo bash scripts/install_k8s_kubeadm.sh            # instala ou confere (idempotente)
sudo bash scripts/install_k8s_kubeadm.sh --status   # serviços, nós, pods do sistema, StorageClass
```

O script, em ordem:

1. para e desabilita o k3s **sem desinstalar** (`systemctl disable --now k3s` e `k3s-killall.sh`, que derruba os pods e a rede `cni0`/`flannel.1` dele; os dados em `/var/lib/rancher/k3s` ficam) e para os contêineres Docker que disputam memória (k3d, Rancher, Grafana/InfluxDB antigos; voltam com `docker start`);
2. carrega `overlay`, `br_netfilter` e `sctp` e grava os sysctl de rede;
3. cria a interface `k8s0` com o IP fixo do nó;
4. instala `kubeadm`, `kubelet`, `kubectl` e `cri-tools` fixados, e renomeia o link `/usr/local/bin/crictl -> k3s` para `crictl.k3s` (ele apontava para o containerd do k3s);
5. regenera `/etc/containerd/config.toml` com o plugin CRI ligado e `SystemdCgroup = true` (backup em `config.toml.bak-*`);
6. roda `kubeadm init` (nó único; o taint do control-plane é removido para o nó receber cargas) e copia o kubeconfig para `~/.kube/config`;
7. aplica Flannel, kube-router (NetworkPolicy), local-path-provisioner e metrics-server e espera o nó ficar `Ready`.

Variáveis para mudar versões e endereços: `K8S_MINOR`, `K8S_PKG_VERSION`, `K8S_VERSION`, `NODE_IP`, `POD_CIDR`, `SVC_CIDR`, `FLANNEL_VERSION`, `KUBE_ROUTER_VERSION`, `LOCAL_PATH_VERSION`, `METRICS_SERVER_VERSION`, `NETPOL=0` (sem kube-router), `STOP_DOCKER_LABS=0` (não para contêineres Docker).

Conferir:

```bash
export KUBECONFIG=$HOME/.kube/config
kubectl get nodes -o wide          # Ready, INTERNAL-IP 10.250.0.10, v1.36.7
kubectl get pods -A
kubectl get sc                     # local-path (default)
```

#### C.3.1 Alternar para o k3s, ou apagar o cluster k8s

```bash
sudo bash scripts/cluster_mode.sh k3s                    # para kubelet e pods do k8s, limpa cni0/flannel.1, recria o link do crictl e liga o k3s
sudo bash scripts/cluster_mode.sh k8s                    # o inverso (exige o k8s já instalado)
sudo bash scripts/install_k8s_kubeadm.sh --reset         # kubeadm reset: apaga o cluster k8s (o k3s não é afetado)
```

`install_k8s_kubeadm.sh --restore-k3s` é o mesmo que `cluster_mode.sh k3s`. Parar o kubelet não para os contêineres do plano de controle; por isso o `cluster_mode.sh k3s` também para os pods do k8s pelo CRI, senão o API server do k8s seguraria a porta 6443.

### C.4 Implantar a bancada no cluster

A sequência é a mesma nas duas modalidades e está em [04 §7.0](04_instalacao_e_operacao.md) (manual) e em [18 — Implantação em servidor](04_instalacao_e_operacao.md) (automatizada, com [19 — Comandos no servidor](04_instalacao_e_operacao.md) para copiar e colar). O orquestrador [`implantar_servidor.sh`](../scripts/implantar_servidor.sh) usa o cluster ativo: o `KUBECONFIG` sai do serviço ligado e a checagem de disco olha `/var/lib/containerd` no k8s e `/var/lib/rancher` no k3s.

```bash
cd ~/XApp-RDL-F1
bash scripts/cluster_mode.sh status                 # confirme "cluster ativo: k8s"
bash scripts/implantar_servidor.sh pre              # só confere (ferramentas, cluster, SCTP, memória, disco, repositórios)
bash scripts/implantar_servidor.sh tudo             # rtmgr, ric, nonrtric, rdl, xapps, ts, rapps, governanca, observabilidade, grafo, nori, ordem
```

| Fase | O que sobe | Namespace |
| :-- | :-- | :-- |
| `rtmgr` | compila o RtMgr 0.9.6 com o patch das rotas de ACK ([04 §7.2](04_instalacao_e_operacao.md), [01 §B.6.2](01_componentes_e_fluxos.md)) | pod temporário |
| `ric` | Near-RT RIC **Release J** (`deploy_ric.sh`; Release I com `RIC_RELEASE=i`) | `ricplt` |
| `nonrtric` | A1-PMS 2.8.1 com o `A1MediatorAdapterI` e os tipos de política no A1 Mediator | `nonrtric` |
| `rdl` | kpm-probe com a RDL-N1 e a RDL-N2 (`RDL_LEVEL=N12`) | `ricxapp` |
| `xapps`, `ts` | xApps proponentes (uma por pod) e o Traffic Steering original com AD/QP | `ricxapp` |
| `rapps` | rApp Resource_Optimizer_GR e rApp de governança | `nonrtric` |
| `governanca` | NetworkPolicies do `ric-governance`, aplicadas pelo kube-router no k8s | `ricplt`, `ricxapp` |
| `observabilidade`, `grafo` | InfluxDB 2 + Grafana; Neo4j com o exportador do grafo da RDL | `monitoring`, `nonrtric` |
| `nori` | chart `nori-ns3` (horas na primeira compilação; a fase não espera) | `ricsim` |
| `ordem` | `bancada_ordem.sh`: reinício ordenado do RIC e verificação | — |

Diferenças no k8s:

- **NORI sem acesso ao PPA do Launchpad**: `NORI_IMAGE=ubuntu:22.04 NORI_GCC11=distro APT_MIRROR=http://br.archive.ubuntu.com/ubuntu/ bash scripts/implantar_servidor.sh nori` (§C.5; achado 80 de [07](07_certificacao_e_achados.md)).
- **Imagem da xApp RDL autônoma** (`deploy_helm.sh`, fora do `tudo`): o script detecta o k8s e importa a imagem no containerd do nó (`docker save … | sudo ctr -n k8s.io images import -`). No k3s, `sudo k3s ctr images import -`.
- **NetworkPolicy**: só tem efeito com o kube-router instalado (§C.1).

Fase 2 (RDL-N2, MAPPO): repositório [`XApp-RDL-F2`](https://github.com/georgebarbosa3090/XApp-RDL-F2), clonado ao lado deste. Os testes atuais da Fase 2 usam APIs que estão na branch `malha-fechada` da Fase 1, e não na `main` nem no commit fixado no `pyproject.toml` da Fase 2; instale a Fase 1 em modo editável a partir dessa branch:

```bash
cd ~/XApp-RDL-F2
uv venv && source .venv/bin/activate
uv pip install -e ".[test]" --extra-index-url https://download.pytorch.org/whl/cpu --index-strategy unsafe-best-match
uv pip install --no-deps -e ../XApp-RDL-F1        # Fase 1 na branch malha-fechada (ou derivada)
pytest -q
```

### C.5 Rede: o que atrapalhou nesta máquina

| Sintoma | Causa e solução |
| :-- | :-- |
| `apt-get update` parado em `archive.ubuntu.com`/`security.ubuntu.com` dentro do WSL (conexão aberta, nada chega) | Acesso intermitente aos servidores da Canonical (185.125.190.0/24) a partir do WSL. Trocar o espelho em `/etc/apt/sources.list.d/ubuntu.sources` por `http://br.archive.ubuntu.com/ubuntu/` (backup em `/etc/apt/ubuntu.sources.bak-rdl`) e limitar o tempo: `/etc/apt/apt.conf.d/99rdl-network` com `Acquire::http::Timeout "30"; Acquire::Retries "3"; Acquire::ForceIPv4 "true";` |
| `dpkg was interrupted` / `apt-utils : Depends: apt (= 2.8.3)` | Estado do apt anterior à instalação. `sudo dpkg --configure -a`; se o `--fix-broken` remover metapacotes, reinstale-os (`ubuntu-minimal apt-utils`) |
| `git clone` do GitHub cai no meio (`unexpected disconnect while reading sideband packet`) no WSL | Clonar pelo Git do Windows e, no WSL, clonar desse diretório (`git clone /mnt/c/.../XApp-RDL-F1`), depois `git remote set-url origin https://github.com/...` |
| `crictl` falha com `/run/k3s/containerd/containerd.sock` | link do k3s em `/usr/local/bin/crictl`; o instalador renomeia para `crictl.k3s` e instala o `cri-tools` oficial |
| PPA `ppa:ubuntu-toolchain-r/test` (gcc-11 do NORI) e `api.launchpad.net` inacessíveis | o preparo do pod `nori-ns3` para em `add-apt-repository`; ver §C.8 |
| Pull de imagens lento (~200 KB/s em `registry.k8s.io`, `nexus3.o-ran-sc.org`) | adiantar com `sudo crictl pull <imagem>` enquanto outras etapas rodam |
| Variáveis vazias em `wsl -- bash -c '... $X ...'` chamado do Git Bash | o `$X` é expandido antes de chegar ao WSL; grave um script e rode-o por caminho `/mnt/c/...` (o mesmo de [04 §9](04_instalacao_e_operacao.md#9-solução-de-problemas)) |

### C.6 Manutenção do cluster (k8s)

Comandos do dia a dia. Rode no Ubuntu do WSL com `export KUBECONFIG=$HOME/.kube/config` (no k3s, `KUBECONFIG=/etc/rancher/k3s/k3s.yaml`; a maioria dos comandos é igual nas duas modalidades). Os que tocam no nó (`systemctl`, `crictl`, `kubeadm`) precisam de `sudo`.

#### C.6.1 Estado geral

| Para | Comando |
| :-- | :-- |
| qual cluster está ativo | `bash scripts/cluster_mode.sh status` |
| nó, versão, IP e runtime | `kubectl get nodes -o wide` |
| saúde do plano de controle | `kubectl get --raw='/readyz?verbose'` |
| todos os pods, com nó e IP | `kubectl get pods -A -o wide` |
| só o que não está pronto | `kubectl get pods -A --field-selector=status.phase!=Running` e `kubectl get pods -A \| grep -vE "Running\|Completed"` |
| eventos recentes (o primeiro lugar a olhar num erro) | `kubectl get events -A --sort-by=.lastTimestamp \| tail -30` |
| uso de CPU e memória | `kubectl top nodes` e `kubectl top pods -A --sort-by=memory` (metrics-server) |
| memória livre no WSL | `free -m` e `grep -E "MemTotal\|MemAvailable" /proc/meminfo` |
| serviços e portas (E2Term SCTP NodePort 32222) | `kubectl get svc -A` |
| volumes | `kubectl get pv,pvc -A`; dados em `/opt/local-path-provisioner/` |
| releases Helm da bancada | `helm list -A` |
| painel ao vivo da bancada | `bash scripts/observe/panel.sh` ([05](05_observabilidade_e_campanhas.md)) ou `watch -n5 kubectl get pods -A` |

#### C.6.2 Operar cargas

| Para | Comando |
| :-- | :-- |
| logs de um pod (e do contêiner anterior, após um crash) | `kubectl -n <ns> logs <pod> [-c <contêiner>] --tail=200 -f` e `kubectl -n <ns> logs <pod> --previous` |
| logs de um Deployment | `kubectl -n ricplt logs deploy/deployment-ricplt-e2term-alpha -f` |
| detalhes, eventos e motivo do último término | `kubectl -n <ns> describe pod <pod>` |
| reiniciar um componente | `kubectl -n <ns> rollout restart deploy/<nome>` e `kubectl -n <ns> rollout status deploy/<nome>` |
| reiniciar o RIC na ordem certa (E2 Setup sem resposta) | `kubectl -n ricplt rollout restart deploy/deployment-ricplt-rtmgr`, esperar pronto, depois `deployment-ricplt-e2mgr` e `deployment-ricplt-e2term-alpha` ([04 §9](04_instalacao_e_operacao.md#9-solução-de-problemas)) |
| escalar (pausar sem desinstalar) | `kubectl -n <ns> scale deploy/<nome> --replicas=0` (e `=1` para voltar) |
| entrar num contêiner | `kubectl -n <ns> exec -it <pod> -- sh` |
| acessar um serviço a partir do Windows/WSL | `kubectl -n <ns> port-forward svc/<serviço> <local>:<remota>` (ex.: `kubectl -n nonrtric port-forward svc/a1pms 8081:8081`) |
| histórico e rollback de um chart | `helm -n <ns> history <release>` e `helm -n <ns> rollback <release> <revisão>` |
| ver os valores aplicados num chart | `helm -n <ns> get values <release> --all` |
| remover um componente | `helm -n <ns> uninstall <release>` |
| remover o RIC inteiro (para trocar de release I ↔ J) | `helm -n ricplt list -q \| xargs -r -n1 helm -n ricplt uninstall` |
| apagar pods presos em `Terminating` | `kubectl -n <ns> delete pod <pod> --grace-period=0 --force` |
| limpar pods terminados | `kubectl delete pods -A --field-selector=status.phase==Succeeded` e `...==Failed` |

#### C.6.3 Nó, runtime e imagens

| Para | Comando |
| :-- | :-- |
| serviços do nó | `systemctl status kubelet containerd k8s-node-ip` e `journalctl -u kubelet -n 100 --no-pager` |
| contêineres e pods direto no runtime (quando o API server não responde) | `sudo crictl ps -a` e `sudo crictl pods` |
| logs de um contêiner pelo runtime | `sudo crictl logs <id>` |
| imagens presentes | `sudo crictl images` |
| baixar imagem antes de implantar | `sudo crictl pull <imagem>` |
| importar imagem construída no Docker | `docker save <img:tag> \| sudo ctr -n k8s.io images import -` |
| liberar espaço de imagens sem uso | `sudo crictl rmi --prune` |
| espaço em disco do runtime e dos volumes | `sudo du -sh /var/lib/containerd /opt/local-path-provisioner` e `df -h /` |
| isolar o nó para manutenção | `kubectl cordon <nó>` / `kubectl drain <nó> --ignore-daemonsets --delete-emptydir-data` / `kubectl uncordon <nó>` (nó único: o drain para a bancada) |

#### C.6.4 Certificados, etcd e atualização

| Para | Comando |
| :-- | :-- |
| validade dos certificados do kubeadm (1 ano) | `sudo kubeadm certs check-expiration` |
| renovar os certificados | `sudo kubeadm certs renew all`, depois `sudo systemctl restart kubelet` e recopiar `/etc/kubernetes/admin.conf` para `~/.kube/config` |
| backup do etcd | `sudo crictl exec $(sudo crictl ps -q --name etcd) etcdctl --endpoints=https://127.0.0.1:2379 --cacert=/etc/kubernetes/pki/etcd/ca.crt --cert=/etc/kubernetes/pki/etcd/server.crt --key=/etc/kubernetes/pki/etcd/server.key snapshot save /var/lib/etcd/snapshot-$(date +%F).db` |
| backup da configuração do cluster | `sudo tar czf ~/k8s-backup-$(date +%F).tgz /etc/kubernetes /var/lib/etcd/snapshot-*.db` |
| atualizar o Kubernetes (patch da mesma minor) | `sudo apt-mark unhold kubeadm && sudo apt-get install -y kubeadm=<versão>`, `sudo kubeadm upgrade plan`, `sudo kubeadm upgrade apply v<versão>`, depois o mesmo para `kubelet kubectl`, `sudo systemctl restart kubelet` e `apt-mark hold` de novo; atualize `K8S_*` em `install_k8s_kubeadm.sh` |
| recriar o cluster do zero | `sudo bash scripts/install_k8s_kubeadm.sh --reset` e depois `sudo bash scripts/install_k8s_kubeadm.sh` (os volumes `local-path` em `/opt/local-path-provisioner` sobrevivem, mas os PVCs não) |

### C.7 Diagnóstico de erros

Roteiro: `kubectl get pods -A` → `kubectl -n <ns> describe pod <pod>` (seção *Events* e *Last State*) → `kubectl -n <ns> logs <pod> --previous` → `kubectl get events -A --sort-by=.lastTimestamp` → `journalctl -u kubelet`.

| Sintoma | Causa provável | Verificar e corrigir |
| :-- | :-- | :-- |
| `ImagePullBackOff` / `ErrImagePull` | registro inacessível ou lento, tag errada | `describe pod` mostra a imagem e o erro; testar `sudo crictl pull <imagem>`; imagens locais (`iqos-xapp-rdl`) precisam de `imagePullPolicy: Never/IfNotPresent` e de estar no containerd (`sudo crictl images \| grep iqos`) |
| `ErrImageNeverPull` | imagem local ausente no containerd do cluster ativo | importar com `docker save ... \| sudo ctr -n k8s.io images import -` (k8s) ou `sudo k3s ctr images import -` (k3s); `deploy_helm.sh` já faz |
| `ContainerCreating` por muito tempo | imagem grande ainda baixando, volume não montado ou CNI sem IP | `describe pod` (eventos `Pulling`, `FailedMount`, `FailedCreatePodSandBox`); `kubectl -n kube-flannel logs ds/kube-flannel-ds` |
| `FailedCreatePodSandBox ... failed to set up pod network` | Flannel fora do ar ou restos de rede do k3s | `kubectl -n kube-flannel get pods`; `ip -br addr show cni0 flannel.1` (sub-rede 10.244.x no k8s); ao alternar de cluster use sempre `cluster_mode.sh`, que limpa `cni0`/`flannel.1` |
| `CrashLoopBackOff` | o processo sai logo após iniciar | `kubectl logs --previous`; no RIC, verifique se o DBaaS está pronto antes dos outros (`statefulset-ricplt-dbaas-server-0`) |
| `OOMKilled` (em *Last State*) | limite de memória do contêiner ou WSL sem memória | `kubectl top pods -A`; `free -m`; aumentar `resources.limits` no chart ou a memória do WSL (`.wslconfig`); não aumente `build.jobs` do NORI |
| `Pending` | sem recursos, PVC sem volume ou taint | `describe pod` (`Insufficient memory`, `unbound PersistentVolumeClaims`, `untolerated taint`); `kubectl get pvc -A`; nó único: `kubectl taint nodes --all node-role.kubernetes.io/control-plane-` |
| `Evicted` | pressão de disco ou memória no nó | `kubectl describe node \| grep -A5 Conditions`; liberar disco (`sudo crictl rmi --prune`, runs antigos do NORI) e apagar os pods `Evicted` |
| nó `NotReady` | kubelet parado, CNI ausente ou WSL reiniciado | `systemctl status kubelet`; `journalctl -u kubelet -n 50`; `ip addr show k8s0` (deve ter 10.250.0.10; senão `sudo systemctl restart k8s-node-ip kubelet`) |
| `The connection to the server 10.250.0.10:6443 was refused` | API server ainda subindo, kubelet parado ou modo k3s ativo | `bash scripts/cluster_mode.sh status`; `sudo crictl ps --name kube-apiserver`; esperar ~1 min após `wsl` religar |
| `x509: certificate has expired or is not yet valid` | certificados do kubeadm vencidos (1 ano) ou relógio do WSL atrasado | `sudo kubeadm certs check-expiration`; `date` (se atrasado, `wsl --shutdown` sincroniza o relógio) |
| cluster cai sozinho depois de um tempo | o WSL desligou a distribuição (nenhuma sessão aberta) | manter `wsl -d Ubuntu -- sleep infinity` aberto (§C.2) |
| NetworkPolicy não tem efeito | kube-router ausente (só Flannel) | `kubectl -n kube-system get ds kube-router`; reinstalar com `install_k8s_kubeadm.sh` (`NETPOL=1`) |
| DNS de serviço não resolve dentro do pod | CoreDNS fora do ar | `kubectl -n kube-system get pods -l k8s-app=kube-dns`; teste: `kubectl run -it --rm dns --image=busybox:1.36 --restart=Never -- nslookup service-ricplt-e2term-sctp-alpha.ricplt` |
| E2 Setup do NORI sem resposta | RIC subiu fora de ordem ou SCTP indisponível | `lsmod \| grep sctp`; reinício ordenado do RIC (§C.6.2); logs `kubectl -n ricplt logs deploy/deployment-ricplt-e2term-alpha` |
| subscrição volta com `ErrorSource: RTMGR` | A1 Mediator ausente: o RtMgr espera por ele | `kubectl -n ricplt get pods \| grep a1mediator` ([04 §7.2](04_instalacao_e_operacao.md#72-near-rt-ric-o-ran-sc-release-j)) |
| `helm upgrade` falha com `another operation is in progress` | release presa em `pending-*` | `helm -n <ns> history <release>`; `helm -n <ns> rollback <release> <última revisão boa>` |
| `crictl` reclama de `/run/k3s/containerd/containerd.sock` | link do k3s no PATH | `which crictl` deve ser `/usr/bin/crictl` no modo k8s (`cluster_mode.sh k8s` renomeia o link) |
| A1-PMS em `CrashLoopBackOff` com `NullPointerException ... CgroupV2Subsystem.getInstance` | bug do JDK 17 da imagem 2.8.0 com cgroup v2 + driver systemd (kubeadm) | já tratado no chart (`-XX:-UseContainerSupport` em `javaOptions`, achado 79 de [07](07_certificacao_e_achados.md)); se alterar `javaOptions`, mantenha a opção |
| CronJob `kg-neo4j-export` com conexão recusada, ou rota RMR da governança sem destino | Service da RDL com nome diferente do esperado | `kubectl -n ricxapp get svc \| grep rdl` deve listar `service-ricxapp-iqos-xapp-rdl-http` e `-rmr` (achado 78); reinstale o chart `iqos-xapp-rdl` atual |
| pod `nori-ns3` parado em `add-apt-repository` | PPA do gcc-11 inacessível | `--set image=ubuntu:22.04 --set toolchain.gcc11Source=distro --set aptMirror=http://br.archive.ubuntu.com/ubuntu/` (achado 80); no orquestrador, `NORI_IMAGE=ubuntu:22.04 NORI_GCC11=distro APT_MIRROR=...` |
| `nori-ns3` demora horas para ficar pronto depois de cada reinício do pod (log parado em `Get:` do apt) | o contêiner perde o FS e o `entrypoint.sh` reinstala os pacotes de sistema; numa rede lenta (40–75 kB/s até os espelhos em 2026-12-01), o `apt-get update` sozinho levou 20 min | desde 2026-12-02 o apt usa um cache no volume (`/workspace/apt-cache`, README do chart): só o primeiro início baixa tudo. Confira com `kubectl -n ricsim logs deploy/nori-ns3 \| grep -E 'apt:'`, que deve mostrar `listas do volume (...); sem update` |
| pod `nori-ns3` reinicia sem parar (`BackOff`), *Last State* `exitCode: 7`, log `ERRO: patch 0001-rc-control-ack.patch não se aplica ao NORI` | chart anterior a 2026-12-02: o teste "já aplicado" um a um falha com os patches sobrepostos (achado 86) | `bash scripts/conferir_patches_nori.sh` (saída 0: a árvore está certa e só o teste falhava); atualizar o chart (`helm upgrade nori-ns3 deploy/helm/nori-ns3 -n ricsim -f <(helm -n ricsim get values nori-ns3 -o yaml)`); o pod novo fica READY sem recompilar |
| fase `governanca` falha com `NetworkPolicy "e2term-rmr-data-rdl-only" ... exists and cannot be imported into the current release` | sobra de uma implantação anterior com a release `ric-governance` em outro namespace (o fluxo atual instala no `ricplt`, com `values-rdl-pods.yaml`) | `helm list -A \| grep ric-governance`; `helm -n <namespace antigo> uninstall ric-governance` e repetir `bash scripts/implantar_servidor.sh governanca` |
| releases antigas ocupando memória depois de migrar para a bancada de pods | xApps de referência e RDL autônoma (`ricxapp-qos-xslice`, `ricxapp-energy-saving`, `ricxapp-traffic-steering`, `ricxapp-iqos-xapp-rdl`) não fazem parte do `implantar_servidor.sh tudo` | `helm -n ricxapp uninstall <release>`; a RDL roda na kpm-probe (fase `rdl`) e as proponentes em `xapps-proponentes` |
| logs do NORI: acompanhar a compilação | — | `kubectl -n ricsim logs -f deploy/nori-ns3`; pronto quando `/workspace/READY` existe: `kubectl -n ricsim exec deploy/nori-ns3 -- ls /workspace/READY` |

### C.8 Estado desta instalação (2026-11-30)

Windows 11 + WSL2 Ubuntu 24.04 (kernel 6.18, 10 GB e 4 CPUs no WSL), modalidade **k8s** ativa, branch `malha-fechada` da Fase 1 com a modalidade k8s por cima. O k3s v1.36.4 continua instalado e desabilitado (`cluster_mode.sh k3s` o religa). Implantação pelo `implantar_servidor.sh` (fases `rtmgr` a `ordem`), com `NORI_IMAGE=ubuntu:22.04 NORI_GCC11=distro APT_MIRROR=http://br.archive.ubuntu.com/ubuntu/`.

| Componente | Namespace | Estado | Verificação |
| :-- | :-- | :-- | :-- |
| Kubernetes v1.36.7 (kubeadm), Flannel, kube-router, local-path, metrics-server | `kube-system`, `kube-flannel`, `local-path-storage` | pronto | nó `Ready` em 10.250.0.10; StorageClass `local-path` padrão |
| RtMgr corrigido (patch `0001-rotas-ack-so-para-quem-declara`) | — | compilado | sha256 `4e1527ff602f…`, idêntico ao da estação anterior (build reprodutível) |
| Near-RT RIC **Release J** (DBaaS 0.6.4, AppMgr 0.5.8, RtMgr 0.9.6 + patch, E2Mgr 6.0.6, E2Term 6.0.6, SubMgr 0.10.2, A1 Mediator 3.2.2) | `ricplt` | 7/7 prontos | `bancada_ordem.sh verificar`: E2Term depois do RtMgr, rota do E2 Setup (12001 → E2Mgr) presente, 13 xApps registradas = 13 com pod |
| Non-RT RIC: A1-PMS 2.8.1 (`A1MediatorAdapterI`) e rApps (Resource_Optimizer_GR, governança) | `nonrtric` | prontos | — |
| RDL-N1 + RDL-N2 na kpm-probe (`RDL_LEVEL=N12`, `rc.decision: xapps`) e 11 xApps proponentes | `ricxapp` | prontas | — |
| TS original (`ric-app-ts` beb44e0) e pod AD/QP | `ricxapp` | prontos | pacote compilado aqui (RMR 4.9.4 `f447e29`, xapp-frame-cpp `j-release` `86cba26`; 84 bibliotecas, `MANIFEST.sha256` conferido) |
| Governança (`ric-governance`, `values-rdl-pods.yaml`) | `ricplt` | aplicada pelo kube-router | RDL → E2Term permitida; proponente → E2Term **bloqueada**; proponente → RDL e rApp → RDL permitidas |
| Grafo de conhecimento: Neo4j 5.26 + CronJob | `nonrtric` | pronto | exportação da RDL da kpm-probe: 15 nós, 22 arestas, `status: OK` |
| Bancada NORI (ns-3.42 + 5G-LENA + NORI, patches 0001–0004, `ubuntu:22.04`, g++ 11.4) | `ricsim` | pronta | compilação inicial em 35 min (`build.jobs: 2`), recompilação incremental com os patches 0002–0004 |
| Fase 1: testes | — | **604 passando**, 4 pulados | `pytest -q` |
| Fase 2 (RDL-N2/MAPPO, torch 2.15 CPU) | — | **55 passando** | com a Fase 1 da `malha-fechada` em modo editável (§C.4) |

Correções feitas durante a instalação: achados 77–81 de [07](07_certificacao_e_achados.md).

#### C.8.1 Cadeia E2 com a Release J

`RC_MODE=xapps bash scripts/run_nori_scenario.sh S8 9401`, execução `nori_S8_B3_seed9401` (evidência local, não versionada):

| Elo | Resultado |
| :-- | :-- |
| E2 Setup, Subscription, KPM_t0, RIC Control, ACK, KPM_t1 | presentes no PCAP (quadros #002, #040, #118, #121, #122, #143) |
| Decisão | Control decidido pela RDL-N1 a partir do KPM_t0 (`decision_source: H_RDL`); cotas SST 1 = 80 %, SST 2 = 20 % |
| ACK com várias xApps no RIC | recebido pela kpm-probe e correlacionado (1,7 ms), com 13 xApps registradas e o RtMgr corrigido |
| Indications | 76 recebidas pela xApp, todas casadas por sha256 com o PCAP |
| Certificador (tshark 4.2.2) | G0, **G1** e **G3** certificados; G4 não certificado (efeito `INCONSISTENT` em v5 e v6); G5/G6 bloqueados (exigem a campanha pareada) |
| Efeito na RAN | as duas fatias subiram ~25 % depois do Control (o teto de 20 % do SST 2 previa queda); a simulação terminou 71 s atrás do tempo real nesta estação de 4 CPUs, e o R7 acusa o SO 22.04 contra o 20.04 do lock |

A causa do `INCONSISTENT` não foi investigada: entram a base 22.04 do NORI, a calibração feita em outra estação e o atraso do tempo real com 4 CPUs (achados 73 e 75).

### C.9 Ordem de subida: comando, espera e erros por item

Esta seção junta, item a item, a ordem de subida da bancada no k8s, o comando que sobe ou reinicia cada item, quanto esperar e os erros que aparecem. A ordem e as regras de reinício do RIC vêm de [04 §7.0](04_instalacao_e_operacao.md#70-sequência-de-implantação-manual-e-automatizada). Os tempos foram medidos nesta estação em 2026-12-01, depois de um `wsl --shutdown`. A estação tem 4 CPUs e 10 GB no WSL. Os comandos rodam no Ubuntu do WSL, a partir de `~/XApp-RDL-F1`, com `export KUBECONFIG=$HOME/.kube/config`.

#### C.9.1 Itens na ordem

A coluna "Espera medida" vai do início do contêiner até o pod ficar `Ready`. Numa estação maior, os tempos tendem a ser menores. O tempo do NORI depende da rede.

| Ordem | Item | Comando (subir ou reiniciar) | Espera medida | Pronto quando | Erros possíveis: sintoma → correção |
| --: | :-- | :-- | :-- | :-- | :-- |
| 0 | Sessão do Ubuntu no WSL | PowerShell: `wsl -d Ubuntu -- sleep infinity` (deixe aberto) | imediata | `wsl -l -v` mostra `Ubuntu Running` | **O cluster cai alguns segundos depois de cada comando.** Sem sessão aberta, o WSL desliga a distribuição: o systemd e o kubelet não a seguram. Mantenha a sessão aberta. **`Wsl/Service/E_UNEXPECTED` ao abrir o Ubuntu** → `wsl --shutdown` e abrir de novo. Isso derruba todas as distribuições, inclusive a `Ubuntu-20.04`. |
| 1 | Nó: containerd, kubelet e IP 10.250.0.10 (`k8s0`) | sobem com o systemd; à mão: `sudo systemctl restart k8s-node-ip kubelet` | containerd e kubelet cerca de 10 s depois da distribuição | `systemctl is-active containerd kubelet`; `ip -br addr show k8s0` | **`systemd-sysctl` em `failed` (`systemctl --failed`)** → inofensivo se `net.ipv4.ip_forward`, `net.bridge.bridge-nf-call-iptables` e `-ip6tables` estiverem em 1 (`cat /proc/sys/net/...`). **kubelet com `node "<nó>" not found`** → normal até o API server subir. |
| 2 | Plano de controle (etcd, kube-apiserver, controller-manager, scheduler; pods estáticos) | sobe com o kubelet | 12 a 17 s; o API respondeu cerca de 15 s depois de abrir a distribuição | `kubectl get --raw=/readyz` devolve `ok` | **`connection to the server 10.250.0.10:6443 was refused`** → esperar. Se passar de 1 min: `sudo crictl ps --name kube-apiserver`. Se a distribuição caiu, ver o item 0. **Script fala com o cluster errado** → os scripts escolhem o k3s quando o serviço `k3s` está ativo; exporte `KUBECONFIG=$HOME/.kube/config`. |
| 3 | Rede e serviços do cluster (Flannel, kube-proxy, kube-router, CoreDNS, local-path, metrics-server) | sobem sozinhos | 0 a 6 s; metrics-server, 21 s | `kubectl get pods -n kube-system -n kube-flannel` prontos; `kubectl top node` responde | **Flannel em `Error` logo depois do reinício** → some sozinho quando o API sobe. **`kubectl top`: `metrics not available yet`** → esperar 1 min. |
| 4 | DBaaS (Redis do RIC) | primeira vez: `bash scripts/deploy_ric.sh`; reinício: `kubectl -n ricplt rollout restart statefulset/statefulset-ricplt-dbaas-server` | 16 s | pod `statefulset-ricplt-dbaas-server-0` em 1/1 | **Volta vazio a cada reinício** (Redis sem persistência): somem os tipos de política A1 e o estado do RNIB. Refaça os itens 10 e 14. |
| 5 | AppMgr | `bash scripts/deploy_ric.sh` | pronto ao iniciar | pod 1/1 | xApp registrada sem pod: o RtMgr espera cerca de 12 s por ela a cada distribuição de rotas ([04 §7.0](04_instalacao_e_operacao.md#70-sequência-de-implantação-manual-e-automatizada)). |
| 6 | RtMgr (com o patch das rotas de ACK) | `bash scripts/deploy_ric.sh` | 16 s | pod 1/1; `sha256sum` do binário = `4e1527ff602f…` (§C.8) | **RtMgr reiniciado depois do E2Term:** E2 Setup Failure, com `E2TAddress doesn't exist` no log do RtMgr → reiniciar o E2Term (item 8). |
| 7 | E2Mgr, SubMgr e A1 Mediator | `bash scripts/deploy_ric.sh` | E2Mgr 11 s; SubMgr 38 s; A1 Mediator 31 s | pods 1/1 | **A1 Mediator com `Policy Type Not Found` e A1-PMS com `503 Service Unavailable from PUT .../a1mediator...`** → o DBaaS voltou vazio; ver o item 10. |
| 8 | E2Term | `kubectl -n ricplt rollout restart deploy/deployment-ricplt-e2term-alpha` e `kubectl -n ricplt rollout status deploy/deployment-ricplt-e2term-alpha --timeout=300s` | **174 s**, o mais lento do RIC | pod 1/1, iniciado depois do RtMgr | **E2Term iniciado antes do RtMgr** → `bash scripts/bancada_ordem.sh reparar`, que o reinicia. |
| 9 | Tabela de rotas no E2Term (12001 → E2Mgr) | automática (o RtMgr distribui) | cerca de 5 min depois do início do E2Term (2,4 min depois de ele ficar pronto) | `bancada_ordem.sh verificar`, passo 3 em `OK` | **NORI conectou antes da tabela:** o E2Term descarta o E2 Setup com `RMR_ERR_NOENDPT` para o tipo 12001 → esperar o passo 3 antes de rodar o NORI. |
| 10 | Tipos de política A1 no A1 Mediator (20000, 20001, 20002, 21000, 21001) | `$VENV/bin/python scripts/a1/register_policy_types.py --a1-url http://$(kubectl -n ricplt get svc service-ricplt-a1mediator-http -o jsonpath='{.spec.clusterIP}'):10000`. Também rodam no `deploy_a1pms.sh` e no `deploy_rapps.sh`. | imediato; o A1-PMS sincroniza a cada minuto | `GET http://a1pms.nonrtric:8081/a1-policy/v2/rics` mostra `ric1` com `"state":"AVAILABLE"` e os 6 tipos (estes 5 mais o 20008 do item 14) | **`.../bin/python: No such file or directory`** → o padrão dos scripts é `~/.venvs/xapp-rdl`, mas nesta estação o venv é `~/XApp-RDL-F1/.venv`. Use `VENV=$HOME/XApp-RDL-F1/.venv` (ou `PYTHON=...`). |
| 11 | A1-PMS (Non-RT RIC) | `bash scripts/smo/deploy_a1pms.sh`; reinício: `kubectl -n nonrtric rollout restart deploy/a1pms` | 22 s | pod 1/1 e `ric1` `AVAILABLE` (item 10) | **`ric1` em `UNAVAILABLE`, `Synchronization failure for ric: ric1`** → faltam tipos no A1 Mediator (itens 10 e 14). **`NullPointerException ... CgroupV2Subsystem`** → já tratado no chart (§C.7). |
| 12 | kpm-probe (RDL-N1 + RDL-N2) | `RDL_LEVEL=N12 bash scripts/deploy_kpm_probe.sh -f deploy/helm/xapp-kpm-probe/values-rdl-pods.yaml` | 77 s | pod 1/1 e evento `rmr_ready` no `/data/logs/kpm_probe_events.jsonl` | **Sonda de prontidão com `503` no primeiro minuto** → normal (venv do volume e RMR subindo). **`run_nori_scenario.sh` para com código 3 ("não está pronta em modo catalog")** → rode com `RC_MODE=xapps` (§C.8.1). |
| 13 | xApps proponentes (11 pods) | `bash scripts/deploy_xapps.sh` | 60 a 71 s cada | pods 1/1; `bancada_ordem.sh verificar`, passo 4 em `OK` | **`FALHA xapp-<nome> subiu antes do RtMgr`** (depois de um reinício do WSL, o kubelet sobe tudo de uma vez; em 2026-12-01 foi a `xapp-qslice`) → `bash scripts/bancada_ordem.sh reparar`, cerca de 25 s por xApp. |
| 14 | TS original e pod AD/QP (tipo 20008) | `TS_BUNDLE_DIR=... bash scripts/deploy_ts_original.sh`; reinício do AD/QP: `kubectl -n ricxapp rollout restart deploy/xapp-ts-adqp` | TS pronto ao iniciar; AD/QP 71 s | o tipo `20008` aparece no A1-PMS | **20008 ausente** (o AD/QP registra o tipo ao subir; se subiu antes do DBaaS, o registro se perde) → reiniciar o AD/QP. |
| 15 | rApps (GreenRAN ResourceOptimizer e governança) | `bash scripts/deploy_rapps.sh`; reinício: `kubectl -n nonrtric rollout restart deploy/rapp-governance deploy/rapp-greenran-optimizer` | cerca de 20 s depois de o A1-PMS ver o `ric1` | pods 1/1; log com `A1-PMS ...: HTTP 200` | **`CrashLoopBackOff` com `HTTP 423 ... Near-RT RIC: is not operational, id: ric1, state: UNAVAILABLE`** → itens 10 e 14, depois `rollout restart`. Sem o restart, o backoff pode levar até 5 min para tentar de novo. |
| 16 | Neo4j e exportação do grafo (CronJob a cada minuto) | `bash scripts/implantar_servidor.sh grafo` | Neo4j 31 s | job `kg-neo4j-export-*` em `Completed`, com `"status": "OK"` no log | **`URLError: <urlopen error timed out>`** → a kpm-probe ainda não está pronta; passa sozinho no minuto seguinte. |
| 17 | NORI (ns-3 + 5G-LENA + NORI) | primeira vez: `bash scripts/implantar_servidor.sh nori`; depois sobe sozinho | **a cada reinício do pod**, refaz `apt-get update` e `apt-get install`, porque o sistema de arquivos do contêiner não persiste. As compilações são puladas pelos *stamps* no volume. Em 2026-12-01, o `apt-get update` levou 20 min 15 s (49,8 MB a 41 kB/s, pelo espelho `br.archive.ubuntu.com`), e o `apt-get install` veio depois. Com o cache do apt no volume (PR #9, `/workspace/apt-cache`), só o primeiro início baixa tudo. | `kubectl -n ricsim exec deploy/nori-ns3 -- test -f /workspace/READY && echo pronto` | **Log parado em `Get:` por muitos minutos** → rede lenta até o espelho; ver §C.5 (espelho e tempo limite do apt). **Parado em `add-apt-repository`** → PPA inacessível; use `NORI_IMAGE=ubuntu:22.04 NORI_GCC11=distro` (§C.7). |
| 18 | Verificação final | `bash scripts/bancada_ordem.sh verificar` | 5 s | código 0 | **Código 1** → o próprio script diz qual passo falhou; `reparar` corrige o RIC e as xApps. O `run_nori_scenario.sh` para com código 5 se a bancada estiver fora de ordem. |

Descrição: uma linha por item da bancada, na ordem de subida. A coluna de erros traz o sintoma visto no log ou no `kubectl` e a correção.

#### C.9.2 Depois de reiniciar o WSL

Com o WSL reiniciado, o kubelet sobe tudo de uma vez e não segue ordem nenhuma. Em 2026-12-01, o DBaaS subiu 11 s depois do RtMgr e do A1 Mediator, e uma xApp subiu antes do RtMgr. Sequência para voltar a uma bancada pronta:

1. No PowerShell, abra e deixe aberta a sessão: `wsl -d Ubuntu -- sleep infinity` (item 0).
2. No Ubuntu, espere o API server (cerca de 15 s) e os pods do RIC e das xApps (cerca de 3,5 min; o E2Term é o último):

   ```bash
   export KUBECONFIG=$HOME/.kube/config
   until kubectl get --raw=/readyz >/dev/null 2>&1; do sleep 5; done
   kubectl get pods -A | grep -vE 'Running|Completed'
   ```

3. Corrija a ordem do RIC e das xApps (item 13):

   ```bash
   bash scripts/bancada_ordem.sh reparar
   ```

4. Recrie os tipos A1, que o DBaaS perdeu (itens 10 e 14), e reinicie os rApps (item 15):

   ```bash
   export VENV=$HOME/XApp-RDL-F1/.venv
   A1_IP=$(kubectl -n ricplt get svc service-ricplt-a1mediator-http -o jsonpath='{.spec.clusterIP}')
   $VENV/bin/python scripts/a1/register_policy_types.py --a1-url http://$A1_IP:10000
   kubectl -n ricxapp rollout restart deploy/xapp-ts-adqp
   kubectl -n ricxapp rollout status deploy/xapp-ts-adqp --timeout=600s
   kubectl -n nonrtric rollout restart deploy/rapp-governance deploy/rapp-greenran-optimizer
   ```

5. Espere o NORI (item 17). Ele é o último e o mais demorado:

   ```bash
   kubectl -n ricsim logs -f deploy/nori-ns3          # Ctrl+C quando aparecer o READY
   kubectl -n ricsim exec deploy/nori-ns3 -- test -f /workspace/READY && echo pronto
   ```

6. Confira tudo antes de simular (item 18):

   ```bash
   bash scripts/bancada_ordem.sh verificar
   ```

Sem o NORI, os passos 2 a 4 somam cerca de 7 min de espera em 2026-12-01. O NORI levou mais de 20 min só no `apt-get update`.

#### C.9.3 Folga para mais xApps

Medição de 2026-12-01, com a bancada completa (13 xApps, RIC, A1-PMS, Neo4j, rApps) e o NORI ainda sem simulação:

| Recurso | Alocável | Pedido (*requests*) | Limite (*limits*) | Uso real |
| :-- | --: | --: | --: | --: |
| CPU | 4 | 2,865 (71 %) | 1 (25 %) | 0,46 (11 %) |
| Memória | 9,6 GiB | 3,8 GiB (39 %) | 9,2 GiB (95 %) | 2,9 GiB (29 %) |

Descrição: totais do nó (`kubectl describe node` e `kubectl top node`).

- **Cada xApp proponente** pede 20m de CPU e 64 Mi de memória, com limite de 192 Mi, e usa cerca de 46 Mi parada. Pelos pedidos, cabem dezenas de xApps a mais.
- **O que limita de fato é a CPU durante a simulação.** Com 4 CPUs, a execução `nori_S8_B3_seed9401` terminou 71 s atrás do tempo real (§C.8.1). Cada xApp nova tira CPU do ns-3 quando processa KPM.
- **A soma dos limites de memória já chega a 95 % do nó.** Se várias xApps chegarem perto do limite ao mesmo tempo, o kernel começa a matar processos por falta de memória. Ao acrescentar xApps, acompanhe `kubectl top pods -A` durante uma execução, ou reduza os limites.
