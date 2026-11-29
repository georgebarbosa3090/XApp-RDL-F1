# 22 — Implantação da bancada completa em servidor

Como levar a bancada inteira para uma estação Linux com mais recursos e implantá-la na ordem certa. A bancada inclui:
- Near-RT RIC J, com o RtMgr corrigido;
- Non-RT RIC;
- RDL F1 e F2;
- xApps, TS original com AD/QP e rApps;
- observabilidade e grafo;
- NORI (ns-3 e 5G-LENA).

O passo a passo detalhado de cada componente continua no [docs/04](04_instalacao_e_operacao.md) §7; aqui ficam a preparação da estação, a sequência completa e o que levar da estação atual.

## 1. Por que mudar de estação

A estação de desenvolvimento tem 8 GB de RAM, com 5 GB para o WSL. Em 29/11, com o RIC, a RDL N12, as 10 xApps proponentes, o TS, o NORI, o Neo4j, o Grafana e o InfluxDB no ar ao mesmo tempo:
- sobraram cerca de 100 MB livres para o Windows, com cerca de 3 GB comprimidos;
- o WSL passou a recusar conexões (`Wsl/Service/0x8007274c`).

Para caber, a bancada rodava com 7 das 10 xApps e os dois rApps escalados para zero. Num servidor Linux nativo não há a camada do WSL, e todos os componentes sobem juntos.

## 2. Requisitos da estação

| Item | Mínimo | Recomendado | Observação |
| :-- | :-- | :-- | :-- |
| Sistema | Ubuntu 22.04 LTS | Ubuntu 24.04 LTS | x86_64. O RtMgr e o TS são compilados para x86_64 |
| Memória | 16 GB | 32 GB | com 32 GB o NORI compila com mais processos (§5) |
| CPU | 8 vCPUs | 16 vCPUs | a compilação do NORI e a simulação em tempo real são os maiores consumidores |
| Disco | 60 GB livres | 100 GB | volume do NORI de 25 GiB, imagens do RIC e evidência das execuções |
| Kernel | módulo `sctp` | igual | o E2 Setup do NORI ao E2Term é SCTP |
| Rede | saída para GitHub, GitLab, gerrit.o-ran-sc.org, nexus3.o-ran-sc.org, Docker Hub, go.dev, PyPI | igual | as fontes e imagens são baixadas nos commits e tags fixados |
| Nós do cluster | 1 | 1 | o RtMgr corrigido e o pacote do TS são montados por `hostPath` |

Descrição: cada linha é um requisito da estação nova. "Mínimo" sobe tudo com folga pequena; "Recomendado" deixa espaço para compilar o NORI mais rápido e rodar campanhas.

## 3. Preparação (uma vez)

### 3.1 Pacotes do sistema e SCTP

```bash
sudo apt-get update
sudo apt-get install -y git curl build-essential cmake ninja-build python3 python3-venv python3-pip tshark
sudo modprobe sctp
echo sctp | sudo tee /etc/modules-load.d/sctp.conf      # carrega o SCTP em cada boot
```

O `tshark` é usado pela dissecação E2 ([docs/04](04_instalacao_e_operacao.md) §7.5). Sem ele, o R14 fica em `WARN`.

### 3.2 k3s

A bancada usa o k3s v1.26.5 ([docs/04](04_instalacao_e_operacao.md) §7.1). Num servidor, o instalador oficial já cria o serviço systemd. O [`install_k3s_service.sh`](../scripts/install_k3s_service.sh) é só para o WSL.

```bash
curl -sfL https://get.k3s.io | INSTALL_K3S_VERSION=v1.26.5+k3s1 sh -s - --write-kubeconfig-mode 644
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml       # ponha no ~/.bashrc
kubectl get nodes                                  # Ready
```

### 3.3 Helm 4

O pós-renderizador dos charts do RIC é um plugin no formato do Helm 4 ([docs/04](04_instalacao_e_operacao.md) §7.2):

```bash
curl -fsSL -o get_helm.sh https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-4
bash get_helm.sh
helm version                                       # v4.x
```

### 3.4 Repositórios e venv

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

### 3.5 Pacote do TS original

O TS original (`ric-app-ts` `beb44e0`) roda num pod com um pacote montado por `hostPath`. O pacote leva o binário, as bibliotecas e o carregador dinâmico ([docs/21](21_ric_real_em_todas_simulacoes.md) §5). Há dois caminhos:

- **Copiar da estação atual.** O pacote leva o próprio carregador, então serve em qualquer Linux x86_64.

  ```bash
  # na estação atual (Ubuntu do WSL)
  tar -C ~/xapps-originais -czf ts-pod-bundle.tgz ts-pod-bundle
  # no servidor
  mkdir -p ~/xapps-originais && tar -C ~/xapps-originais -xzf ts-pod-bundle.tgz
  (cd ~/xapps-originais/ts-pod-bundle && sha256sum --quiet -c MANIFEST.sha256)
  ```

- **Compilar no servidor:**
  1. clonar em `~/xapps-originais` o `ric-app-ts` no commit `beb44e0` e as dependências listadas no [docs/16](16_xapps_originais_malha_fechada.md) §4.3 (RMR, xapp-frame-cpp, rapidjson, gRPC/protobuf e curl);
  2. rodar `bash xapps-originais/ts/build.sh`;
  3. rodar `bash scripts/build_ts_pod_bundle.sh`.

### 3.6 RtMgr corrigido

A fase `rtmgr` compila o binário se ele não existir ([docs/04](04_instalacao_e_operacao.md) §7.2). Ela baixa o Go 1.18.10 e o go-swagger v0.19.0 e compila num pod com a imagem oficial. Outra opção é copiar `~/oran/rtmgr-rdl/rtmgr` da estação atual para o mesmo caminho no servidor e conferir o sha256, que deve começar por `4e1527ff602f`.

## 4. Implantação

### 4.1 Automatizada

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
| 8 | `rapps` | rApp GreenRAN ResourceOptimizer e rApp de governança | `scripts/deploy_rapps.sh` | `nonrtric` |
| 9 | `observabilidade` | InfluxDB 2 e Grafana, com o dashboard das simulações | `scripts/observe/deploy_observability.sh` | `monitoring` |
| 10 | `grafo` | Neo4j e o exportador do grafo (§6) | `helm upgrade --install kg-neo4j` | `nonrtric` |
| 11 | `nori` | chart `nori-ns3`, com os patches 0001 a 0004 | `helm upgrade --install nori-ns3` | `ricsim` |
| 12 | `ordem` | repara e verifica a ordem de subida | `scripts/bancada_ordem.sh` | |

Descrição: cada linha é uma fase do script, na ordem de `tudo`.
- O RIC sobe antes das xApps, porque elas se registram no AppMgr e o RtMgr gera as rotas delas.
- A RDL sobe antes das proponentes e do TS, porque os pods deles usam o venv e a RMR do volume da `kpm-probe`.
- O A1-PMS sobe antes do TS e dos rApps, porque os dois publicam políticas por ele.
- O NORI pode compilar a qualquer momento: ele só se conecta ao E2Term quando um cenário roda.

**Tempo.**
- Na primeira vez, as fases `ric` e `rtmgr` baixam imagens e fontes.
- A fase `nori` não espera a compilação, que leva horas na primeira vez. Por isso, a fase `ordem` só passa depois que o NORI fica pronto (`/workspace/READY`). Enquanto isso, ela termina apontando só o NORI.
- Depois que o NORI terminar: `bash scripts/implantar_servidor.sh ordem`.

### 4.2 Manual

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
bash scripts/observe/deploy_observability.sh
python scripts/kg/dump_catalog_kg.py --out /tmp/kg_catalogo.json
helm upgrade --install kg-neo4j deploy/helm/kg-neo4j -n nonrtric --set testSource.enabled=true --set-file testSource.kgJson=/tmp/kg_catalogo.json
helm upgrade --install nori-ns3 deploy/helm/nori-ns3 -n ricsim --create-namespace --set build.jobs=8 --set resources.limits.memory=12Gi
kubectl -n ricsim logs -f deploy/nori-ns3          # até a compilação terminar
bash scripts/bancada_ordem.sh verificar
```

As regras de reinício do [docs/04](04_instalacao_e_operacao.md) §7.0 valem igual:
- reiniciou o RtMgr: reinicie o E2Term e as xApps;
- reiniciou o E2Term: espere a tabela com a rota 12001;
- escalou uma xApp para zero: ela precisa sair do AppMgr.

## 5. Ajustes para uma estação maior

| Variável ou valor | Padrão (estação de 8 GB) | Sugestão com 32 GB | Onde |
| :-- | :-- | :-- | :-- |
| `NORI_JOBS` (`build.jobs`) | 2 | 8 | fase `nori`; mais processos encurtam a compilação do 5G-LENA |
| `NORI_MEM` (`resources.limits.memory`) | 3584Mi | 12Gi | fase `nori`; o limite cresce com os processos (com 2 processos, 3,5 GiB) |
| `neo4j.heapMax` e `neo4j.pageCache` | 256m e 64m | 1g e 512m | `deploy/helm/kg-neo4j/values.yaml` |
| xApps proponentes | 10 ativas | 10 ativas | `deploy/helm/xapps-proponentes/values.yaml` (`enabled`) |
| `.wslconfig` | 5 GB | não se aplica | só no WSL |

Descrição: cada linha é um ajuste que a estação de desenvolvimento não comportava. As sugestões de 32 GB são pontos de partida, não medições; confira com `bash scripts/observe/pods_memory.sh` depois de subir.

## 6. Limitações conhecidas

- **Grafo sem fonte real na bancada de pods.**
  - O CronJob do `kg-neo4j` lê `GET /kg` do serviço `service-ricxapp-iqos-xapp-rdl-http`, da xApp RDL autônoma, que não é implantada na bancada de pods.
  - A RDL da `kpm-probe` não abre o servidor HTTP da `RDLxApp` (`rdl_pod.py`).
  - Por isso a fase `grafo` usa por padrão `KG_FONTE=teste`, o grafo do RDL-N1 decidindo o catálogo sem ns-3, que não é evidência experimental ([docs/11](11_governanca_hierarquica_xapps.md)).
  - Para ter o grafo das execuções, falta a `kpm-probe` expor `GET /kg`.
- **Governança (NetworkPolicy) fora de `tudo`.**
  - O chart `ric-governance` restringe quem manda RIC Control ao E2Term e quem propõe à RDL ([docs/11](11_governanca_hierarquica_xapps.md)).
  - Ele também leva a lista de rotas interceptadas da RC xApp ([docs/21](21_ric_real_em_todas_simulacoes.md) §6.2).
  - A política da porta da RDL ainda aponta para os rótulos da xApp RDL autônoma, e o chart não foi verificado com a bancada de pods. Por isso é a fase opcional `governanca`. Confira a cadeia E2 com um cenário depois de aplicá-la.
- **`hostPath`.** O RtMgr corrigido e o pacote do TS precisam estar no nó onde os pods rodam. Num cluster com mais de um nó, use um nó só para a bancada ou fixe os pods nele.
- **`reproducibility/versions.lock`.**
  - Os campos `k3s` (v1.28.8) e `helm` (v3.14+) de `[infrastructure]` não correspondem à bancada atual (k3s v1.26.5 e Helm 4), e `oran_sc_release` ainda diz "I". O certificador não lê esses campos, mas eles devem ser corrigidos antes de citar o lock como referência de ambiente.
  - O certificador lê `[infrastructure].os` ("Ubuntu 24.04 LTS (WSL2)") no R7, quando o perfil da execução não declara o próprio SO. As execuções do NORI usam o SO do perfil `profile.nori`, o do pod, e não mudam. Já uma execução da pilha nativa no servidor terá R7 em `WARN` até o lock registrar o SO do servidor.
- **Rancher.** Não entra em `tudo`. Com memória sobrando, [`deploy_rancher.sh`](../scripts/observe/deploy_rancher.sh) instala o cert-manager e o Rancher.

## 7. Verificação depois de subir

```bash
bash scripts/bancada_ordem.sh verificar                 # nove passos da ordem de subida, código 0
bash scripts/run_nori_scenario.sh S8 9401               # um cenário pela cadeia E2 real
bash scripts/collect_nori_run.sh <run_id>
python scripts/certification/certify_chain.py
bash scripts/observe/grafana.sh                         # Grafana em http://localhost:3000
bash scripts/observe/influx_live.sh                     # alimenta o InfluxDB com a execução corrente
kubectl -n nonrtric port-forward svc/kg-neo4j 7474:7474 # Neo4j Browser em http://localhost:7474
```

Num servidor sem interface gráfica, o `port-forward` escuta em 127.0.0.1. Para abrir de outra máquina, use um túnel SSH, por exemplo `ssh -L 3000:127.0.0.1:3000 <servidor>`.

A semente 9401 é só um exemplo. Os cenários, sementes e regras de campanha seguem os pré-registros em [`docs/preregistros`](preregistros) e as regras do [docs/21](21_ric_real_em_todas_simulacoes.md).

## 8. O que levar da estação atual

1. **Commits e push.** O servidor clona do GitHub, e o `pre` falha se a bancada não estiver no git. Na estação atual, faltam entrar no git:
   - os scripts `deploy_ric.sh`, `deploy_xapps.sh`, `deploy_ts_original.sh`, `deploy_rapps.sh`, `lib_pacote.sh`, `bancada_ordem.sh`, `build_ts_pod_bundle.sh` e `implantar_servidor.sh`;
   - os charts `xapps-proponentes`, `xapp-ts-original` e `rapps`;
   - o patch do RtMgr, a receita do Release J e os patches 0002 a 0004 do NORI;
   - o docs/21 e este documento;
   - as alterações em `src/`, na `kpm-probe` e nos certificadores.

   O ramo `malha-fechada` do F1 e o `main` do F2 também têm commits que ainda não foram enviados ao GitHub. Os scripts de implantação empacotam o `src/` pelo `git archive` do commit, então só o que estiver commitado entra nos pods.
2. **Arquivos fora do git, opcionais:** o pacote do TS (§3.5) e o binário do RtMgr (§3.6). Os dois podem ser refeitos no servidor.
3. **Dados.** As execuções em `experiments/` e os relatórios seguem as regras de cada campanha. A bancada nova não precisa deles para subir.
