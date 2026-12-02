# 18 — Implantação da bancada completa em servidor

Como levar a bancada inteira para uma estação Linux com mais recursos e implantá-la na ordem certa. A bancada inclui:
- Near-RT RIC J, com o RtMgr corrigido;
- Non-RT RIC;
- RDL F1 e F2;
- xApps, TS original com AD/QP e rApps;
- observabilidade e grafo;
- NORI (ns-3 e 5G-LENA).

O passo a passo detalhado de cada componente continua no [docs/04](04_instalacao_e_operacao.md) §7; aqui ficam a preparação da estação, a sequência completa e o que levar da estação atual. Os comandos, prontos para copiar na ordem, estão em [19_comandos_no_servidor.md](19_comandos_no_servidor.md).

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
| Bancada NORI pronta | Ubuntu 22.04.5, g++ 11.4 da distribuição, os quatro patches do lock aplicados (`0001-rc-control-ack` a `0004-rdl-control-no-tempo-simulado`, [04](04_instalacao_e_operacao.md), seção do NORI), E2AP v3.01 | igual | sem acesso ao PPA do Launchpad, a base 20.04 do Dockerfile oficial não tem gcc-11: use `NORI_IMAGE=ubuntu:22.04 NORI_GCC11=distro` ([docs/20](20_clusters_k3s_e_k8s.md) §2 e §5, achado 80). Referência: pronto em 35 min com `build.jobs: 2` numa estação de 4 vCPUs. Conferir no `BUILD_INFO.json` do pod (`os`, `compiler`, `gcc11_source`, `nori_patches`, `e2ap`) e com `bash scripts/conferir_patches_nori.sh` (a árvore compilada é o NORI fixado mais os quatro patches) |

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

O TS original (`ric-app-ts` `beb44e0`) roda num pod com um pacote montado por `hostPath`. O pacote leva o binário, as bibliotecas e o carregador dinâmico ([docs/17](17_ric_real_em_todas_simulacoes.md) §5). Há dois caminhos:

- **Copiar da estação atual.** O pacote leva o próprio carregador, então serve em qualquer Linux x86_64.

  ```bash
  # na estação atual (Ubuntu do WSL)
  tar -C ~/xapps-originais -czf ts-pod-bundle.tgz ts-pod-bundle
  # no servidor
  mkdir -p ~/xapps-originais && tar -C ~/xapps-originais -xzf ts-pod-bundle.tgz
  (cd ~/xapps-originais/ts-pod-bundle && sha256sum --quiet -c MANIFEST.sha256)
  ```

- **Compilar no servidor:**
  1. clonar em `~/xapps-originais` o `ric-app-ts` no commit `beb44e0` e as dependências listadas no [docs/12](12_xapps_originais_malha_fechada.md) §4.3 (RMR, xapp-frame-cpp, rapidjson, gRPC/protobuf e curl);
  2. rodar `bash xapps-originais/ts/build.sh`;
  3. rodar `bash scripts/build_ts_pod_bundle.sh`.

### 3.6 RtMgr corrigido

A fase `rtmgr` compila o binário se ele não existir ([docs/04](04_instalacao_e_operacao.md) §7.2). Ela baixa o Go 1.18.10 e o go-swagger v0.19.0 e compila num pod com a imagem oficial. Outra opção é copiar `~/oran/rtmgr-rdl/rtmgr` da estação atual para o mesmo caminho no servidor e conferir o sha256, que deve começar por `4e1527ff602f`. Os comandos da cópia estão no [§5 dos comandos](19_comandos_no_servidor.md#5-pacote-do-ts-original-e-binário-do-rtmgr).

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
| 9 | `governanca` | NetworkPolicies do `ric-governance` para a bancada de pods e teste da conectividade permitida e bloqueada (§6.2) | `helm upgrade --install ric-governance` | `ricplt`, `ricxapp` |
| 10 | `observabilidade` | InfluxDB 2 e Grafana, com o dashboard das simulações | `scripts/observe/deploy_observability.sh` | `monitoring` |
| 11 | `grafo` | Neo4j e o exportador, que lê `GET /kg` da RDL na `kpm-probe` (§6.1) | `helm upgrade --install kg-neo4j` | `nonrtric` |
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

## 5. Ajustes para uma estação maior

| Variável ou valor | Padrão (estação de 8 GB) | Sugestão com 32 GB | Onde |
| :-- | :-- | :-- | :-- |
| `NORI_JOBS` (`build.jobs`) | 2 | 8 | fase `nori`; mais processos encurtam a compilação do 5G-LENA |
| `NORI_MEM` (`resources.limits.memory`) | 3584Mi | 12Gi | fase `nori`; o limite cresce com os processos (com 2 processos, 3,5 GiB) |
| `neo4j.heapMax` e `neo4j.pageCache` | 256m e 64m | 1g e 512m | `deploy/helm/kg-neo4j/values.yaml` |
| xApps proponentes | 10 ativas | 10 ativas | `deploy/helm/xapps-proponentes/values.yaml` (`enabled`) |
| `.wslconfig` | 5 GB | não se aplica | só no WSL |

Descrição: cada linha é um ajuste que a estação de desenvolvimento não comportava. As sugestões de 32 GB são pontos de partida, não medições; confira com `bash scripts/observe/pods_memory.sh` depois de subir.

## 6. Grafo, governança e versões

### 6.1 Grafo das execuções

A RDL da `kpm-probe` serve `GET /kg` na porta 8080, a mesma visão da `RDLxApp` (`src/observability/health_server.py`).
- Sem parâmetro, devolve as contagens por tipo de nó; com `full=true`, o grafo inteiro (`xapp-rdl/knowledge-graph/v1`).
- O grafo é o do decisor persistente (`rdl_pod.knowledge_graph`), que acumula conflitos e decisões durante a vida do pod.
- O CronJob do `kg-neo4j` lê `service-ricxapp-kpm-probe-http.ricxapp:8080` por padrão (`source.url`) e grava no Neo4j a cada minuto. A fase `grafo` usa essa fonte (`KG_FONTE=rdl`).
- `KG_FONTE=teste` continua disponível para conferir o Neo4j sem a RDL no ar: grava o grafo do RDL-N1 decidindo o catálogo, sem ns-3, que não é evidência experimental ([docs/10](10_governanca_hierarquica_xapps.md)).
- Com a xApp RDL autônoma (chart `iqos-xapp-rdl`), use `--set source.url=http://service-ricxapp-iqos-xapp-rdl-http.ricxapp:8080`.
- Teste: `tests/unit/test_kpm_probe_kg.py`.

### 6.2 Governança na bancada de pods

O chart `ric-governance` restringe quem manda RIC Control ao E2Term e quem fala com a RDL ([docs/10](10_governanca_hierarquica_xapps.md)). Os valores padrão são da xApp RDL autônoma. [`values-rdl-pods.yaml`](../deploy/helm/ric-governance/values-rdl-pods.yaml) adapta o chart à bancada de pods:
- a RDL e o único controlador do E2Term passam a ser a `kpm-probe` (`app.kubernetes.io/name: kpm-probe`);
- as proponentes e o pod AD/QP já levam o rótulo `rdl.governance/proposer: "true"`, então alcançam a porta RMR da RDL. O TS original não tem o rótulo e não a alcança, como na regra do RMR 30000 ([docs/12](12_xapps_originais_malha_fechada.md) §4.3);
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

Ainda não foi executada em cluster: a estação de 8 GB parou de responder antes. A primeira execução no servidor é o teste. Depois dela, rode um cenário e confira a cadeia E2 completa (§7).

### 6.3 Versões no `reproducibility/versions.lock`

- **`[infrastructure]`:** k3s `v1.26.5+k3s1` (Kubernetes v1.26.5) e Helm `v4`, os da bancada atual. A versão exata do Helm 4 não foi registrada; anote a do servidor (`helm version`). k3d e Rancher ficam marcados como da bancada anterior.
- **`[oran-sc]`:** as imagens da receita do Release J: SubMgr 0.10.2, E2Mgr e E2Term 6.0.6, AppMgr 0.5.8, A1 Mediator 3.2.2, DBaaS 0.6.4 e RtMgr 0.9.6 com o patch. Também o commit do `ric-dep`.
- **`profile.nori`:** `oran_sc_release = "J"`, o RIC das execuções NORI desde 27/11.
- **Certificador:** só confere os commits, as versões do ns-3 e do 5G-LENA e os patches do NORI (R6), e o SO (R7). O R7 usa o SO de cada perfil: `profile.nori` é o pod (Ubuntu 20.04) e `profile.native` é "Ubuntu 24.04". Num servidor com outro SO, as execuções da pilha nativa terão R7 em `WARN` até o perfil registrar o SO novo.

### 6.4 Outras limitações

- **`hostPath`.** O RtMgr corrigido e o pacote do TS precisam estar no nó onde os pods rodam. Num cluster com mais de um nó, use um nó só para a bancada ou fixe os pods nele.
- **Rancher.** Não entra em `tudo`. Com memória sobrando, [`deploy_rancher.sh`](../scripts/observe/deploy_rancher.sh) instala o cert-manager e o Rancher.

## 7. Verificação depois de subir

```bash
bash scripts/bancada_ordem.sh verificar                 # nove passos da ordem de subida, código 0
RC_MODE=xapps bash scripts/run_nori_scenario.sh S8 9401 # um cenário pela cadeia E2 real (bancada de pods: RC_MODE=xapps)
python scripts/certification/certify_chain.py --run nori_S8_B3_seed9401
bash scripts/observe/grafana.sh                         # Grafana em http://localhost:3000
bash scripts/observe/influx_live.sh                     # alimenta o InfluxDB com a execução corrente
kubectl -n nonrtric port-forward svc/kg-neo4j 7474:7474 # Neo4j Browser em http://localhost:7474
```

Num servidor sem interface gráfica, o `port-forward` escuta em 127.0.0.1. Para abrir de outra máquina, use um túnel SSH, por exemplo `ssh -L 3000:127.0.0.1:3000 <servidor>`.

A semente 9401 é só um exemplo. Os cenários, sementes e regras de campanha seguem os pré-registros em [`docs/preregistros`](preregistros) e as regras do [docs/17](17_ric_real_em_todas_simulacoes.md).

## 8. O que levar da estação atual

1. **Código.** O servidor clona do GitHub, e o `pre` falha se os arquivos da bancada não estiverem no git. Desde 29/11, a bancada está no ramo `malha-fechada` do F1 e no `main` do F2, os dois enviados ao GitHub. Os scripts de implantação empacotam o `src/` pelo `git archive` do commit, então só o que estiver commitado entra nos pods: antes de clonar no servidor, confira que o ramo local não tem commits por enviar (`git status -sb`).
2. **Arquivos fora do git, opcionais:** o pacote do TS (§3.5) e o binário do RtMgr (§3.6). Os dois podem ser refeitos no servidor.
3. **Dados.** As execuções em `experiments/` e os relatórios seguem as regras de cada campanha. A bancada nova não precisa deles para subir.
