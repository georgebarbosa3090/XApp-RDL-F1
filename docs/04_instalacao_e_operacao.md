# 04 — Instalação e operação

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

A cadeia E2 só sobe se os componentes subirem e reiniciarem numa ordem certa. As tentativas `nori_S8_B3_simtime_seed9306` a `9308` (29/11) saíram sem cadeia E2 por três quebras dessa ordem ([doc 17](17_ric_real_em_todas_simulacoes.md) §6.4, achado 75).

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

**Comando, tempo de espera medido e erros possíveis de cada item**, inclusive o Non-RT RIC, os tipos A1, os rApps, o grafo e o NORI, e a sequência depois de reiniciar o WSL: [20 §9](20_clusters_k3s_e_k8s.md#9-ordem-de-subida-comando-espera-e-erros-por-item).

**Sequência automatizada:** [`bancada_ordem.sh`](../scripts/bancada_ordem.sh).
- `verificar` só lê. Ele confere os nove passos pelos instantes de início dos contêineres, pela última tabela completa do RtMgr, pelo registro do AppMgr e pelo estado do NORI. Termina com código 0 quando está tudo em ordem.
- `reparar` reinicia, na ordem, só o que estiver fora dela: primeiro o E2Term, se for anterior ao RtMgr, esperando a tabela com a rota 12001; depois as xApps anteriores ao RtMgr. No fim, verifica de novo.
- O [`run_nori_scenario.sh`](../scripts/run_nori_scenario.sh) chama o `verificar` antes de cada execução e para com código 5 se a bancada estiver fora de ordem. `SKIP_ORDER_CHECK=1` pula a verificação.
- A checagem de "simulação rodando" ignora processos zumbis (`<defunct>`), que sobram no pod do NORI quando uma execução é interrompida.

```bash
bash scripts/bancada_ordem.sh verificar
bash scripts/bancada_ordem.sh reparar
```

**Bancada completa numa estação maior.** [`implantar_servidor.sh`](../scripts/implantar_servidor.sh) sobe todos os componentes nessa ordem, inclusive o Non-RT RIC, os rApps, a observabilidade, o grafo e o NORI, depois de conferir a estação (`pre`). Requisitos e preparação estão no [docs/18](18_implantacao_em_servidor.md).

### 7.1 Cluster: k3s nativo ou Kubernetes (kubeadm)

A bancada roda em duas modalidades de cluster, instaladas lado a lado e alternadas com `scripts/cluster_mode.sh {k3s|k8s|status}` (só uma ativa por vez). Esta seção descreve o k3s; a modalidade **k8s** (Kubernetes upstream v1.36 via `kubeadm`, com Flannel, kube-router para NetworkPolicy e `local-path`), a manutenção do cluster e o diagnóstico de erros estão em [20 — Clusters k3s e k8s](20_clusters_k3s_e_k8s.md). Os scripts escolhem o `KUBECONFIG` pelo cluster ativo.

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

[`deploy_ric.sh`](../scripts/deploy_ric.sh) implanta, sem sudo e em primeiro plano, só os componentes da cadeia E2 (DBaaS, AppMgr, RtMgr, E2Mgr, E2Term, SubMgr) e o A1 Mediator a partir do `ric-dep`. O padrão é o Release J (branch `j-release`, commit `505e5ef`, receita [`recipe_ric_j_release_e2.yaml`](../deploy/ric/recipe_ric_j_release_e2.yaml)); com `RIC_RELEASE=i`, o Release I (commit `0a6f18e`, [`recipe_ric_i_release_e2.yaml`](../deploy/ric/recipe_ric_i_release_e2.yaml)). As receitas têm as mesmas imagens e tags das receitas oficiais; no J mudam E2Term e E2Mgr (6.0.6), SubMgr (0.10.2) e AppMgr (0.5.8), e RtMgr, A1 Mediator e DBaaS ficam iguais ao I ([docs/17](17_ric_real_em_todas_simulacoes.md) §2):

```bash
bash deploy/ric/rtmgr-rdl/build_rtmgr_rdl.sh tudo   # uma vez: RtMgr 0.9.6 com o patch das rotas de ACK
bash scripts/deploy_ric.sh                    # implanta ou atualiza (Release J)
RIC_RELEASE=i bash scripts/deploy_ric.sh      # Release I
RTMGR_PATCHED=0 bash scripts/deploy_ric.sh    # RtMgr com o binário da imagem oficial
RIC_DBAAS_STORAGECLASS=<classe> bash scripts/deploy_ric.sh   # DBaaS persistente numa StorageClass escolhida
RIC_DBAAS_PERSIST=0 bash scripts/deploy_ric.sh                # DBaaS sem disco (chart oficial)
bash scripts/deploy_ric.sh --status           # pods, serviços e releases
```

- **DBaaS persistente (padrão desde 3/12/2026; achado 85, gate GA1).** O pós-renderizador monta o ConfigMap do DBaaS em `/conf`, cria um PVC `data` em `/data` (`RIC_DBAAS_PERSIST_SIZE`, padrão `1Gi`; StorageClass padrão do cluster ou `RIC_DBAAS_STORAGECLASS`) e liga o AOF do Redis. Tipos e políticas A1, RNIB, subscrições e estado da RDL sobrevivem ao reinício do pod. Quando a persistência muda, o script recria o StatefulSet do DBaaS (o DBaaS reinicia); depois rode `bash scripts/bancada_ordem.sh reparar`. No testbed, use uma StorageClass com `reclaimPolicy: Retain`. Detalhes e verificação no docs/23 §6.6.

- **RtMgr com patch** ([docs/17](17_ric_real_em_todas_simulacoes.md) §6.2): o pod usa a imagem oficial 0.9.6 com um binário montado sobre `/rtmgr`, compilado do j-release com o patch [`0001-rotas-ack-so-para-quem-declara.patch`](../deploy/ric/rtmgr-rdl/0001-rotas-ack-so-para-quem-declara.patch).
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
| [`0002-rdl-controles-e2`](../deploy/helm/nori-ns3/files/patches/0002-rdl-controles-e2.patch) | controles da RDL em várias células: handover, offset A3 e peso do escalonador (E2SM-RC); estado e potência da célula (E2SM-CCC), com ACK ou Failure ([17 §4](17_ric_real_em_todas_simulacoes.md)) |
| [`0003-rdl-cenarios-multicelula`](../deploy/helm/nori-ns3/files/patches/0003-rdl-cenarios-multicelula.patch) | exemplo `nori-rdl-multicell`, com um nó E2 por gNB ([17 §4](17_ric_real_em_todas_simulacoes.md)) |
| [`0004-rdl-control-no-tempo-simulado`](../deploy/helm/nori-ns3/files/patches/0004-rdl-control-no-tempo-simulado.patch) | o RIC Control e o primeiro relatório de cada subscrição rodam no tempo simulado corrente, e não no de parede ([17 §6.2](17_ric_real_em_todas_simulacoes.md), achado 73) |
| [`0005-rdl-medidas-kpm`](../deploy/helm/nori-ns3/files/patches/0005-rdl-medidas-kpm.patch) | medidas do KPM para as xApps em malha fechada: RSRP por célula e RSRQ pelo modelo de propagação, fila e descarte do RLC, atraso do SDU com a espera na fila, PRBs reais da BWP, `PEE.AvgPower` e vazão por UE pela janela real ([23 §5](23_relatorio_tecnico_patches_nori.md)) |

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
- O `xapp-ts-original` não foi reimplantado. A bancada completa vai para uma estação maior ([docs/18](18_implantacao_em_servidor.md)).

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
