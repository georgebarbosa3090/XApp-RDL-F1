# 04 — Instalação e operação

Este documento reúne: [Parte A — Implantação da bancada completa em servidor](#parte-a--implantação-da-bancada-completa-em-servidor); [Parte B — Comandos para rodar no servidor](#parte-b--comandos-para-rodar-no-servidor); [Parte C — Bancada em k3s ou em Kubernetes (kubeadm): duas modalidades de cluster](#parte-c--bancada-em-k3s-ou-em-kubernetes-kubeadm-duas-modalidades-de-cluster); [Parte D — Ordem de subida da bancada, componente por componente](#parte-d--ordem-de-subida-da-bancada-componente-por-componente).

Como preparar o ambiente, executar cenários e experimentos, rodar campanhas, certificar a evidência e implantar a bancada NORI. O que cada componente faz e como eles se registram está em [01](01_componentes_e_fluxos.md); os resultados, em [06](06_metodologia_e_resultados.md). Os comandos foram usados neste projeto em Windows 11 com WSL2 (Ubuntu 24.04).

> Texto resumido em 2026-12-15; a versão completa está no histórico do git (commit `9b153425`).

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
- **Python 3.12:** o `ricsdl` 3.1.3 fixa o `hiredis==2.0.0`, que não tem wheel para essa versão. Use `uv pip install --no-deps ricsdl==3.1.3` e `uv pip install redis==4.3.6`.

## 2. Pilha nativa: ns-3.48 + 5G-LENA v5.1

Usada pelos cenários nativos. Não tem E2. Precisa de `build-essential`, `cmake`, `ninja-build`, `libsqlite3-dev` e `libboost-dev`; `libeigen3-dev` habilita MIMO.

```bash
mkdir -p ~/ns3-oran-workspace && cd ~/ns3-oran-workspace
git clone --branch ns-3.48 --depth 1 https://gitlab.com/nsnam/ns-3-dev.git ns-3-oran
git clone --branch v5.1 --depth 1 https://gitlab.com/cttc-lena/nr.git ns-3-oran/contrib/nr
cd ns-3-oran
./ns3 configure -d optimized --disable-examples --disable-tests --disable-werror
./ns3 build -j3        # ~16 min (medido com 4,5 GB); mais processos podem estourar a memória
```

Commits usados: ns-3 `d2add90`, nr `cedcead`. Não use `scripts/setup_ns3.sh` (legado) para gerar evidência. O executor certificado copia os cenários para `scratch/`; à mão:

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

O executor nunca sobrescreve uma execução, recusa rodar com menos de 1 GB livre (`MIN_FREE_MB`) e passa a semente por `--seed` (`--RngRun` é anulado pelos cenários). Com `--no-build`, só roda se a fonte em `scratch/` for idêntica à do repositório.

No WSL a partir do Windows, use caminhos `/mnt/c/...`; no Git Bash, defina `MSYS_NO_PATHCONV=1`.

## 4. Experimentos de conflito

[`scripts/certification/run_conflict_experiment.py`](../scripts/certification/run_conflict_experiment.py) lê as propostas do catálogo ([`simulations/ns3/conflicts/catalog.json`](../simulations/ns3/conflicts/catalog.json)), aplica o baseline, gera o cronograma de ações e chama o executor:

```bash
python scripts/certification/run_conflict_experiment.py --scenario S1 --baseline B3 --seed 1001
python scripts/certification/run_conflict_experiment.py --scenario S7 --baseline B0 --seed 1001 --dry-run   # só mostra o cronograma
```

A execução fica em `experiments/runs/nr_<S>_<B>_seed<N>/`, com `raw/action_schedule.csv` e `raw/decision_log.json` cobertos pelos hashes.

## 5. Campanhas

[`scripts/certification/run_conflict_campaign.py`](../scripts/certification/run_conflict_campaign.py) roda cenários × baselines × sementes:

```bash
python scripts/certification/run_conflict_campaign.py --seeds 1001-1005 --jobs 2
python scripts/certification/run_conflict_campaign.py --scenarios S1 S7 --baselines B0 B3 --seeds 1001 --jobs 1
python scripts/certification/run_conflict_campaign.py --seeds 1001-1005 --jobs 2 --retry-failed
```

- **Retomável:** execuções com `hashes.sha256` são puladas e as interrompidas são refeitas. Com `--retry-failed`, as que falharam vão para `experiments/runs_failed/<run_id>__<UTC>` e são refeitas.
- `--jobs 2` é o máximo recomendado com 4,5 GB. A campanha para com menos de 1 GB de disco livre e, ao final, roda a análise e o certificador.
- **Tempo medido:** as 160 execuções (S0–S7 × B0–B3 × 5 sementes) levam cerca de 4 horas.

### 5.1 Direto no terminal WSL/Ubuntu

O Ubuntu 24.04 não traz `python3-venv`. Sem `sudo`, crie o venv sem pip e instale com o pip do sistema (uma vez):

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

Os cronogramas gerados no Ubuntu são idênticos aos do Windows (verificado em 2026-11-08). As mensagens de porta 8080/8081 em uso no B3 não afetam a decisão.

## 6. Análise e certificação

```bash
python scripts/certification/analyze_conflict_runs.py      # reports/conflicts/conflict_analysis_<UTC>.{md,json}
python scripts/certification/certify_chain.py              # reports/certification/certificate_<UTC>.{md,json}
python scripts/certification/certify_chain.py --run nr_S1_B3_seed1001
python scripts/certification/generate_campaign_report.py   # reports/conflicts/relatorio_campanha_<UTC>.md
```

O certificador avalia cada execução contra [`provenance_policy.yaml`](../reproducibility/provenance_policy.yaml) e [`versions.lock`](../reproducibility/versions.lock) e emite os vereditos G0–G6 ([07](07_certificacao_e_achados.md)). A análise e o relatório usam só execuções elegíveis.

Evidências não guardam caminhos locais: a raiz do clone sai como `<repo>` e o HOME como `~`.

```bash
python scripts/certification/redact_local_paths.py --check    # código 1 se algum arquivo versionado tiver caminho local
python scripts/certification/redact_local_paths.py --apply    # redige, recalcula hashes.sha256 e propaga os sha256; log em reports/redaction/
```

Validadores mais antigos, complementares: `scripts/validate_provenance.py`, `scripts/verify_provenance_and_integrity.py`, `scripts/validate_experiment_tree.py --check-gate1`, `scripts/check_no_synthetic_results.py`.

## 7. Bancada E2 real: Near-RT RIC, NORI e xApp

### 7.0 Sequência de implantação (manual e automatizada)

A cadeia E2 só sobe se os componentes subirem e reiniciarem na ordem certa (achado 75, [01 §B.6.4](01_componentes_e_fluxos.md)).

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

**Regras de reinício** (valem também depois de reiniciar o WSL):

- **RtMgr:** reinicie em seguida o E2Term e as xApps. Senão, o E2 Setup falha com "E2TAddress doesn't exist" no log do RtMgr.
- **E2Term:** espere a próxima tabela do RtMgr antes de rodar o NORI. Senão, o E2 Setup é descartado com `RMR_ERR_NOENDPT` (tipo 12001).
- **xApp escalada para zero:** confira se ela saiu do AppMgr. Registrada sem pod, atrasa cada distribuição de rotas em cerca de 12 s.

```bash
bash scripts/deploy_ric.sh                         # passos 2 a 6, na ordem de COMPONENTS (RtMgr antes do E2Term)
bash scripts/bancada_ordem.sh reparar             # recria o E2Term se o RtMgr reiniciou depois dele (escala 0 e 1; achado 85)
bash scripts/deploy_kpm_probe.sh ...               # passo 8 (e os charts das demais xApps)
helm upgrade --install nori-ns3 deploy/helm/nori-ns3 -n ricsim   # passo 9 (só na primeira vez ou ao mudar patches)
bash scripts/bancada_ordem.sh verificar            # confere os passos 1 a 9 antes de rodar
```

- `verificar` só lê e termina com código 0 quando os nove passos estão em ordem. `reparar` reinicia, na ordem, só o que estiver fora dela. `recriar` refaz RtMgr, E2Term e xApps, nessa sequência.
- **Rota enviada não é rota aceita:** o passo 3c confere a tabela que o E2Term gravou (`router.txt.stash`). Se ela faltar, o `reparar` recria o E2Term e, se não bastar, também o RtMgr (achado 105).
- O [`run_nori_scenario.sh`](../scripts/run_nori_scenario.sh) chama o `verificar` e para com código 5 se a bancada estiver fora de ordem (`SKIP_ORDER_CHECK=1` pula).
- **Tudo de uma vez:** [`implantar_servidor.sh`](../scripts/implantar_servidor.sh) ([Parte A](#parte-a--implantação-da-bancada-completa-em-servidor)).
- **Projeto completo no laço de governança, com RAN simulada ou real:** [§7.7](#77-projeto-completo-no-laço-de-governança-rdl-n1--rdl-n2-rapps-ro-e-go).
- **Laço completo com o NORI v3.00, no k3s ou no Kubernetes:** [§C.9.4](#c94-laço-completo-com-o-nori-v300-ordem-de-subida-no-k3s-e-no-kubernetes).
- **Comando, espera e erros de cada item:** [§C.9](#c9-ordem-de-subida-comando-espera-e-erros-por-item).
- **Subir e conferir cada componente à mão:** [Parte D](#parte-d--ordem-de-subida-da-bancada-componente-por-componente).

### 7.1 Cluster: k3s nativo ou Kubernetes (kubeadm)

As duas modalidades ficam instaladas lado a lado, uma ativa por vez (`scripts/cluster_mode.sh {k3s|k8s|status}`); a k8s está na [Parte C](#parte-c--bancada-em-k3s-ou-em-kubernetes-kubeadm-duas-modalidades-de-cluster). O k3s v1.26.5 roda como serviço systemd (requer `systemd=true` em `/etc/wsl.conf`):

```bash
sudo bash scripts/install_k3s_service.sh
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
kubectl get nodes
```

**Mantenha uma sessão do Ubuntu aberta enquanto o cluster estiver em uso.** Sem sessão, o WSL encerra a distribuição, mesmo com serviços systemd ativos:

```bash
wsl -d Ubuntu -- sleep infinity      # no PowerShell; feche para liberar o WSL
```

Clusters k3d e o Rancher (Docker) disputam a memória com o RIC e o NORI; pare-os antes.

### 7.2 Near-RT RIC O-RAN SC Release J

[`deploy_ric.sh`](../scripts/deploy_ric.sh) implanta, sem sudo, DBaaS, AppMgr, RtMgr, E2Mgr, E2Term, SubMgr e A1 Mediator a partir do `ric-dep`. O padrão é o Release J (commit `505e5ef`, receita [`recipe_ric_j_release_e2.yaml`](../deploy/ric/recipe_ric_j_release_e2.yaml)); com `RIC_RELEASE=i`, o Release I (commit `0a6f18e`, [`recipe_ric_i_release_e2.yaml`](../deploy/ric/recipe_ric_i_release_e2.yaml)). Versões no [01 §B.2](01_componentes_e_fluxos.md).

```bash
bash deploy/ric/rtmgr-rdl/build_rtmgr_rdl.sh tudo   # uma vez: RtMgr 0.9.6 com o patch das rotas de ACK
bash scripts/deploy_ric.sh                    # implanta ou atualiza (Release J)
RIC_RELEASE=i bash scripts/deploy_ric.sh      # Release I
RTMGR_PATCHED=0 bash scripts/deploy_ric.sh    # RtMgr com o binário da imagem oficial
RIC_DBAAS_STORAGECLASS=<classe> bash scripts/deploy_ric.sh   # DBaaS persistente numa StorageClass escolhida
RIC_DBAAS_PERSIST=0 bash scripts/deploy_ric.sh                # DBaaS sem disco (chart oficial)
bash scripts/deploy_ric.sh --status           # pods, serviços e releases
```

- **DBaaS persistente** (padrão desde 2026-12-03; achado 85, gate GA1): PVC em `/data` (`RIC_DBAAS_PERSIST_SIZE`, padrão `1Gi`) e AOF do Redis. Tipos e políticas A1, RNIB, subscrições e estado da RDL sobrevivem ao reinício do pod. Ao mudar a persistência, rode depois `bash scripts/bancada_ordem.sh reparar`. No testbed, use uma StorageClass com `reclaimPolicy: Retain` (docs/09 §A.6.6).
- **RtMgr com patch** ([01 §B.6.2](01_componentes_e_fluxos.md)): sem o binário compilado, o `deploy_ric.sh` para com erro, a menos que se use `RTMGR_PATCHED=0`.
- **Kubernetes ≥ 1.22:** o pós-renderizador do Helm 4 ([`deploy/ric/helm-postrenderer`](../deploy/ric/helm-postrenderer/plugin.yaml)) troca o RBAC para `v1` e remove os Ingress. Os charts oficiais não são alterados.
- **A1 Mediator:** não participa da cadeia E2, mas sem ele a subscrição volta com `ErrorSource: RTMGR`, "context deadline exceeded".
- **Endereços:** E2Term SCTP em `service-ricplt-e2term-sctp-alpha.ricplt:36422` (NodePort 32222). SubMgr REST na porta **8088**; a 8080 só responde ao *health check*.

### 7.3 Bancada NORI

> A bancada nova usa o NORI v3.00. Instalação pelo Helm, pelo Kubernetes sem Helm ou toda à mão: [09 — Como instalar a bancada](09_bancada_nori.md#como-instalar-a-bancada). O texto abaixo é da bancada anterior (ns-3.42).

O NORI oficial exige ns-3.42, 5G-LENA `78b7179`, e2sim `da6f82f` e E2AP/E2SM v3.01. O chart [`deploy/helm/nori-ns3`](../deploy/helm/nori-ns3/README.md) compila tudo dentro de um pod, sem Docker, reproduzindo o Dockerfile oficial do NORI com versões fixadas:

```bash
helm upgrade --install nori-ns3 deploy/helm/nori-ns3 -n ricsim --create-namespace
kubectl -n ricsim logs -f deploy/nori-ns3                               # preparo e compilação (horas na 1ª vez)
```

O chart aplica os patches do `versions.lock`, na ordem do nome, e recompila incrementalmente. O `BUILD_INFO.json` e cada manifesto registram `nori_patches`. Patch no NORI só entra pelo chart, nunca à mão no pod (achado 74).

| Patch | O que faz |
| :-- | :-- |
| [`0001-rc-control-ack`](../deploy/helm/nori-ns3/files/patches/0001-rc-control-ack.patch) | a função E2SM-RC responde ao RIC Control com ACK (06 §5.3, fora do repositório) |
| [`0002-rdl-controles-e2`](../deploy/helm/nori-ns3/files/patches/0002-rdl-controles-e2.patch) | controles da RDL em várias células: handover, offset A3 e peso do escalonador (E2SM-RC); estado e potência da célula (E2SM-CCC), com ACK ou Failure ([01 §B.4](01_componentes_e_fluxos.md)) |
| [`0003-rdl-cenarios-multicelula`](../deploy/helm/nori-ns3/files/patches/0003-rdl-cenarios-multicelula.patch) | exemplo `nori-rdl-multicell`, com um nó E2 por gNB ([01 §B.4](01_componentes_e_fluxos.md)) |
| [`0004-rdl-control-no-tempo-simulado`](../deploy/helm/nori-ns3/files/patches/0004-rdl-control-no-tempo-simulado.patch) | o RIC Control e o primeiro relatório de cada subscrição rodam no tempo simulado corrente, e não no de parede ([01 §B.6.2](01_componentes_e_fluxos.md), achado 73) |
| [`0005-rdl-medidas-kpm`](../deploy/helm/nori-ns3/files/patches/0005-rdl-medidas-kpm.patch) | medidas do KPM para as xApps em malha fechada: RSRP por célula e RSRQ pelo modelo de propagação, fila e descarte do RLC, atraso do SDU com a espera na fila, PRBs reais da BWP, `PEE.AvgPower` e vazão por UE pela janela real ([09 §A.5](09_bancada_nori.md)) |

Os patches se sobrepõem, e o entrypoint aplica só os que faltam, na ordem (achado 86). Para conferir que a árvore compilada é o NORI fixado mais os patches do lock:

```bash
bash scripts/conferir_patches_nori.sh   # no host do cluster; saída 0 = idêntica e no lock
```

A variante `nori-rc-slicing-flowmon`, gerada em `scratch/`, é o exemplo `nori-rc-slicing-demo` que também grava `flowmonitor.xml`. O NORI ignora o *Event Trigger* da subscrição e reporta a cada `E2Interface::E2Periodicity` (padrão de 0,01 s simulado, ~12 mil Indications em 60 s); use 1 s:

```bash
kubectl -n ricsim exec -it deploy/nori-ns3 -- bash /scripts/run.sh nori-rc-slicing-flowmon nori_kpm_flowmon_seed1_p1s \
  --seed 1 -- --simTime=40 --ns3::E2Interface::E2Periodicity=1
```

Trazer a evidência para o repositório, recortar os eventos da xApp e dissecar o E2:

```bash
bash scripts/collect_nori_run.sh nori_kpm_flowmon_seed1_p1s
python scripts/certification/certify_chain.py
```

### 7.4 xApp `kpm-probe` (assinatura E2SM-KPM)

O chart [`deploy/helm/xapp-kpm-probe`](../deploy/helm/xapp-kpm-probe/README.md) implanta, sem Docker, a xApp da cadeia E2: registra-se no AppMgr, assina E2SM-KPM v3.00 pelo SubMgr, registra cada Indication (tipo, subscription id, tamanho e sha256) e envia o RIC Control E2SM-RC v3.01 depois da N-ésima Indication (`rc.afterIndications`). Os modos de decisão (`rc.decision`) estão no [01 §6.2](01_componentes_e_fluxos.md#62-modos-de-decisão-da-xapp-kpm-probe).

```bash
bash scripts/deploy_kpm_probe.sh            # pacote do src/ do commit atual (recusa src/ não commitado)
kubectl -n ricxapp logs -f deploy/kpm-probe | grep --line-buffered -v "RMR \[INFO\] sends"
```

O pacote do `src/` sai do `git archive` do commit atual, e a xApp registra o commit no evento `start` e em cada decisão.

**Pacotes fora da release do Helm:** o segredo de uma release tem limite de 1 MiB. Os pacotes vão em ConfigMaps próprios (`kpm-probe-bundle-src`, `kpm-probe-bundle-f2`, `xapps-proponentes-bundle-src`, `xapp-ts-adqp-bundle-src`), com o commit e o sha256 em anotações. O pod confere o sha256 ao subir e reinicia quando ele muda. O manifesto da `kpm-probe` caiu de 397 KB para 88 KB. Função comum em [`lib_pacote.sh`](../scripts/lib_pacote.sh).

### 7.5 Dissecação E2 do PCAP

[`e2_pcap_dissect.py`](../scripts/certification/e2_pcap_dissect.py) separa o SCTP em mensagens E2AP, classifica cada uma e identifica a cadeia KPM_t0 → Control → ACK → KPM_t1. Compara dois decodificadores independentes, o próprio e o `tshark` ([01 §7](01_componentes_e_fluxos.md#7-pcap-ou-tshark)). O R14 só fica `PASS` quando os dois concordam e o hash do PCAP confere; sem tshark, fica `WARN` e os gates E2 não são certificados.

A saída vai para `experiments/e2_dissection/<run_id>/`: `e2_messages.json`, `messages.tsv`, `messages/*.aper`, `tshark_fields.tsv` e `hashes.sha256`.

O tshark vem de `sudo apt-get install -y tshark` ou, sem sudo, do pacote extraído (caminho padrão de `collect_nori_run.sh`):

```bash
mkdir -p ~/.local/tshark-4.2.2 && cd ~/.local/tshark-4.2.2
apt-get download tshark=4.2.2-1.1build3
dpkg-deb -x tshark_4.2.2-1.1build3_amd64.deb root
root/usr/bin/tshark --version | head -1
```

### 7.6 Cenários de conflito S0–S8 na bancada NORI e observabilidade ao vivo

Um cenário: `bash scripts/run_nori_scenario.sh S1 1001`. A campanha S0–S8 × 5 sementes: `bash scripts/run_nori_campaign.sh`. Só a cota de PRB no gNB 0 é atuável. Comandos de cada aba ao vivo e painel tmux no [05](05_observabilidade_e_campanhas.md).

### 7.7 Projeto completo no laço de governança (RDL-N1 + RDL-N2, rApps RO e GO)

Esta opção roda a Fase 1 e a Fase 2 juntas. As xApps do cenário propõem, a RDL decide e os rApps RO e GO ditam as regras pelo A1. A RAN pode ser simulada (NORI v3.00) ou real.

```mermaid
flowchart LR
  subgraph NRT["Non-RT RIC (nonrtric)"]
    RO["rApp RO<br/>metas e pesos"] --> PMS["A1-PMS"]
    GO["rApp GO (governança)<br/>regras para as xApps e a RDL-N2"] --> PMS
  end
  subgraph RT["Near-RT RIC (ricplt, ricxapp)"]
    A1["A1 Mediator"] --> RDL["RDL-N1 + RDL-N2<br/>(kpm-probe)"]
    X["xApps do cenário"] -->|"propostas, RMR 30000"| RDL
    RDL --> E2T["E2Term"]
  end
  PMS -->|"políticas A1"| A1
  RDL -->|"relatório /governance e /kpi"| NRT
  E2T <-->|"E2: KPM e RIC Control"| RAN["RAN: NORI v3.00 ou gNB real"]
```

**O que cada rApp manda:**

| rApp | Tipo A1 | Destino | Efeito |
| :-- | :-- | :-- | :-- |
| RO | 20001 | RDL | metas e pesos usados na decisão |
| RO | 21000 e 21001 | RANSlicer e EnergySaver, quando estão no cenário | metas de fatia e de energia dessas xApps |
| GO | 20000 | RDL | modo e teto de prioridade de cada xApp, a partir do relatório `GET /governance` |
| GO | 20002 | RDL | liga a RDL-N2 e fixa a confiança mínima para aceitar a decisão dela (0,5) |

**xApps por cenário.** Saem do próprio cenário; não é preciso escolhê-las à mão:

```bash
python scripts/closed_loop/valores_ric.py S5 xapps      # valores do chart xapps-proponentes: nome, papel e tipos A1
```

Exemplos: o S5 usa `ts-gr`, `load-balancer` e `mro`; o S8Dx04, `qslice`, `embb-throughput`, `isac-radar` e `ranslicer`.

#### 7.7.1 Opção automatizada, pelo Helm

[`subir_laco.sh`](../scripts/subir_laco.sh) instala os charts na ordem, espera cada um ficar pronto e termina com a conferência da bancada:

```bash
bash scripts/subir_laco.sh S5                                # RAN simulada, tudo do zero ou do ponto em que parou
bash scripts/subir_laco.sh S8Dx04 --fases rdl,xapps,ordem    # trocar de cenário com a plataforma já no ar
bash scripts/run_nori3.sh S5 N12 <semente> <prefixo>         # uma execução
```

O que já está no ar é pulado (`REFAZER=1` aplica de novo). O Helm sozinho não garante a ordem: ele instala uma release de cada vez, e depois de um reinício o kubelet sobe tudo junto. Quem confere e corrige a ordem é o `bancada_ordem.sh`, chamado na última fase.

#### 7.7.2 Opção manual

Rode na raiz do repositório, um passo de cada vez. Só passe ao seguinte quando o sinal de pronto aparecer. Antes, defina `export NORI=nori3`.

| Ordem | Componente | Comando | Pronto quando |
| --: | :-- | :-- | :-- |
| 1 | Near-RT RIC: DBaaS, AppMgr, RtMgr, E2Mgr, E2Term, SubMgr e A1 Mediator | `bash scripts/deploy_ric.sh` | 7 pods em 1/1 |
| 2 | Non-RT RIC: A1-PMS e tipos de política | `bash scripts/smo/deploy_a1pms.sh` | `ric1` em `AVAILABLE` |
| 3 | RAN simulada: NORI v3.00 (ns-3.48 e 5G-LENA v5.1) | `helm upgrade --install nori3 deploy/helm/nori-ns3 -n ricsim --create-namespace -f deploy/helm/nori-ns3/values-v3.yaml` | existe `/workspace/READY` no pod |
| 4 | Valores do cenário | `python scripts/closed_loop/valores_ric.py S5 sonda > sonda.yaml` e `python scripts/closed_loop/valores_ric.py S5 xapps > xapps.yaml` | dois arquivos |
| 5 | RDL-N1 e RDL-N2 | `RDL_LEVEL=N12 bash scripts/deploy_kpm_probe.sh -f deploy/helm/xapp-kpm-probe/values-rdl-pods.yaml -f deploy/helm/xapp-kpm-probe/values-window.yaml -f sonda.yaml` | pod `kpm-probe` em 1/1 |
| 6 | xApps do cenário | `bash scripts/deploy_xapps.sh -f xapps.yaml` | todos os pods em 1/1 |
| 7 | rApps RO e GO | `bash scripts/deploy_rapps.sh -f deploy/helm/rapps/values-window.yaml` | 2 pods em 1/1 |
| 8 | Grafo de conhecimento (Neo4j) | `helm upgrade --install kg-neo4j deploy/helm/kg-neo4j -n nonrtric --create-namespace` | pod em 1/1 |
| 9 | Ordem entre RtMgr, E2Term e xApps | `bash scripts/bancada_ordem.sh reparar` | `bancada em ordem` |

O NORI pode subir no passo 3 porque só conecta ao E2Term quando uma simulação começa. Nada roda antes do passo 9.

**Depois de reiniciar o WSL ou o cluster:** espere o NORI (passo 3) e repita só o passo 9. Se a ordem continuar errada, `bash scripts/bancada_ordem.sh recriar` refaz RtMgr, E2Term e xApps, nessa sequência.

#### 7.7.3 RAN real

> **Estado:** ainda não executado com rádio. Os perfis do srsRAN e do OAI têm 14 e 15 campos `A_CONFIRMAR` ([10 §5](10_testbed_greenran_energia_fatiamento.md#5-backends-do-testbed-srsran-gercom-e-oai-lacis)). Enquanto houver um deles, a RDL não envia controle.

Muda só a parte da RAN. O gNB é ligado **por último**, com a ordem já conferida:

```bash
bash scripts/subir_laco.sh S5 --ran externa --perfil SRSRAN_PROJECT     # ou OAI_FLEXRIC
```

| Passo do §7.7.2 | Com RAN real |
| :-- | :-- |
| 3 | não há NORI |
| 5 | sem `values-window.yaml` e sem `sonda.yaml`; use `--set rc.backendProfile=SRSRAN_PROJECT --set rc.enabled=false` |
| 6 | acrescente `--set windowMarks=false --set kpm.reportingPeriodMs=1000 --set kpm.granularityPeriodMs=1000` |
| 7 | sem `values-window.yaml` |
| 9 | rode `RAN=externa bash scripts/bancada_ordem.sh reparar`; em seguida ligue o agente E2 do gNB em `<IP do nó>:32222` (SCTP) e rode `RAN=externa bash scripts/bancada_ordem.sh verificar` |

- **Sem controle por padrão.** A RDL recebe o KPM e não decide nem envia RIC Control. Para decidir, use `--controlar` (ou `rc.enabled=true`), só depois de preencher o perfil e com o responsável pelo rádio de acordo.
- **Ritmo da decisão.** No NORI, a simulação para e espera a RDL a cada janela. O rádio não espera: a RDL decide quando as propostas chegam (`rc.decision: xapps`).
- **xApps.** Escolha um cenário cujas xApps controlem algo que o gNB aceite. O testbed informado em 2026-11-12 não tem fatiamento, o que exclui a cota de PRB por fatia.

#### 7.7.4 Conferir se a governança está valendo

```bash
export NORI=nori3
bash scripts/bancada_ordem.sh verificar
E2MGR="kubectl -n ricplt exec deploy/deployment-ricplt-e2mgr --"
$E2MGR curl -s http://a1pms.nonrtric:8081/a1-policy/v2/policy-instances                  # políticas do RO e do GO
$E2MGR curl -s http://service-ricxapp-kpm-probe-http.ricxapp:8080/governance             # o que a RDL recebeu e aplicou
kubectl -n nonrtric logs deploy/rapp-go --tail=5                                         # respostas do A1-PMS ao GO
```

O `run_nori3.sh` guarda as mesmas informações em cada execução (`ric/a1_politicas.json`, `ric/governance.json`, `ric/rapp-ro.log` e `ric/rapp-go.log`).

As NetworkPolicies, que impedem uma xApp de mandar controle direto ao E2Term, são outra camada: `bash scripts/implantar_servidor.sh governanca` ([§A.6.2](#a62-governança-na-bancada-de-pods)).

| Sintoma | Causa e correção |
| :-- | :-- |
| `E2 Setup não concluído em 180 s` no NORI e `RMR_ERR_NOENDPT` para o 12001 no E2Term | o E2Term não aceitou a tabela do RtMgr (passo 3c do `verificar`): `reparar`, que recria o RtMgr se preciso (achado 105) |
| `/v1/e2t/list` vazio no E2Mgr | em geral, consequência do anterior: sem rota de resposta, o E2Mgr dá o E2Term por morto em 6 min |
| tudo desliga pouco depois de um comando | nenhuma sessão do WSL aberta: deixe `wsl -d Ubuntu -- sleep infinity` num PowerShell |

## 8. Implantação da xApp no Kubernetes

| Chart | Conteúdo |
| :-- | :-- |
| `deploy/helm/iqos-xapp-rdl` | xApp RDL autônoma (portas 4560 RMR, 8080 HTTP, 8081 métricas) |
| `deploy/helm/xapp-qslice`, `xapp-energy-saving`, `xapp-traffic-steering` | xApps de referência |
| `deploy/helm/nori-ns3` | bancada NORI |
| `deploy/helm/xapp-kpm-probe` | xApp de assinatura E2SM-KPM (fase 2) |

```bash
helm upgrade --install rdl deploy/helm/iqos-xapp-rdl -n ricxapp --create-namespace
```

A imagem `iqos-xapp-rdl:1.1.0` precisa estar disponível para o cluster (`docker/Dockerfile`); construí-la sem Docker ainda não foi resolvido.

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

Leva a bancada inteira para uma estação Linux: Near-RT RIC J com o RtMgr corrigido, Non-RT RIC, RDL F1 e F2, xApps, TS original, rApps, observabilidade, grafo e NORI. Os comandos prontos para copiar estão na [Parte B](#parte-b--comandos-para-rodar-no-servidor).

### A.1 Por que mudar de estação

A estação de desenvolvimento, com 8 GB de RAM (5 GB para o WSL), parava de responder com todos os componentes no ar.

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
| Bancada NORI pronta | Ubuntu 22.04.5, g++ 11.4 da distribuição, os patches do lock aplicados e E2AP v3.01 | igual | sem acesso ao PPA do Launchpad, use `NORI_IMAGE=ubuntu:22.04 NORI_GCC11=distro` (achado 80). Conferir no `BUILD_INFO.json` do pod e com `bash scripts/conferir_patches_nori.sh` |

### A.3 Preparação (uma vez)

Comandos na [Parte B](#parte-b--comandos-para-rodar-no-servidor).

#### A.3.1 Pacotes do sistema e SCTP

§B.1. O `tshark` é usado pela dissecação E2; sem ele, o R14 fica em `WARN`.

#### A.3.2 k3s

§B.2. Num servidor, o instalador oficial já cria o serviço systemd. O [`install_k3s_service.sh`](../scripts/install_k3s_service.sh) é só para o WSL.

#### A.3.3 Helm 4

§B.3. O pós-renderizador dos charts do RIC é um plugin no formato do Helm 4.

#### A.3.4 Repositórios e venv

§B.4. Os dois repositórios ficam lado a lado: o script da RDL procura a Fase 2 em `../XApp-RDL-F2`, ou em `F2_REPO`. O venv roda só os scripts auxiliares (tipos A1, grafo, certificação).

#### A.3.5 Pacote do TS original

O TS original (`ric-app-ts` `beb44e0`) roda num pod com um pacote montado por `hostPath`. Há dois caminhos:

- **Copiar da estação atual** (§B.5). O pacote leva o próprio carregador e serve em qualquer Linux x86_64.
- **Compilar no servidor:**
  1. clonar em `~/xapps-originais` o `ric-app-ts` no commit `beb44e0` e as dependências listadas no [docs/08](08_malha_fechada.md) §4.3 (RMR, xapp-frame-cpp, rapidjson, gRPC/protobuf e curl);
  2. rodar `bash xapps-originais/ts/build.sh`;
  3. rodar `bash scripts/build_ts_pod_bundle.sh`.

#### A.3.6 RtMgr corrigido

A fase `rtmgr` compila o binário se ele não existir. Também pode ser copiado da estação atual (§B.5); o sha256 deve começar por `4e1527ff602f`.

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
| 8 | `rapps` | rApp RO e rApp GO (governança) | `scripts/deploy_rapps.sh` | `nonrtric` |
| 9 | `governanca` | NetworkPolicies do `ric-governance` para a bancada de pods e teste da conectividade permitida e bloqueada (§A.6.2) | `helm upgrade --install ric-governance` | `ricplt`, `ricxapp` |
| 10 | `observabilidade` | InfluxDB 2 e Grafana, com o dashboard das simulações | `scripts/observe/deploy_observability.sh` | `monitoring` |
| 11 | `grafo` | Neo4j e o exportador, que lê `GET /kg` da RDL na `kpm-probe` (§A.6.1) | `helm upgrade --install kg-neo4j` | `nonrtric` |
| 12 | `nori` | chart `nori-ns3`, com os patches 0001 a 0004 | `helm upgrade --install nori-ns3` | `ricsim` |
| 13 | `ordem` | repara e verifica a ordem de subida | `scripts/bancada_ordem.sh` | |

- Cada fase depende das anteriores: as xApps se registram no AppMgr e usam o venv do volume da `kpm-probe`, e o TS e os rApps publicam políticas pelo A1-PMS.
- A fase `nori` não espera a compilação, que leva horas na primeira vez. Depois dela, rode `bash scripts/implantar_servidor.sh ordem`.

#### A.4.2 Manual

Os mesmos scripts da coluna "Script chamado", um a um e na mesma ordem. Os charts com valores próprios:

```bash
RDL_LEVEL=N12 bash scripts/deploy_kpm_probe.sh -f deploy/helm/xapp-kpm-probe/values-rdl-pods.yaml
helm upgrade --install ric-governance deploy/helm/ric-governance -n ricplt -f deploy/helm/ric-governance/values-rdl-pods.yaml
helm upgrade --install kg-neo4j deploy/helm/kg-neo4j -n nonrtric --create-namespace
helm upgrade --install nori-ns3 deploy/helm/nori-ns3 -n ricsim --create-namespace --set build.jobs=8 --set resources.limits.memory=12Gi
```

### A.5 Ajustes para uma estação maior

| Variável ou valor | Padrão (estação de 8 GB) | Sugestão com 32 GB | Onde |
| :-- | :-- | :-- | :-- |
| `NORI_JOBS` (`build.jobs`) | 2 | 8 | fase `nori`; mais processos encurtam a compilação do 5G-LENA |
| `NORI_MEM` (`resources.limits.memory`) | 3584Mi | 12Gi | fase `nori`; o limite cresce com os processos (com 2 processos, 3,5 GiB) |
| `neo4j.heapMax` e `neo4j.pageCache` | 256m e 64m | 1g e 512m | `deploy/helm/kg-neo4j/values.yaml` |
| xApps proponentes | 10 ativas | 10 ativas | `deploy/helm/xapps-proponentes/values.yaml` (`enabled`) |
| `.wslconfig` | 5 GB | não se aplica | só no WSL |

As sugestões de 32 GB são pontos de partida, não medições; confira com `bash scripts/observe/pods_memory.sh`.

### A.6 Grafo, governança e versões

#### A.6.1 Grafo das execuções

A RDL da `kpm-probe` serve `GET /kg` na porta 8080: contagens por tipo de nó ou, com `full=true`, o grafo inteiro. O CronJob do `kg-neo4j` o grava no Neo4j a cada minuto.

Na decisão por janela, ela serve também `GET /state`, o grafo de estado da rede ([02 §4.5.1](02_modelo_de_decisao_h_rdl.md#451-grafo-de-estado-da-rede)). O mesmo CronJob leva ao Neo4j os estados das janelas com decisão. Para ver a rede como a RDL a via em cada decisão:

```cypher
MATCH (d:RdlNode {kind: 'decision'})-[:OBSERVED]->(s:RdlNode)-[:HAS_CELL]->(c:RdlNode)
RETURN s.run_id, s.t_ms, d.strategy, c.cell, c.load_pct, c.prb_quota ORDER BY s.run_id, s.t_ms
```

- `KG_FONTE=teste` grava o grafo do RDL-N1 decidindo o catálogo, sem ns-3. Não é evidência experimental.
- Com a xApp RDL autônoma, use `--set source.url=http://service-ricxapp-iqos-xapp-rdl-http.ricxapp:8080`.

#### A.6.2 Governança na bancada de pods

O chart `ric-governance` restringe quem manda RIC Control ao E2Term e quem fala com a RDL ([02, Parte B](02_modelo_de_decisao_h_rdl.md#parte-b--governança-hierárquica-das-xapps-sob-a-rdl)). Com [`values-rdl-pods.yaml`](../deploy/helm/ric-governance/values-rdl-pods.yaml), o único controlador do E2Term é a `kpm-probe`, e a tabela estática de rotas fica desligada.

A fase `governanca` aplica o chart e testa a conectividade. Termina com código 1 se alguma ligação não se comportar como esperado:

| Origem | Destino | Esperado |
| :-- | :-- | :-- |
| RDL (`kpm-probe`) | E2Term, RMR 38000 | permitida |
| xApp proponente | E2Term, RMR 38000 | bloqueada |
| xApp proponente | RDL, RMR 4560 | permitida |
| TS original | RDL, RMR 4560 | bloqueada |
| rApp (`nonrtric`) | RDL, HTTP 8080 | permitida |

As políticas foram aplicadas e testadas na bancada kubeadm em 2026-11-30 (§C.8).

#### A.6.3 Versões no `reproducibility/versions.lock`

- **`[infrastructure]`:** k3s `v1.26.5+k3s1` (Kubernetes v1.26.5) e Helm `v4`, os da bancada atual. A versão exata do Helm 4 não foi registrada; anote a do servidor (`helm version`). k3d e Rancher ficam marcados como da bancada anterior.
- **Certificador:** confere os commits, as versões do ns-3 e do 5G-LENA e os patches do NORI (R6), e o SO (R7). Num servidor com outro SO, as execuções nativas terão R7 em `WARN` até o perfil registrar o SO novo.

#### A.6.4 Outras limitações

- **`hostPath`:** o RtMgr corrigido e o pacote do TS precisam estar no nó onde os pods rodam.
- **Rancher:** não entra em `tudo`; [`deploy_rancher.sh`](../scripts/observe/deploy_rancher.sh) o instala com o cert-manager.

### A.7 Verificação depois de subir

§B.8 e §B.9. A semente 9401 é só um exemplo; as campanhas seguem os pré-registros em [`docs/preregistros`](preregistros).

### A.8 O que levar da estação atual

O código vem do GitHub, e os scripts empacotam só o que está commitado. Fora do git, opcionais: o pacote do TS e o binário do RtMgr (§B.5). A bancada nova não precisa das execuções de `experiments/` para subir.

---

## Parte B — Comandos para rodar no servidor

Sequência para copiar e colar, na ordem, numa estação Ubuntu 22.04 ou 24.04 (x86_64) com `sudo`.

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
git clone --branch main https://github.com/georgebarbosa3090/XApp-RDL-F1.git
git clone --branch main https://github.com/georgebarbosa3090/XApp-RDL-F2.git
python3 -m venv ~/.venvs/xapp-rdl
~/.venvs/xapp-rdl/bin/pip install "pydantic>=2.0.0" "structlog>=23.1.0" "prometheus-client>=0.19.0" "pycrate>=0.7.0" "requests>=2.31.0" "numpy>=1.24.0" "fastapi>=0.100.0" "uvicorn>=0.20.0" "PyYAML>=6.0.1"
```

### B.5 Pacote do TS original e binário do RtMgr

Os dois ficam fora do git e são copiados da estação de desenvolvimento. Com o binário no lugar, a fase `rtmgr` não compila.

#### B.5.1 Na estação de desenvolvimento (Ubuntu do WSL)

```bash
(cd ~/xapps-originais/ts-pod-bundle && sha256sum --quiet -c MANIFEST.sha256)
tar -C ~/xapps-originais -czf ~/ts-pod-bundle.tgz ts-pod-bundle
(cd ~ && sha256sum ts-pod-bundle.tgz > ts-pod-bundle.tgz.sha256)
(cd ~/oran/rtmgr-rdl && sha256sum rtmgr > rtmgr.sha256 && cat rtmgr.sha256)
```

O sha256 do RtMgr deve começar com `4e1527ff602f`. Envie os quatro arquivos (troque `<servidor>` pelo endereço SSH):

```bash
scp ~/ts-pod-bundle.tgz ~/ts-pod-bundle.tgz.sha256 ~/oran/rtmgr-rdl/rtmgr ~/oran/rtmgr-rdl/rtmgr.sha256 <servidor>:~/
```

#### B.5.2 No servidor

```bash
cd ~ && sha256sum -c ts-pod-bundle.tgz.sha256 && sha256sum -c rtmgr.sha256
mkdir -p ~/xapps-originais && tar -C ~/xapps-originais -xzf ~/ts-pod-bundle.tgz
(cd ~/xapps-originais/ts-pod-bundle && sha256sum --quiet -c MANIFEST.sha256)
mkdir -p ~/oran/rtmgr-rdl && mv ~/rtmgr ~/rtmgr.sha256 ~/oran/rtmgr-rdl/
chmod +x ~/oran/rtmgr-rdl/rtmgr
```

Para outro lugar, use `TS_BUNDLE_DIR` (pacote do TS) e `RTMGR_RDL_DIR` (diretório do RtMgr).

### B.6 Conferir a estação e implantar tudo

```bash
cd ~/rdl/XApp-RDL-F1
bash scripts/implantar_servidor.sh pre
NORI_JOBS=8 NORI_MEM=12Gi bash scripts/implantar_servidor.sh tudo
```

Com 16 GB de RAM, tire `NORI_JOBS=8 NORI_MEM=12Gi` (o padrão é 2 processos e 3,5 GiB).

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

`RC_MODE=xapps` é obrigatório nesta bancada; sem ele, o script para com código 3. Se a dissecação rodou sem o `tshark`, instale-o e refaça só a coleta: `bash scripts/collect_nori_run.sh <run_id>` (mova antes `experiments/e2_dissection/<run_id>`).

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

### B.10 Se algo falhar

- **Uma fase isolada:** repita só ela, por exemplo `bash scripts/implantar_servidor.sh governanca` ou `bash scripts/implantar_servidor.sh xapps ts`.
- **A governança falhou no teste de conectividade:** desfaça com `helm -n ricplt uninstall ric-governance` e guarde a saída da fase.
- **Depois de reiniciar o RtMgr ou o E2Term:** rode `bash scripts/bancada_ordem.sh reparar`.

---

## Parte C — Bancada em k3s ou em Kubernetes (kubeadm): duas modalidades de cluster

As duas modalidades ficam no mesmo WSL, uma ativa por vez (usam a porta 6443 e as mesmas interfaces do Flannel):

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

Alternar não apaga nada: cada cluster guarda as próprias cargas, e a bancada precisa ser implantada em cada um. Os scripts escolhem o `KUBECONFIG` pelo serviço ativo. Os charts não mudam.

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

### C.2 Pré-requisitos

| Item | Valor |
| :-- | :-- |
| WSL | Ubuntu 24.04 com `[boot] systemd=true` em `/etc/wsl.conf` |
| Memória do WSL | 10 GB (`%UserProfile%\.wslconfig`); RIC + A1-PMS + Neo4j + NORI cabem com folga. Com 5 GB, siga os limites de [04 §7](04_instalacao_e_operacao.md#7-bancada-e2-real-near-rt-ric-nori-e-xapp) |
| Disco | ≥ 40 GB livres no disco do Windows que guarda o VHD do WSL (NORI usa ~25 GB) |
| Ferramentas | `helm` 4.x (o pós-renderizador do RIC exige Helm 4), `git`, `curl`, Docker (só para construir a imagem da xApp RDL) |
| Root | os passos de instalação do cluster precisam de root: `sudo`, ou `wsl -d Ubuntu -u root` a partir do Windows |

### C.3 Instalar o cluster

```bash
cd ~/XApp-RDL-F1
sudo bash scripts/install_k8s_kubeadm.sh            # instala ou confere (idempotente)
sudo bash scripts/install_k8s_kubeadm.sh --status   # serviços, nós, pods do sistema, StorageClass
```

O script para o k3s sem desinstalá-lo, carrega os módulos de rede, cria a interface `k8s0`, instala os pacotes fixados, regenera `/etc/containerd/config.toml` (com backup), roda `kubeadm init` e aplica Flannel, kube-router, local-path-provisioner e metrics-server. Variáveis de versão e endereço no cabeçalho do script.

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

Parar o kubelet não para os contêineres do plano de controle; por isso o `cluster_mode.sh k3s` também para os pods do k8s pelo CRI.

### C.4 Implantar a bancada no cluster

A sequência é a mesma nas duas modalidades (§A.4.1 e §B.6). Antes, confirme o cluster ativo com `bash scripts/cluster_mode.sh status`. No k8s:

- **NORI sem acesso ao PPA do Launchpad:** `NORI_IMAGE=ubuntu:22.04 NORI_GCC11=distro APT_MIRROR=http://br.archive.ubuntu.com/ubuntu/ bash scripts/implantar_servidor.sh nori` (achado 80).
- **NetworkPolicy:** só tem efeito com o kube-router instalado (§C.1).

Fase 2 (RDL-N2, MAPPO), no repositório [`XApp-RDL-F2`](https://github.com/georgebarbosa3090/XApp-RDL-F2) clonado ao lado deste, com a Fase 1 em modo editável:

```bash
cd ~/XApp-RDL-F2
uv venv && source .venv/bin/activate
uv pip install -e ".[test]" --extra-index-url https://download.pytorch.org/whl/cpu --index-strategy unsafe-best-match
uv pip install --no-deps -e ../XApp-RDL-F1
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

Rode no Ubuntu do WSL com `export KUBECONFIG=$HOME/.kube/config`. Só os comandos próprios deste projeto ou fáceis de errar; os demais são os usuais do `kubectl` e do `helm`.

| Para | Comando |
| :-- | :-- |
| qual cluster está ativo | `bash scripts/cluster_mode.sh status` |
| eventos recentes (o primeiro lugar a olhar num erro) | `kubectl get events -A --sort-by=.lastTimestamp \| tail -30` |
| painel ao vivo da bancada | `bash scripts/observe/panel.sh` ([05](05_observabilidade_e_campanhas.md)) |
| reiniciar o RIC na ordem certa (E2 Setup sem resposta) | `kubectl -n ricplt rollout restart deploy/deployment-ricplt-rtmgr`, esperar pronto, depois `deployment-ricplt-e2mgr` e `deployment-ricplt-e2term-alpha` ([04 §9](04_instalacao_e_operacao.md#9-solução-de-problemas)) |
| remover o RIC inteiro (para trocar de release I ↔ J) | `helm -n ricplt list -q \| xargs -r -n1 helm -n ricplt uninstall` |
| contêineres e pods direto no runtime (quando o API server não responde) | `sudo crictl ps -a` e `sudo crictl pods` |
| importar imagem construída no Docker | `docker save <img:tag> \| sudo ctr -n k8s.io images import -` |
| liberar espaço de imagens sem uso | `sudo crictl rmi --prune` |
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
| E2 Setup do NORI sem resposta | RIC subiu fora de ordem ou SCTP indisponível | `lsmod \| grep sctp`; reinício ordenado do RIC (§C.6); logs `kubectl -n ricplt logs deploy/deployment-ricplt-e2term-alpha` |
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

Windows 11 + WSL2 Ubuntu 24.04 (kernel 6.18, 10 GB e 4 CPUs no WSL), modalidade **k8s** ativa, implantada pelo `implantar_servidor.sh`. O k3s v1.36.4 continua instalado e desabilitado.

- Kubernetes v1.36.7, RIC Release J com 7/7 pods prontos, A1-PMS 2.8.1, rApps, RDL-N1 + RDL-N2 e 11 xApps proponentes, TS original e grafo prontos.
- **RtMgr:** sha256 `4e1527ff602f…`, idêntico ao da estação anterior (build reprodutível).
- **Governança:** RDL → E2Term permitida; proponente → E2Term **bloqueada**; proponente → RDL e rApp → RDL permitidas.
- **NORI:** compilação inicial em 35 min (`build.jobs: 2`).
- **Testes naquela data:** Fase 1 com 604 passando e 4 pulados; Fase 2 com 55 passando.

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

A causa do `INCONSISTENT` não foi investigada.

### C.9 Ordem de subida: comando, espera e erros por item

Tempos medidos nesta estação em 2026-12-01, depois de um `wsl --shutdown`. Desde 2026-12-03 o DBaaS é persistente (§7.2): a perda dos tipos A1 descrita nos itens 4, 7, 10 e 14 só ocorre com `RIC_DBAAS_PERSIST=0`.

#### C.9.1 Itens na ordem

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
| 15 | rApps RO e GO (governança) | `bash scripts/deploy_rapps.sh`; reinício: `kubectl -n nonrtric rollout restart deploy/rapp-go deploy/rapp-ro` | cerca de 20 s depois de o A1-PMS ver o `ric1` | pods 1/1; log com `A1-PMS ...: HTTP 200` | **`CrashLoopBackOff` com `HTTP 423 ... Near-RT RIC: is not operational, id: ric1, state: UNAVAILABLE`** → itens 10 e 14, depois `rollout restart`. Sem o restart, o backoff pode levar até 5 min para tentar de novo. |
| 16 | Neo4j e exportação do grafo (CronJob a cada minuto) | `bash scripts/implantar_servidor.sh grafo` | Neo4j 31 s | job `kg-neo4j-export-*` em `Completed`, com `"status": "OK"` no log | **`URLError: <urlopen error timed out>`** → a kpm-probe ainda não está pronta; passa sozinho no minuto seguinte. |
| 17 | NORI (ns-3 + 5G-LENA + NORI) | primeira vez: `bash scripts/implantar_servidor.sh nori`; depois sobe sozinho | **a cada reinício do pod**, refaz `apt-get update` e `apt-get install`, porque o sistema de arquivos do contêiner não persiste. As compilações são puladas pelos *stamps* no volume. Em 2026-12-01, o `apt-get update` levou 20 min 15 s (49,8 MB a 41 kB/s, pelo espelho `br.archive.ubuntu.com`), e o `apt-get install` veio depois. Com o cache do apt no volume (PR #9, `/workspace/apt-cache`), só o primeiro início baixa tudo. | `kubectl -n ricsim exec deploy/nori-ns3 -- test -f /workspace/READY && echo pronto` | **Log parado em `Get:` por muitos minutos** → rede lenta até o espelho; ver §C.5 (espelho e tempo limite do apt). **Parado em `add-apt-repository`** → PPA inacessível; use `NORI_IMAGE=ubuntu:22.04 NORI_GCC11=distro` (§C.7). |
| 18 | Verificação final | `bash scripts/bancada_ordem.sh verificar` | 5 s | código 0 | **Código 1** → o próprio script diz qual passo falhou; `reparar` corrige o RIC e as xApps. O `run_nori_scenario.sh` para com código 5 se a bancada estiver fora de ordem. |

#### C.9.2 Depois de reiniciar o WSL

O kubelet sobe tudo de uma vez, sem ordem. Para voltar a uma bancada pronta:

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

4. Confira os tipos A1 (com o DBaaS persistente, eles sobrevivem). Se faltarem, recrie-os e reinicie os rApps:

   ```bash
   export VENV=$HOME/XApp-RDL-F1/.venv
   A1_IP=$(kubectl -n ricplt get svc service-ricplt-a1mediator-http -o jsonpath='{.spec.clusterIP}')
   $VENV/bin/python scripts/a1/register_policy_types.py --a1-url http://$A1_IP:10000
   kubectl -n ricxapp rollout restart deploy/xapp-ts-adqp
   kubectl -n ricxapp rollout status deploy/xapp-ts-adqp --timeout=600s
   kubectl -n nonrtric rollout restart deploy/rapp-go deploy/rapp-ro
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

Sem o NORI, os passos 2 a 4 somam cerca de 7 min.

#### C.9.3 Folga para mais xApps

Com a bancada completa e o NORI sem simulação (2026-12-01):

| Recurso | Alocável | Pedido (*requests*) | Limite (*limits*) | Uso real |
| :-- | --: | --: | --: | --: |
| CPU | 4 | 2,865 (71 %) | 1 (25 %) | 0,46 (11 %) |
| Memória | 9,6 GiB | 3,8 GiB (39 %) | 9,2 GiB (95 %) | 2,9 GiB (29 %) |

O que limita é a CPU durante a simulação: com 4 CPUs, a `nori_S8_B3_seed9401` terminou 71 s atrás do tempo real. A soma dos limites de memória já chega a 95 % do nó; ao acrescentar xApps, acompanhe `kubectl top pods -A`.

#### C.9.4 Laço completo com o NORI v3.00: ordem de subida no k3s e no Kubernetes

Ordem usada em 2026-12-16 na estação local, nos dois clusters. É a da §C.9.1 com a decisão por janela (NORI v3.00, um nó E2 por gNB). Os dois clusters nunca ligam ao mesmo tempo (§C.3.1).

| Ordem | O que sobe | Comando | Pronto quando |
| --: | :-- | :-- | :-- |
| 1 | Sessão do Ubuntu aberta | PowerShell: `wsl -d Ubuntu -- sleep infinity` | `wsl -l -v` mostra `Running` |
| 2 | Cluster (um só) | PowerShell: `wsl -d Ubuntu -u root -- bash <repo>/scripts/cluster_mode.sh k3s` (ou `k8s`) | nó em `Ready` |
| 3 | Near-RT RIC: DBaaS, AppMgr, RtMgr, E2Mgr, E2Term, SubMgr e A1 Mediator | `bash scripts/deploy_ric.sh` | 7 pods em 1/1 |
| 4 | Non-RT RIC (A1-PMS) e tipos de política A1 | `bash scripts/smo/deploy_a1pms.sh` | `ric1` em `AVAILABLE` |
| 5 | NORI v3.00 (compila na primeira vez) | `helm -n ricsim upgrade --install nori3 deploy/helm/nori-ns3 -f deploy/helm/nori-ns3/values-v3.yaml` | `/workspace/READY` no pod |
| 6 | Valores do cenário | `python scripts/closed_loop/valores_ric.py S5 sonda > sonda.yaml` e `... S5 xapps > xapps.yaml` | dois arquivos |
| 7 | RDL-N1 + RDL-N2 (kpm-probe) | `RDL_LEVEL=N12 bash scripts/deploy_kpm_probe.sh -f deploy/helm/xapp-kpm-probe/values-rdl-pods.yaml -f deploy/helm/xapp-kpm-probe/values-window.yaml -f sonda.yaml` | pod em 1/1 |
| 8 | xApps do cenário | `bash scripts/deploy_xapps.sh -f xapps.yaml` | pods em 1/1 |
| 9 | rApps RO e GO | `bash scripts/deploy_rapps.sh -f deploy/helm/rapps/values-window.yaml` | pods em 1/1 |
| 10 | Conferência da ordem | `NORI=nori3 bash scripts/bancada_ordem.sh reparar` e depois `verificar` | código 0 |
| 11 | Uma execução | `bash scripts/run_nori3.sh S5 N12 <semente> <prefixo>` | `ric/conferencia.json` com `"valida": true` |

**Por que nesta ordem:**

- A RDL sobe antes das xApps: elas usam o ambiente Python que a kpm-probe cria no volume, na mesma versão (3.12 com a RDL-N2).
- As xApps mudam com o cenário. Ao trocar de cenário, repita os passos 6, 7, 8 e 10.
- No passo 3, num cluster novo, o RtMgr reinicia até o SubMgr existir. Como isso o deixa mais novo que o E2Term, o passo 10 é obrigatório.

**Erros vistos nesta subida:**

| Sintoma | Causa e correção |
| :-- | :-- |
| `kubectl` sem permissão em `/etc/rancher/k3s/k3s.yaml` | o arquivo é do root: copie para `~/.kube/k3s.yaml` (modo 600) e exporte `KUBECONFIG` |
| instalação do `r4-submgr` recusada no k3s | serviços de uma instalação antiga com o mesmo nome: guarde o YAML deles e apague-os |
| xApp parada em `aguardando o venv da kpm-probe` | a imagem dela tinha outra versão do Python; o `deploy_xapps.sh` agora usa a imagem da kpm-probe implantada |
| `certificate signed by unknown authority` | `KUBECONFIG` do outro cluster: k3s em `~/.kube/k3s.yaml`, Kubernetes em `~/.kube/config` |
| `malloc(): invalid size` e queda da simulação na primeira janela | o `e2sim` reserva 8.192 bytes para a Indication e corta o envio em 10.000; o KPM de 20 UEs passa dos dois. O chart `nori-ns3` corrige os dois limites ao compilar. **Regra:** nenhuma simulação com E2 roda sem essa correção; o `bancada_ordem.sh verificar` confere e o `run_nori3.sh` para se ela faltar |
| `sem fim de decisão em 30 s` e, no E2Term, `Error 1 Decoding (unpack) E2AP PDU` seguido de `Error 2` | o E2Term do O-RAN SC lê no máximo 8.192 bytes por mensagem, e o KPM de 20 UEs tinha 17.180: virava três pedaços ilegíveis. O NORI (patch 0006) manda o relatório por UE em mensagens de até 6 UEs, cerca de 5 kB. **Regra:** a RDL e as xApps só decidem com todos os UEs que a célula declara (`RRC.ConnMean`); se faltar um, a janela não fecha e a execução é inválida |
| com duas filas, `no decision end within 30 s` (antes de 2026-12-17, `sem fim de decisão em 30 s`) numa delas e o controle aparecendo no log do NORI da outra | o AppMgr do O-RAN SC tem o endereço `service-ricxapp-%s-rmr.ricxapp` fixo no binário: o RtMgr da fila 2 mandava as rotas dela para as xApps da fila 1. O RtMgr do projeto troca o namespace pela variável `XAPP_NS`, que o `fila_nori3.sh` põe na fila 2. **Regra:** antes de uma campanha, as duas filas rodam ao mesmo tempo um teste curto; execução com contaminação não entra nos resultados |
| simulação aborta com `unordered_map::at` segundos depois de um UE perder o enlace | a medida da fila do RLC (patch 0005) mantinha vivo o RLC do UE removido; corrigido no patch |
| `nori-nli` aborta no S2 com `free(): invalid pointer` | defeito do 5G-LENA v5.1: um UE refaz o acesso e o coletor de estatísticas apaga uma ligação já usada; o `NS_ASSERT` que protegia esse caso não existe no perfil otimizado. O `entrypoint.sh` corrige o trecho na montagem e registra `nr_stats_connector_corrigido` no `BUILD_INFO.json` |
| o KPM mostra vazão zero para um UE que recebe dados | outro defeito do mesmo coletor: depois de uma queda do enlace, ele não liga os contadores aos canais novos do UE (achado 122). A correção está no `entrypoint.sh`, marcada por `nr_stats_connector_religa_apos_queda`; ver [Correções no 5G-LENA](09_bancada_nori.md) |
| no S4, `[RDL-SYNC] t=...s: no decision end within 30 s` (antes de 2026-12-17, `sem fim de decisão em 30 s`), e o E2Term registra `Decoding (unpack) E2AP PDU` | uma célula envia ~150 KB de KPM por janela e enche a fila SCTP do E2Term (~106 KB); a mensagem chega cortada e ele para de ler. O patch 0007 faz o NORI esperar haver 60.000 bytes livres antes de cada envio; `bancada_ordem.sh` exige a correção e `conferir_nori3.py` invalida a execução com mensagem não lida |
| `[RDL-SYNC] t=0.2s: no decision end within 30 s` (antes de 2026-12-17, `sem fim de decisão em 30 s`), ou janela decidida sem o aviso de todas as xApps, e o E2Term registra `RMR_ERR_NOENDPT` para o KPM | a simulação começou antes de o RtMgr entregar ao E2Term as rotas das assinaturas. O patch 0008 espera 10 s antes de começar; o log do NORI mostra `[RDL-SYNC] rotas RMR: 10 s de espera cumpridos`. Se a linha faltar, recompile com o patch |
| com duas filas, RtMgr ou AppMgr reinicia com `too many open files` | o Linux permite 128 instâncias de inotify por usuário, pouco para dois RICs no mesmo nó. O `install_k8s_kubeadm.sh` passa a fixar `fs.inotify.max_user_instances = 1024`; em instalação já feita, aplique com `sudo sysctl` |
| `nori-nli` aborta no S2 e no S3 com `type must be string, but is null` | erro do leitor de cenários (patch 0003), corrigido; recompile o `nori-nli` |

**xApp que assina o KPM mas não avisa o fim da janela** (TS original e AD/QP): não pode propor durante a campanha, porque a RDL decidiria sem esperar por ela.

## Parte D — Ordem de subida da bancada, componente por componente

Este guia faz à mão o que o [`bancada_ordem.sh`](../scripts/bancada_ordem.sh) faz sozinho: para tudo, sobe cada componente na ordem e confere cada um antes do seguinte.

- **Quando usar:** depois de reiniciar o WSL ou o cluster, quando o `reparar` não resolve, ou para achar em qual componente está o defeito.
- **O que ele supõe:** tudo já foi instalado. Para instalar pela primeira vez, siga o [§7.7.2](#772-opção-manual).
- **Regra única:** só passe ao próximo componente quando o sinal de pronto aparecer.
- **Não use com uma simulação rodando.** Parar qualquer um destes componentes invalida a execução.

```mermaid
flowchart LR
  D["1. DBaaS"] --> A["2. AppMgr"] --> R["3. RtMgr"] --> S["4. SubMgr"] --> M["5. A1 Mediator"] --> E["6. E2Mgr"] --> T["7. E2Term"] --> K["8. kpm-probe (RDL)"] --> X["9. xApps, uma por vez"] --> N["10. A1-PMS e rApps"] --> NO["11. NORI"] --> V["12. Conferência"]
```

### Por que a ordem importa

| Regra | O que acontece se for quebrada |
| :-- | :-- |
| DBaaS antes de todos | os componentes sobem sem o estado do RIC (nós E2, assinaturas e tipos A1) |
| RtMgr antes do E2Term | o RtMgr não conhece o E2Term, e o NORI recebe `E2 Setup Failure` |
| E2Mgr antes do E2Term | o E2Term fica preso à ligação antiga, e o E2 Setup não chega ao E2Mgr ([achado 99](07_certificacao_e_achados.md)) |
| RtMgr antes da RDL e das xApps | elas ficam sem a tabela de rotas |
| xApps **uma por vez** | quando muitas se registram juntas, o RtMgr pode perder as confirmações de rota e não se recupera sozinho (achado 109) |
| No AppMgr, só xApps com pod | o RtMgr espera cerca de 12 s por xApp ausente a cada envio de rotas |
| NORI por último | sem a rota do E2 Setup, o E2Term descarta o pedido (`RMR_ERR_NOENDPT`) |

Descrição: as dependências entre os componentes e o defeito que cada uma evita.

### Preparação

Rode no Ubuntu, na raiz do repositório, e use o **mesmo terminal** até o fim, porque os passos usam estas variáveis e funções:

```bash
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml     # no Kubernetes (kubeadm): $HOME/.kube/config
export NORI=nori3                               # nori-ns3 para a bancada anterior
export VENV=$HOME/.venvs/xapp-rdl               # o ambiente Python do projeto nesta máquina

sobe()  { kubectl -n "$1" scale "deploy/$2" --replicas=1 && kubectl -n "$1" rollout status "deploy/$2" --timeout=300s; }
para()  { kubectl -n "$1" scale "deploy/$2" --replicas=0; }
e2mgr() { kubectl -n ricplt exec deploy/deployment-ricplt-e2mgr -- curl -s "$@"; }   # curl de dentro do cluster
rotas() { kubectl -n ricplt logs deploy/deployment-ricplt-rtmgr --since="${1:-150s}" | grep 'Routes to Endpoint'; }
```

No WSL, deixe também uma janela do PowerShell aberta com `wsl -d Ubuntu -- sleep infinity`. Sem nenhuma sessão, o WSL desliga em poucos minutos e leva o cluster junto.

### D.0. Parar tudo

**Confirme que nada está simulando.** O comando não deve imprimir nenhuma linha:

```bash
kubectl -n ricsim exec deploy/$NORI -- ps -eo stat=,args= | grep -E 'nori-rc|nori-rdl|nori-nli|ns3 run' | grep -v '^Z' | grep -v grep
```

**Anote as xApps que estão no ar**, para subir as mesmas depois:

```bash
XAPPS=$(kubectl -n ricxapp get deploy --no-headers | awk '$2 !~ /^0/ && $1 != "kpm-probe" {print $1}'); echo "$XAPPS"
```

**Pare quem usa RMR**, das xApps para dentro. O DBaaS e o AppMgr continuam no ar:

```bash
for x in $XAPPS kpm-probe; do para ricxapp $x; done
for c in e2term-alpha submgr e2mgr a1mediator rtmgr; do para ricplt deployment-ricplt-$c; done
```

**Espere os pods sumirem.** Um pod antigo ainda vivo pode derrubar o novo com `Too many open files`:

```bash
kubectl -n ricplt get pods      # devem restar só o dbaas-server e o appmgr
kubectl -n ricxapp get pods     # nenhuma das xApps anotadas, nem a kpm-probe
```

### D.1. DBaaS

Guarda o estado do RIC. Não o reinicie se ele já estiver pronto.

```bash
kubectl -n ricplt rollout status statefulset/statefulset-ricplt-dbaas-server --timeout=300s
kubectl -n ricplt exec statefulset-ricplt-dbaas-server-0 -- redis-cli ping
```

**Pronto quando:** responde `PONG`.

### D.2. AppMgr

Registra as xApps. Não o reinicie se ele já estiver pronto.

```bash
kubectl -n ricplt rollout status deploy/deployment-ricplt-appmgr --timeout=300s
```

**Pronto quando:** `successfully rolled out`.

### D.3. RtMgr

Distribui a tabela de rotas a todos os outros. Por isso vem primeiro.

```bash
sobe ricplt deployment-ricplt-rtmgr
```

**Pronto quando:** o pod está em 1/1. Um reinício logo no começo é normal: o RtMgr desiste se o E2Mgr demora a responder e sobe de novo.

### D.4. SubMgr

Cuida das assinaturas de KPM.

```bash
sobe ricplt deployment-ricplt-submgr
```

**Pronto quando:** `successfully rolled out`.

### D.5. A1 Mediator

Recebe as políticas do Non-RT RIC.

```bash
sobe ricplt deployment-ricplt-a1mediator
```

**Pronto quando:** `successfully rolled out`. Os tipos de política são conferidos no passo 10.

### D.6. E2Mgr

Aceita ou recusa os nós E2.

```bash
sobe ricplt deployment-ricplt-e2mgr
e2mgr -o /dev/null -w '%{http_code}\n' http://localhost:3800/v1/health
```

**Pronto quando:** responde `200`.

### D.7. E2Term

É a porta de entrada do NORI. É o mais lento: pode levar de 3 a 5 min até aceitar a tabela.

```bash
sobe ricplt deployment-ricplt-e2term-alpha
```

**Pronto quando** as três conferências passam:

```bash
# a) o E2Mgr o conhece: a lista não pode vir vazia ([])
e2mgr http://localhost:3800/v1/e2t/list; echo

# b) ele aceitou a tabela do RtMgr: devem aparecer duas linhas, a 12001 e a 1102
kubectl -n ricplt exec deploy/deployment-ricplt-e2term-alpha -- sh -c 'grep -E "mse\|(12001|1102)\|-1\|" "${RMR_SEED_RT:-router.txt}.stash"'

# c) o RMR dele está pronto: deve aparecer uma linha
kubectl -n ricplt logs deploy/deployment-ricplt-e2term-alpha | grep -m1 'stop sending E2_TERM_INIT'
```

Se a conferência (b) falhar por mais de 4 min, volte ao passo 0. Recriar só o E2Term não basta quando o defeito está no RtMgr (achado 105). O log do E2Term gira: em um pod que já está no ar há muito tempo, a linha (c) pode ter sido descartada.

### D.8. kpm-probe (RDL)

É o pod da RDL. Vem antes das xApps, que mandam as propostas a ele.

```bash
sobe ricxapp kpm-probe
rotas 70s | grep kpm-probe-rmr | tail -1
```

**Pronto quando:** o pod está em 1/1 (cerca de 80 s) e a linha termina com `Route Update Status: OK`. O RtMgr reenvia a tabela a cada 60 s; repita o segundo comando até ela aparecer.

### D.9. xApps, uma por vez

Repita para cada xApp anotada no passo 0. **Não suba a seguinte antes do `OK` da anterior.**

```bash
X=xapp-qslice                                   # uma de $XAPPS
sobe ricxapp $X
rotas 70s | grep -- "-$X-rmr" | tail -1         # repita até terminar com OK
```

Ou deixe o terminal esperar por você, na mesma ordem:

```bash
for X in $XAPPS; do
  T=$(date -u +%Y-%m-%dT%H:%M:%SZ); sobe ricxapp $X; OK=nao
  for i in $(seq 30); do
    sleep 3
    if kubectl -n ricplt logs deploy/deployment-ricplt-rtmgr --since-time=$T | grep -- "-$X-rmr" | grep 'Status: OK' >/dev/null; then OK=sim; break; fi
  done
  echo "$X confirmada: $OK"; [ $OK = sim ] || break
done
```

**Pronto quando** as duas conferências passam:

```bash
# a) o último envio a cada destino terminou em OK: não deve imprimir nada
rotas 150s | sed -E 's/.*Endpoint: ([^ ]+) (.*)/\1 \2/' | awk '{u[$1]=$0} END {for (d in u) if (u[d] !~ /Status: OK/) print "SEM OK:", d}'

# b) o AppMgr lista só xApps com pod: não deve imprimir nada
diff <(e2mgr http://service-ricplt-appmgr-http.ricplt:8080/ric/v1/xapps | python3 -c 'import json,sys; print("\n".join(sorted(x["name"] for x in json.load(sys.stdin) if x.get("instances"))))') \
     <(kubectl -n ricxapp get deploy --no-headers | awk '$2 !~ /^0/ {print $1}' | sort)
```

**Se aparecer `successful` sem o `OK`:** o RtMgr se perdeu. Esperar não adianta; volte ao passo 0.

### D.10. A1-PMS e rApps

Só se a bancada tiver o laço Non-RT.

```bash
sobe nonrtric a1pms
e2mgr http://service-ricplt-a1mediator-http.ricplt:10000/A1-P/v2/policytypes; echo
```

**Tipos esperados:** 20000, 20001, 20002, 21000 e 21001. O 20008 só existe quando o pod `xapp-ts-adqp` está no ar. Se faltar algum dos cinco:

```bash
A1_IP=$(kubectl -n ricplt get svc service-ricplt-a1mediator-http -o jsonpath='{.spec.clusterIP}')
$VENV/bin/python scripts/a1/register_policy_types.py --a1-url http://$A1_IP:10000
```

Se faltar o 20008: `kubectl -n ricxapp rollout restart deploy/xapp-ts-adqp`.

Espere o `ric1` ficar disponível (até 3 min) e só então suba os rApps:

```bash
e2mgr http://a1pms.nonrtric:8081/a1-policy/v2/rics; echo      # deve mostrar "state":"AVAILABLE"
sobe nonrtric rapp-ro
sobe nonrtric rapp-go
```

**Pronto quando:** `ric1` está em `AVAILABLE` e os dois rApps estão em 1/1. Se um rApp já estava no ar e falhando, use `kubectl -n nonrtric rollout restart deploy/<rapp>`.

### D.11. NORI

Só se conecta ao E2Term quando uma simulação começa. Por isso o pod pode ter ficado no ar desde o passo 0.

```bash
sobe ricsim $NORI
kubectl -n ricsim exec deploy/$NORI -- test -f /workspace/READY && echo pronto
```

**Pronto quando:** imprime `pronto`. Depois de um reinício do pod, leva cerca de 13 min no notebook. Se não imprimir, acompanhe com `kubectl -n ricsim logs -f deploy/$NORI`.

Com rádio real, este passo é ligar o agente E2 do gNB ([§7.7.3](#773-ran-real)).

### D.12. Conferência final

```bash
bash scripts/bancada_ordem.sh verificar
```

**Pronto quando:** termina com `bancada em ordem` e código 0. Este comando só lê. Só rode uma simulação depois dele.

### Se só um componente reiniciou

| Reiniciou | O que refazer |
| :-- | :-- |
| DBaaS | conferir os tipos A1 (passo 10) e depois a lista de E2T (passo 7a); se algo faltar, tudo a partir do passo 0 |
| RtMgr | tudo a partir do passo 0 |
| E2Mgr | só o E2Term (`para`, esperar o pod sumir e passo 7) |
| E2Term | esperar as três conferências do passo 7 |
| Uma xApp | só ela (passo 9) |
| SubMgr ou A1 Mediator | rodar o `verificar`; se faltar confirmação de rota, tudo a partir do passo 0 |
| WSL ou cluster inteiro | esperar os pods voltarem e refazer tudo a partir do passo 0 |

Descrição: o menor caminho de volta para cada reinício. Na dúvida, comece do passo 0.

### O que o script faz em cada comando

| Comando | O que faz | Passos deste guia |
| :-- | :-- | :-- |
| `verificar` | só lê | as conferências dos passos 1 a 11 |
| `reparar` | recria o E2Term se preciso; reinicia as xApps mais antigas que o RtMgr; refaz os tipos A1 e os rApps parados | 7, 9 e 10 |
| `recriar` | recria o RtMgr e chama o `reparar` | 3, 7, 9 e 10 |
| `recriar-rmr` | recria RtMgr, SubMgr, A1 Mediator e E2Mgr, um de cada vez, e chama o `reparar` | 3 a 7, 9 e 10 |

Descrição: os comandos do script e os passos equivalentes.

**Diferença que importa:** no script, as xApps reiniciam todas juntas. Em 2026-12-23, com oito xApps e a `kpm-probe`, isso fez o RtMgr se perder em duas recriações seguidas; subindo uma por vez, as nove confirmaram na primeira tentativa. Até o script ser corrigido, com muitas xApps prefira este guia.

### Conferências do `verificar` e o passo correspondente

| Conferência | Passo | O que fazer se falhar |
| :-- | :-: | :-- |
| 1. Plataforma pronta | 1 a 7 | subir o que faltar, na ordem |
| 2. E2Term depois do RtMgr | 7 | recriar o E2Term |
| 2b. E2Term registrado no E2Mgr | 7a | recriar o E2Term |
| 2c. E2Term depois do E2Mgr | 7 | recriar o E2Term |
| 3 e 3c. Tabela enviada e aceita | 7b | esperar 4 min; se continuar, passo 0 |
| 3b. RMR do E2Term pronto | 7c | esperar 3 min; se continuar, recriar o E2Term |
| 4. xApps registradas e com pod | 9b | reiniciar a xApp apontada |
| 4b. Rotas confirmadas | 9a | esperar 2 min; se continuar, passo 0 |
| 5. NORI pronto e parado | 11 | esperar o `READY` ou o fim da simulação |
| 6. Laço Non-RT | 10 | registrar os tipos e reiniciar o rApp parado |

Descrição: onde agir para cada falha apontada pelo `verificar`.

### O que foi testado

Em 2026-12-23, no k3s do notebook: a sintaxe de todos os blocos e os comandos que só leem, com a bancada no ar. As paradas e subidas não foram executadas a partir deste texto, porque havia uma campanha rodando. A mesma sequência, dos passos 0 e 3 a 9, foi feita nesse dia pelo roteiro da campanha e deixou a bancada em ordem.
