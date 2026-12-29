# 09 — Bancada NORI: cobertura de S0–S15, O-RAN SC e patches

Este documento reúne: [Parte A — Relatório técnico dos patches do NORI (ns-3.42 + 5G-LENA + e2sim)](#parte-a--relatório-técnico-dos-patches-do-nori-ns-342--5g-lena--e2sim).

Avaliação de 2026-12-03, feita sobre o código compilado na bancada (NORI `8a30867` com os patches 0001–0004), o catálogo, o código das xApps, dos rApps e da RDL e a evidência da campanha de 2026-12-02. Os dados e o certificado dessa campanha saíram do repositório em 2026-12-23 ([06](06_metodologia_e_resultados.md#dados-fora-do-repositório)).

> Texto resumido em 2026-12-15; a versão completa está no histórico do git (commit `9b153425`).

## Versão em uso: NORI v3.00 original, editado com patches próprios

**O NORI em uso é a versão v3.00 baixada do repositório original do LASSE/UFPA (tag `nori-v3.00`, commit `736914c3`, 2026-12-08; ns-3.48 `d2add90b` e 5G-LENA v5.1 `cedceadd`), editada só pelos patches específicos deste projeto listados abaixo.** Nenhuma outra alteração é feita no código baixado. Os patches ficam em [`deploy/helm/nori-ns3/files/patches-v3`](../deploy/helm/nori-ns3/files/patches-v3) e são aplicados na ordem da tabela.

| Patch | Criado em | Estado em 2026-12-15 | O que faz |
| :-- | :-- | :-- | :-- |
| 0001 — ACK do RIC Control | 2026-11-08 (`c04f7acc`) | **Desativado** (só para conferência) | Fazia o E2SM-RC responder ao RIC com ACK. Sanado pela v3.00, que já responde com ACK ou Failure. |
| 0002 — Controles da RDL | 2026-11-29 (`a1e0fc60`) | Portado para a v3.00; em validação | Recebe pela E2 handover, margem do A3, peso do escalonador, estado da célula e potência, e responde a cada um com ACK ou Failure e a causa. |
| 0003 — Network Layout Interface (NLI) | 2026-11-29 (`a1e0fc60`) | Reescrito para a v3.00; em validação | Componente (`nori-nli`) que lê a topologia e o tráfego de um arquivo JSON externo e monta a rede. Cenário novo é arquivo novo: sem patch e sem recompilar. |
| 0004 — Controle no tempo simulado | 2026-11-29 (`a1e0fc60`) | **Desativado** (só para conferência) | Aplicava o controle no instante simulado corrente. Sanado pela v3.00, que tem fila própria para isso. |
| 0005 — Medidas do KPM | 2026-12-03 (`34d64465`) | Portado; em validação | Acrescenta ao KPM RSRP e RSRQ, SINR em dB, fila, atraso e descarte do RLC, ocupação de PRB em % e potência média da célula. |
| 0006 — Cota com peso e medições | 2026-12-15 | Escrito; em validação | Cota de PRB e peso do escalonador ativos ao mesmo tempo; contadores de handover; estado real da célula no CCC; relatórios KPM alinhados ao período. |
| 0007 — Simulação espera a RDL | 2026-12-15 | Escrito; em validação | A cada janela, a simulação para até a RDL terminar a decisão e os controles serem aplicados. |
| 0008 — Espera as rotas RMR | 2026-12-16 | Validado no S5, braço N12 (9 execuções válidas, sementes 17101 a 17105) | Depois das assinaturas, a simulação espera 10 s no relógio de parede, com o relógio simulado parado, para o RtMgr entregar as rotas ao E2Term ([achado 103](07_certificacao_e_achados.md)). |
| 0009 — Posições geográficas na NLI | 2026-12-23 | Validado com o RIC em 2026-12-25 (S9 e S15, uma execução cada) | Com `radio.coordenadas` igual a `geograficas`, a NLI lê latitude, longitude e altitude. É o que o canal de satélite exige (S9 e S15). Sem o campo, nada muda. |
| 0010 — Encerramento sem `Ptr` na thread do E2 | 2026-12-28 | Validado com o RIC em 2026-12-28 (S6, cinco execuções com a mesma semente) | Corrige a quebra do ns-3 ao encerrar ([achado 110](07_certificacao_e_achados.md#b33-f3-o-ns-3-quebra-ao-encerrar)): a thread do E2 deixa de mexer na contagem de referências dos objetos da simulação. |

**Correções no 5G-LENA.** O coletor de estatísticas por UE (`nr-bearer-stats-connector.cc`) tem dois defeitos. O `entrypoint.sh` os corrige no próprio arquivo e registra cada um no `BUILD_INFO.json`.

| Correção | Estado | O que faz |
| :-- | :-- | :-- |
| `nr_stats_connector_corrigido` | Em uso | Evita a quebra `free(): invalid pointer` quando um UE refaz o acesso. |
| `nr_stats_connector_religa_apos_queda` | Testada no RIC real em 2026-12-28 e aprovada. Instalada no NORI do notebook; o do servidor remoto ainda não tem | O KPM volta a contar a vazão e o atraso do UE que se reconecta (achado 122). Antes, a vazão ficava em zero até o fim. |

Descrição: a segunda correção tira o UE das listas de "já vistos" quando o enlace cai (`RadioLinkFailure`) ou quando uma troca de célula falha (`HandoverEndError`). A conexão seguinte liga os contadores de novo.

- **Ela muda o KPM que as xApps recebem.** Só entra no NORI entre campanhas, e uma campanha não pode misturar execuções com e sem ela.
- **Critério do teste, fixado antes de compilar:** em execuções com quedas do enlace, nenhuma vazão zero falsa e razão entre a vazão do KPM e a medida fim a fim entre 0,9 e 1,1 depois da primeira desconexão. Sem quedas, a razão é 1,00. Com o defeito, foi 0,63 no S6 (`B3F`, semente 27000) e 0,68 no S2 (`B3F`, semente 29000).
- **No S6 o resultado fim a fim tem de ser idêntico ao de antes,** porque nenhuma xApp desse cenário lê a vazão ou o atraso.

**Resultado do teste (2026-12-28):** as três execuções passaram na primeira tentativa.

| Execução (`B3F`) | Primeira desconexão | Vazão do KPM / fim a fim, sem a correção | Com a correção | Vazão zero falsa |
| :-- | --: | --: | --: | --: |
| S6, semente 27000, 1ª vez | 5,4 s | 0,63 | 1,00 | nenhuma |
| S6, semente 27000, 2ª vez | 5,4 s | 0,63 | 1,00 | nenhuma |
| S2, semente 29000 | 3,2 s | 0,68 | 0,99 | nenhuma |

Descrição: a razão é medida depois da primeira desconexão. As duas execuções do S6 repetiram a de antes, com o mesmo resultado fim a fim.

- **No S2, só a razão se compara.** A execução sem a correção era do pré-registro 29, com o canal fixo, e a do teste teve o canal sorteado. Por isso o teste não diz se a correção muda os pedidos das xApps no S2.

### Onde a NLI entra

![Onde a NLI entra no ns-3 com o NORI](figures/01_arquitetura_e_modelagem/nli_no_nori_ns3.svg)

**Descrição:** a Network Layout Interface (NLI) é o programa principal da simulação (`contrib/nori/examples/nori-nli.cc`, patch 0003). Ela fica dentro do ns-3, acima do NORI e do módulo NR.

1. **Lê o arquivo do cenário:** posições, UEs, fatias, tráfego, canal, antenas e escalonador.
2. **Monta o módulo NR:** gNBs, canal de rádio e UEs.
3. **Aciona o NORI:** chama `InstallE2Term`, que instala o E2Term em cada gNB com o endereço do RIC. Com `--e2=false`, este passo não ocorre.
4. **Inicia a simulação:** o KPM e o RIC Control passam pelo E2, entre a gNB e o E2Term do RIC. A NLI não participa das decisões.

O desenho mostra uma gNB e simplifica o RIC. Os campos do arquivo estão em [`simulations/nori/cenarios/LEIAME.md`](../simulations/nori/cenarios/LEIAME.md).

### Como o NORI enxerga as células vizinhas

O patch 0005 faz a medida, mas não guarda uma lista de vizinhas. Para cada UE, a cada relatório KPM (`E2Interface::XappRdlUeRadio`), ele:

1. Percorre **todas** as gNBs da simulação, não só a que atende o UE.
2. Divide a potência atual da gNB pelos elementos de recurso da banda.
3. Desconta a perda de percurso do modelo de canal. O resultado é o **RSRP** (potência recebida).
4. Soma a potência das células do mesmo canal mais o ruído e calcula o **RSRQ** da célula que atende: N × RSRP / RSSI, com N igual ao número de RBs dela.
5. Envia ao RIC `RF.serving.RSRP`, `RF.serving.RSRQ`, `RF.serving.RSSINR` e um `RF.RSRP.cell.<id>` por célula.

- **Por que foi preciso:** o RSRP interno do 5G-LENA dava cerca de −250 dBm, e o RSRQ era sempre 0.
- **Efeito prático:** se uma xApp baixa a potência de uma célula, o RSRP dela cai no relatório seguinte. O Load Balancer usa essa medida para escolher o destino.
- **Limites:** não inclui ganho de feixe nem desvanecimento rápido. O RSRQ supõe todas as células com carga plena.
- **Handover automático (A3):** não usa essas medidas. O UE relata as dele pelo RRC, e a gNB decide com a margem ajustável do patch 0006.

**Quem é vizinha de quem** vem do cenário (`topology` no `catalog.json` ou no `closed_loop.json`), não do patch. A RDL usa isso em três regras ([`inter_cell.py`](../src/core/inter_cell.py)):

| Regra | O que impede | Precisa da lista de vizinhas? |
| :-- | :-- | :-: |
| Handover para célula reduzida | mandar UEs para uma célula que outra xApp desliga ou enfraquece | não, basta o destino |
| Ping-pong | xApps diferentes levando e trazendo o mesmo UE em até 5 s | não |
| Vizinhas dormindo | desligar duas células vizinhas ao mesmo tempo | sim |

Descrição: as regras entre células da RDL-N1 e o conhecimento que cada uma usa.

### O que sustenta S9 a S15 no RIC real

| Atualização | O que acrescenta |
| :-- | :-- |
| 0002 | recebe handover, margem do A3, potência e liga/desliga da célula, com ACK ou falha |
| 0003 | monta a rede com várias gNBs a partir de um arquivo JSON |
| 0005 | mede as células vizinhas (seção anterior) |
| 0006 | contadores de handover, estado real da célula e margem do A3 ajustável durante a simulação |
| 0007 | para a simulação até a RDL decidir |
| 0008 | espera as rotas do RIC antes de começar |
| 0009 | aceita posições em latitude, longitude e altitude, exigidas pelo canal de satélite |
| Código da RDL ([pré-registro 13](preregistros/13_ablacao_conhecimento_rdl_n1.md), emenda 2) | leva a vizinhança às xApps e injeta a falha de célula do S13 |

Descrição: o que cada atualização acrescenta.

**Situação em 2026-12-23.** Nenhum destes cenários tem resultado no RIC real.

| Cenário | Situação | O que falta |
| :-- | :-- | :-- |
| S11 (rodovia), S13 (desastre) | arquivo pronto | validar e rodar no servidor remoto (pré-registro 13, parte B) |
| S10 (UAV), S12 (fábrica), S14 (radar) | arquivo escrito em 2026-12-23 | validar no RIC real |
| S9, S15 (satélite) | rodaram com o RIC em 2026-12-25, com o 0009 | [ver a validação](#imagem-pronta-sem-compilar-no-cluster): faixa de potência própria desde então; nos dois, só a `rogue` do S15 faz pedidos |

Descrição: situação de cada cenário na pilha com o RIC real.

- **S12 e S14:** têm uma célula só. A cota de PRB vale para a célula inteira, como no cenário nativo.
- **S15:** a xApp `rogue` em execução pede potência de 45 e 5 dBm e cota de 150 %. Os pedidos do catálogo (célula inexistente e 90 dBm) não se repetem em malha fechada.
- **S9 e S15:** o satélite fica parado, como um instantâneo do feixe. Não há movimento orbital nem Doppler, como no cenário nativo.
- **O 0010 também muda o programa compilado.** Ele só entra no NORI entre campanhas, e a imagem publicada ainda não o traz.
- **O 0009 muda o programa compilado.** As campanhas já registradas (pré-registros 13, 18 e 19) terminam no NORI sem ele; a troca vem depois delas.

## Como instalar a bancada

Há três caminhos. Os três usam os mesmos commits e os mesmos patches; muda só quem executa os passos.

| Opção | Quando usar | O que é preciso |
| :-- | :-- | :-- |
| [1. Helm](#opção-1--automatizada-pelo-helm) (recomendada) | uso normal | cluster Kubernetes ou k3s e Helm |
| [2. Kubernetes sem Helm](#opção-2--manual-pelo-kubernetes-sem-helm) | cluster em que o Helm não é permitido | cluster e `kubectl` |
| [3. Tudo à mão](#opção-3--tudo-à-mão-no-ubuntu-2404) | conferir ou depurar cada passo, sem contêiner | Ubuntu 24.04, 25 GB de disco e 4 GB de RAM livres |

Nas opções 1 e 2, o pod baixa o NORI e os demais fontes, aplica os patches e compila. A primeira compilação leva horas. Ele fica `1/1` quando termina. O volume guarda o resultado, então reiniciar o pod não recompila.

> **Estado em 2026-12-15:** os patches reproduzem exatamente a árvore de desenvolvimento e passaram na conferência de sintaxe. A compilação completa no cluster e a execução com o RIC ainda estão em andamento.

### Ordem dos componentes

O NORI é o último a subir, porque pede o E2 Setup ao conectar. A ordem completa, os sinais de pronto e as regras de reinício estão no [04 §7.0](04_instalacao_e_operacao.md#70-sequência-de-implantação-manual-e-automatizada). Para subir e conferir cada componente à mão, use o [04, Parte D](04_instalacao_e_operacao.md#parte-d--ordem-de-subida-da-bancada-componente-por-componente).

| Ordem | Componente | Comando | Namespace |
| --: | :-- | :-- | :-- |
| 1 | RtMgr com o patch das rotas de ACK (compila uma vez) | `bash deploy/ric/rtmgr-rdl/build_rtmgr_rdl.sh tudo` | `rtmgr-build` |
| 2 | Near-RT RIC: DBaaS, AppMgr, RtMgr, E2Mgr, E2Term, SubMgr e A1 Mediator | `bash scripts/deploy_ric.sh` | `ricplt` |
| 3 | Non-RT RIC: A1-PMS e tipos de política | `bash scripts/smo/deploy_a1pms.sh` | `nonrtric` |
| 4 | RDL-N1 e RDL-N2 na `kpm-probe` | `RDL_LEVEL=N12 bash scripts/deploy_kpm_probe.sh -f deploy/helm/xapp-kpm-probe/values-rdl-pods.yaml` | `ricxapp` |
| 5 | xApps proponentes | `bash scripts/deploy_xapps.sh` | `ricxapp` |
| 6 | Traffic Steering original e AD/QP | `bash scripts/deploy_ts_original.sh` | `ricxapp` |
| 7 | rApps RO e GO | `bash scripts/deploy_rapps.sh` | `nonrtric` |
| 8 | InfluxDB e Grafana | `bash scripts/observe/deploy_observability.sh` | `monitoring` |
| 9 | Grafo (Neo4j) | `helm upgrade --install kg-neo4j deploy/helm/kg-neo4j -n nonrtric --create-namespace` | `nonrtric` |
| 10 | NORI | uma das três opções abaixo | `ricsim` |
| 11 | Conferência da ordem | `bash scripts/bancada_ordem.sh verificar` | |

Esses roteiros usam Helm. Para instalar um chart deste repositório só com `kubectl`, gere os manifestos em qualquer máquina que tenha o Helm e aplique o resultado:

```bash
helm template kg-neo4j deploy/helm/kg-neo4j -n nonrtric > kg-neo4j.yaml
kubectl apply -n nonrtric -f kg-neo4j.yaml
```

Os charts da RDL, das xApps e dos rApps também precisam do pacote de código que o roteiro monta a partir do commit. Nesses casos, siga os comandos do próprio roteiro.

O [`implantar_servidor.sh`](../scripts/implantar_servidor.sh) executa os componentes na ordem. Por enquanto, a fase `nori` dele instala a bancada anterior (`nori-ns3`); a v3.00 se instala por uma das opções abaixo.

### Opção 1 — Automatizada pelo Helm

```bash
helm upgrade --install nori3 deploy/helm/nori-ns3 -n ricsim --create-namespace \
  -f deploy/helm/nori-ns3/values-v3.yaml
kubectl -n ricsim logs -f deploy/nori3          # acompanha o preparo e a compilação
kubectl -n ricsim get pods                      # pronto quando nori3 estiver 1/1
```

Ajustes mais comuns, acrescentados ao comando:

| Opção | Para quê |
| :-- | :-- |
| `--set build.jobs=8 --set resources.limits.memory=12Gi` | compilar mais rápido numa máquina com 32 GB (o padrão é 2 processos e 3,5 GiB) |
| `--set aptMirror=http://br.archive.ubuntu.com/ubuntu/` | rede em que o espelho padrão do Ubuntu não responde |
| `--set ric.e2termAddress=<endereço>` | E2Term fora do endereço padrão |

Para trocar ou acrescentar um patch, mude o arquivo em `files/patches-v3` e repita o comando. Só o que mudou é recompilado.

### Imagem pronta (sem compilar no cluster)

Desde 2026-12-25, o NORI v3.00 com os patches também sai compilado, em imagem e chart no GitHub Packages:

| Item | Endereço |
| :-- | :-- |
| Imagem | `ghcr.io/georgebarbosa3090/nori-rdl:v3.00-rdl.1` |
| Chart | `oci://ghcr.io/georgebarbosa3090/charts/nori-ns3`, versão 0.2.0 |

```bash
helm upgrade --install nori3 deploy/helm/nori-ns3 -n ricsim --create-namespace \
  -f deploy/helm/nori-ns3/values-v3.yaml -f deploy/helm/nori-ns3/values-imagem.yaml
```

- **O que traz:** os patches 0002, 0003, 0005, 0006, 0007, 0008 e 0009, e a correção dos limites do e2sim.
- **O que fica no volume:** só as execuções e os logs. O programa vem sempre da imagem.
- **Conferência:** o pod só fica pronto se os patches do chart forem os da imagem. O manifesto de cada execução grava a versão em `nori_imagem`.
- **Atualização automática:** o workflow `imagem-nori.yml` compila, confere e publica quando os patches mudam na `main`. Um patch só entra na pasta `patches-v3` da `main` depois de validado. Uma versão publicada nunca é trocada: patch novo pede versão nova em `values-imagem.yaml` e em `Chart.yaml`.
- **Perfil de compilação:** `release`, e não `optimized`. As otimizações são as mesmas, sem a opção que prende o programa ao processador de quem compilou. Por isso, uma campanha usa uma forma só, do começo ao fim: imagem ou compilação no cluster.
- **Conflito de campo no `helm upgrade`:** se o ConfigMap `nori3-scripts` já foi aplicado com `kubectl`, acrescente `--force-conflicts`.

**Validação com o RIC real (2026-12-25):** braço `B3`, semente 19100, fora de qualquer comparação. As três execuções foram válidas, com 149 janelas decididas e todos os comandos confirmados.

| Cenário | Código da RDL | Comandos confirmados | O que mostrou |
| :-- | :-- | --: | :-- |
| `S6Ex12` | `3cb827fe` | 28 | satisfação de 0,751, contra 0,744 no NORI compilado no cluster, com a mesma semente |
| S9 | `0ca3338d` | 0 | o canal de satélite entrega tráfego até o fim, mas nenhuma xApp fez pedido: não houve conflito |
| S15 | `0ca3338d` | 23 | houve disputa e recusa por segurança, e a rede parou aos 8 s |

Descrição: uma execução por cenário. Elas mostram que a imagem funciona com o RIC, e não que as duas formas de compilar dão o mesmo resultado.

- **Tentativa perdida:** a primeira `S6Ex12` caiu por falta de assinaturas. O Subscription Manager do RIC tinha esgotado os 1.024 arquivos que pode abrir e reiniciou no meio da execução. Uma execução com 12 xApps o levou de 29 para 102 arquivos abertos.
- **S15, corrigido na RDL no mesmo dia:** o Safety Guard aceitou da `rogue` 5 dBm num satélite de 77 dBm, e a rede parou. Com a faixa de 57 a 77 dBm, a repetição entregou tráfego até o fim e recusou os 15 pedidos dela ([achado 116](07_certificacao_e_achados.md)).
- **Limite do S9 e do S15:** com a rede funcionando, o Traffic Steering e o Energy Saving não fizeram pedidos. Sem disputa entre xApps legítimas, eles ainda não servem para comparar braços.


### Opção 2 — Manual pelo Kubernetes, sem Helm

O manifesto [`deploy/kubernetes/nori3.yaml`](../deploy/kubernetes/nori3.yaml) traz o volume e o Deployment. O preparo e os patches entram por um ConfigMap, criado a partir dos arquivos do repositório:

```bash
kubectl create namespace ricsim
F=deploy/helm/nori-ns3/files
kubectl -n ricsim create configmap nori3-scripts \
  --from-file=$F/entrypoint.sh --from-file=$F/run.sh --from-file=$F/patches-v3
kubectl apply -f deploy/kubernetes/nori3.yaml
kubectl -n ricsim logs -f deploy/nori3
```

O volume usa a StorageClass `local-path`; em outro cluster, troque `storageClassName` no manifesto. Para mudar um patch, recrie o ConfigMap e reinicie o pod:

```bash
kubectl -n ricsim create configmap nori3-scripts \
  --from-file=$F/entrypoint.sh --from-file=$F/run.sh --from-file=$F/patches-v3 \
  --dry-run=client -o yaml | kubectl apply --server-side --force-conflicts -f -
kubectl -n ricsim rollout restart deploy/nori3
```

Não misture as opções 1 e 2 no mesmo namespace: os recursos têm os mesmos nomes.

### Opção 3 — Tudo à mão, no Ubuntu 24.04

São os passos que o pod executa ([`entrypoint.sh`](../deploy/helm/nori-ns3/files/entrypoint.sh)), na mesma ordem. Rode tudo no mesmo terminal, porque os passos usam as variáveis do primeiro bloco.

**1. Pastas e dependências**

```bash
export REPO=~/XApp-RDL-F1          # este repositório
export B=~/bancada-nori            # onde a bancada será montada
mkdir -p $B && cd $B
sudo apt-get update
sudo apt-get install -y build-essential cmake libsctp-dev autoconf automake libtool bison flex \
  libboost-all-dev git python3 libc6-dev sqlite3 libsqlite3-dev libeigen3-dev nlohmann-json3-dev \
  wget tcpdump lksctp-tools
```

**2. NORI original, na v3.00**

```bash
git clone https://github.com/lasseufpa/nori.git
git -C nori checkout 736914c3d40384016a68203815fda318e017af6c      # tag nori-v3.00
```

**3. Compilador ASN.1 (asn1c da Nokia)**

```bash
git clone https://github.com/nokia/asn1c.git
git -C asn1c checkout 8b8028a80aa8f5545dfcaa9d357150ac0c475f70
(cd asn1c && autoreconf -iv && ./configure && make -j2 && sudo make install && sudo ldconfig)
```

**4. Biblioteca E2 (e2sim) com o ASN.1 v3.01 do NORI**

```bash
git clone https://gerrit.o-ran-sc.org/r/sim/e2-interface
git -C e2-interface checkout da6f82f286cdbb38af1178f82f85877b12c2f85b
cd $B/e2-interface/e2sim/asn1c
rm -f *.c *.h Makefile.am.libasncodec asn_constant.h
mkdir -p asn/v03 && cp $B/nori/asn/v03/*.asn asn/v03/
OPC="-fcompound-names -fno-include-deps -findirect-choice -no-gen-OER -no-gen-example"
asn1c $OPC asn/v03/e2ap-{common,constant,container,epd,ied,pdu}-v03.01.asn
asn1c $OPC asn/v03/e2sm-v03.01.asn asn/v03/e2sm-kpm-v03.00.asn asn/v03/e2sm-rc-v03.01.asn

# Correção X.691/10.6 do CHOICE, executada a partir do Dockerfile do próprio NORI
bash -c "$(grep -m1 '^RUN python3 -c' $B/nori/Dockerfile | sed "s/^RUN //; s#/tmp/e2-interface#$B/e2-interface#g")"

cd $B/e2-interface/e2sim
python3 - <<'PY'
s = open("CMakeLists.txt").read()
s = s.replace("$<TARGET_OBJECTS:def_objects>", "$<TARGET_OBJECTS:asn1_objects>;$<TARGET_OBJECTS:def_objects>")
marca = "unset( DEV_PKG  CACHE )"
assert marca in s
s = s.replace(marca, "install(\n    FILES\n        src/messagerouting/e2ap_asn1c_codec.h\n"
              "    DESTINATION\n        ${install_inc}\n)\n" + marca, 1)
open("CMakeLists.txt", "w").write(s)
PY
mkdir -p build && cd build && cmake .. -DDEV_PKG=1 && make package -j2
sudo dpkg --install e2sim-dev_1.0.0_amd64.deb && sudo ldconfig
```

**5. ns-3.48 e 5G-LENA v5.1, com o NORI em `contrib/nori`**

```bash
cd $B
git clone https://gitlab.com/nsnam/ns-3-dev.git
git -C ns-3-dev checkout d2add90b452d600cfb4859baed8e9ea633519447            # ns-3.48
git clone https://gitlab.com/cttc-lena/nr.git ns-3-dev/contrib/nr
git -C ns-3-dev/contrib/nr checkout cedceadda17392c90587fb9400eb9b1f8c236713   # 5G-LENA v5.1
mkdir -p ns-3-dev/contrib/nori
git -C nori archive HEAD | tar -x -C ns-3-dev/contrib/nori
```

**6. Patches do projeto, na ordem do nome**

```bash
cd $B/ns-3-dev/contrib/nori
for p in $REPO/deploy/helm/nori-ns3/files/patches-v3/*.patch; do
  echo "== $(basename $p)"
  patch -p1 --dry-run -s -f < $p && patch -p1 -s -f --no-backup-if-mismatch < $p || { echo "não se aplica: $p"; break; }
done
```

Os patches 0001 e 0004 não estão na pasta: foram desativados porque a v3.00 já traz o que eles faziam (tabela da seção anterior).

**7. Compilação**

```bash
cd $B/ns-3-dev
./ns3 configure -d optimized --enable-examples
./ns3 build -j2            # com mais memória, use mais processos (cerca de 1,7 GB por processo)
```

**8. Conferência, sem o RIC**

```bash
./ns3 run --no-build "nori-nli --arquivo=$REPO/simulations/nori/cenarios/S0.json --validar=true"
./ns3 run --no-build "nori-nli --arquivo=$REPO/simulations/nori/cenarios/S0.json --e2=false" --cwd /tmp
```

**9. Execução com o Near-RT RIC**

Fora do cluster, o E2Term atende na porta SCTP 32222 do nó (NodePort). Cada gNB usa a porta local 38470 mais o número da célula; confira antes se nenhuma outra simulação está usando essas portas (`ss -Sap`).

```bash
IP_DO_NO=$(kubectl get nodes -o jsonpath='{.items[0].status.addresses[?(@.type=="InternalIP")].address}')
./ns3 run --no-build "nori-nli --arquivo=$REPO/simulations/nori/cenarios/S0.json --ricIp=$IP_DO_NO --ricPorta=32222 --execucao=1"
```

### Rodar um cenário na bancada em pod (opções 1 e 2)

```bash
kubectl -n ricsim exec deploy/nori3 -- mkdir -p /workspace/cenarios
POD=$(kubectl -n ricsim get pod -l app.kubernetes.io/name=nori3 -o name | cut -d/ -f2)
for f in simulations/nori/cenarios/*.json; do kubectl -n ricsim cp "$f" "$POD:/workspace/cenarios/$(basename "$f")"; done
kubectl -n ricsim exec -it deploy/nori3 -- bash /scripts/run.sh nori-nli nori3_S0_seed1 --seed 1 -- \
  --arquivo=/workspace/cenarios/S0.json
```

As evidências (manifesto, log, PCAP da E2 e saídas da simulação) ficam em `/workspace/runs/<execução>`. Com `janelaDecisao` maior que zero no arquivo, a simulação só avança quando a RDL responde; para testar sem a RDL, acrescente `--janela=0`.

### Decisão da RDL a cada janela

Com o patch 0007, a simulação para no fim de cada janela e espera a RDL. A `kpm-probe` (a xApp em que a RDL roda) responde no modo `window`:

1. junta o KPM de todos os gNBs com o mesmo instante simulado;
2. com xApps reais, espera cada uma avisar que terminou a janela;
3. decide com o mesmo código da malha nativa ([`window_decision.py`](../src/closed_loop/window_decision.py));
4. envia os controles e, por último, o fim de decisão de cada gNB, que libera a simulação.

Se a decisão falhar, o fim de decisão não é enviado: a simulação encerra pelo tempo-limite e a execução é inválida (evento `window_error`).

**Ordem de chegada.** As propostas da janela são decididas na ordem em que o RMR as entregou, gravada em `arrival`. É ela que define o `B1`, a ordem de aplicação do `B0` e os empates do `B2` (achado 107). Como a simulação fica parada enquanto as xApps respondem, essa ordem pode variar entre repetições.

**Valor sem mensagem E2.** Um valor aceito pelo braço que o modelo de serviço não representa, como cota de 150 %, não é enviado e não invalida a execução. Fica em `not_actuated`, com `code: NOT_ENCODABLE` (achado 108).

```bash
bash scripts/deploy_kpm_probe.sh -f deploy/helm/xapp-kpm-probe/values-window.yaml
# antes de iniciar cada simulação: cenário, braço e nome da execução
kubectl -n ricxapp exec deploy/kpm-probe -- sh -c 'echo S0 > /data/rdl_scenario; echo B3 > /data/rdl_baseline; echo nori3_S0_B3_seed1 > /data/rdl_run_id'
```

| Escolha | Como |
| :-- | :-- |
| Braço | `B0`, `B1`, `B2`, `B3`, `B3I`, `B3C`, `B3K`, `B3T`, `B3R`, `B3TR`, `B3F`, `N12`, `N12G`, `N12R`, `N12RM`, `N12M` ou `N12X` em `/data/rdl_baseline`. Sem o arquivo, vale `B3F`, a RDL-N1 em uso desde 2026-12-24; o `B3` guarda o termo de SLA original, para repetir as campanhas publicadas. Os seis últimos exigem `RDL_LEVEL=N12` e `-f values-rdl-pods.yaml` antes do `values-window.yaml`. |
| Janela do S8 (1 s) | `--set kpm.reportingPeriodMs=1000 --set kpm.granularityPeriodMs=1000`. O período do KPM tem de ser igual à janela do cenário. |
| Propostas do catálogo | `rc.window.proposals: catalog` (padrão). |
| Propostas das xApps reais | `rc.window.proposals: xapps` e `rc.window.xapps` com o `xapp_id` de cada uma; no chart `xapps-proponentes`, `windowMarks: true` e os mesmos períodos do KPM. No NORI, `--assinaturas` igual ao número de xApps que assinam o KPM, contando a `kpm-probe`. |

**KPM para a RDL-N2.** Antes de cada decisão, o KPM da janela é convertido para o formato da malha nativa (`NativeKpm`, em [`ric_xapps.py`](../src/closed_loop/ric_xapps.py)) e entregue ao raciocínio. É o que as políticas das famílias B, C, D, E e M observam. Três diferenças para a malha nativa: a vazão é a da E2 sem os 30 bytes de cabeçalho por pacote; o atraso é o do RLC, menor que o fim a fim (achado 91); e o UE que sai de todas as células aparece como desconectado.

**Regra fixa no lugar do modelo (`N12R`).** Igual ao N12, com o mesmo roteador e o mesmo KPM, mas na disputa de teto de PRB decide uma regra fixa da Fase 2, sem aprendizado. Mede quanto do ganho da RDL-N2 vem da informação e quanto do modelo ([pré-registro 15](preregistros/15_s8_tres_bracos.md)). Exige um pacote da Fase 2 com a regra; sem ela, a execução não começa.

**Regra com medidas (`N12RM`).** A mesma regra, mais as vazões já medidas com outros tetos ([pré-registro 16](preregistros/16_s8_regra_com_medidas.md)). É também o que o `N12` usa desde 2026-12-17, porque é o valor padrão de `rdl.familiaA` no Helm. Os braços `N12R`, `N12RM` e `N12M` fixam a escolha e não mudam com a implantação.

**Comparação da RDL-N1 com `B0` a `B2`.** Definida no [pré-registro 17](preregistros/17_rdl_n1_b0_b3_ric_real.md). A análise é `python scripts/closed_loop/comparar_n1_bracos.py --json saida.json <execuções>`.

**Coleta para o treino (`N12X`).** Igual ao N12, mas a RDL-N2 sorteia uma ação admissível com ε = 0,5 nas famílias B, C, D, E e M e registra a probabilidade. Se um lado já está em vigor, como a margem A3 aplicada antes, o sorteio é só entre deixar passar e segurar o lado novo, 50% cada (docs/07 §12 da Fase 2, ramo `feat/n12x-sorteio-em-vigor`). A semente do sorteio é a da simulação, lida do nome da execução. O `run_nori3.sh` recusa a coleta se o commit da Fase 2 no pod não estiver num ramo remoto. O N12X nunca entra em comparação de braços.

A parte 3 da coleta busca as famílias que o S6E quase não traz: C (S2), D (S6Ex04) e M (S5), com até 25 decisões com probabilidade em cada uma e sementes de 9961 a 9984. Roda em duas filas, com a imagem pronta do NORI e a mesma Fase 2 das partes 1 e 2 (`a9498f50`, por isso `rdl.familiaA=modelo`). As partes 1 e 2 rodaram com o NORI compilado no cluster.

**Resultado da parte 3 (2026-12-26).** 32 execuções válidas: 12 do S2 e 20 do S6E com 4 xApps. A família C fechou com 37 decisões e a D com 23, somadas as partes 1 e 2. O autor encerrou a coleta antes do S5, então a M não foi coletada. Uma execução foi repetida porque o EnergySaver chegou atrasado na partida, e duas foram interrompidas no encerramento; nenhuma das três entra no treino. As 43 execuções das três partes estão no ramo `feat/coleta-n12x-parte3`, e o treino está em docs/07 §13 da Fase 2, ramo `feat/n2-melhorias`.

```bash
bash scripts/fila_nori3.sh nori 2          # a fila 2 com o mesmo NORI da fila 1
bash scripts/coleta_n12x.sh validar       # S2, uma execução por fila, fora do treino
bash scripts/coleta_n12x.sh coletar       # rodar de novo retoma de onde parou
```

**Registro por janela.** Ao fim de cada execução, `registro_nori3.py` grava `raw/closed_loop_log.jsonl` no formato da malha nativa, que o extrator da Fase 2 (`extrair_transicoes.py`) lê sem mudança. Ele também serve para execuções já gravadas:

```bash
python scripts/closed_loop/registro_nori3.py experiments/runs/<execução>
```

Cada execução começa com um decisor novo e um espaço próprio no SDL. Os eventos `window_decision`, `control_request` e `decision_end` registram o que foi decidido e enviado em cada janela.

> **Estado em 2026-12-15:** conferido fora do cluster com dados gravados. As propostas de uma execução nativa do S5 (B3) dão as mesmas decisões em todas as janelas; as do catálogo dão as mesmas decisões em S0–S8 (B1, B2, B3 e B3C); e as Indications capturadas numa execução do S8 geram os controles e os fins de decisão na ordem certa. Ainda não rodou com o NORI v3.00 conectado ao RIC. N12 e N12G também não foram exercitados neste modo. O Traffic Steering original e o AD/QP não enviam o aviso de fim de janela.

**S8 com disputa de PRB.** Com as duas xApps de origem (`qslice` e `embb_throughput`), o S8 do NORI v3.00 não gera disputa: o atraso da URLLC fica perto de 3,6 ms, e a `qslice` só propõe acima de 10 ms. Por isso o `closed_loop.json` acrescenta a `isac_radar` e a `ranslicer` ao papel do S8. Em 2026-12-16, as dez execuções do [pré-registro 14](preregistros/14_s8_mappo_familia_a.md) rodaram assim no RIC real, com 8 disputas cada. A análise é:

```bash
python scripts/closed_loop/comparar_s8.py --linha-do-tempo experiments/runs/<execução> ...
```

As seções seguintes descrevem a bancada anterior (NORI `8a30867`, ns-3.42) e valem como histórico.

## 1. Veredito

| Pergunta | Resposta curta |
| :-- | :-- |
| O NORI atual cobre S0–S15? | **Não por inteiro.** O programa em uso (`nori-rc-slicing-flowmon`, 1 gNB, 2 UEs) só serve o S8 em malha fechada e a cadeia E2 de S0–S8 com propostas do catálogo. O exemplo multicélula do patch 0003 (`nori-rdl-multicell`) tem os controles de todos os cenários, mas nunca rodou pelo RIC, e o KPM não traz as medidas de que várias xApps dependem (atraso, RSRP e vizinhas, energia). |
| É compatível com o O-RAN SC? | **No transporte, sim; nos modelos de serviço, em parte.** E2AP v03.01 com o E2Term do Release J funciona (certificado, tshark de acordo). O E2SM-KPM v03.00 usa nomes 3GPP e estilos padrão, mas faltam medidas e há uma medida própria. O E2SM-RC tem dois desvios que impedem uma xApp do O-RAN SC de controlar o NORI sem adaptação (§4.3). |
| As métricas de operação das xApps seguem o O-RAN SC? | **Não.** A bancada mede a cadeia pelo PCAP e pelos eventos (melhor que o O-RAN SC para auditoria), mas não expõe as métricas do xApp framework (Prometheus em `/ric/v1/metrics`), e a kpm-probe nem carrega o `prometheus_client`. |
| E os rApps? | A1 pelo A1-PMS v2 do O-RAN SC: **conforme**. Dados: **fora do padrão** (leem a RDL por REST, sem O1/VES nem DME/R1) e o GreenRAN está implantado **sem fonte de KPI**, então o modo "SLA em risco" nunca é ativado. |

## 2. O que o NORI entrega hoje

### 2.1 E2SM-KPM v03.00 (OID `1.3.6.1.4.1.53148.1.3.2.2`, o mesmo do O-RAN SC)

- **Gatilho:** estilo 1, periódico (`E2Periodicity`, 1 s na bancada).
- **Estilo 1, formato 1 (nó):** `DRB.PdcpSduVolumeDL`, `RRU.PrbUsedDl`, `RRU.PrbAvailDl/Ul`, `TB.TotNbrDlInitial` (+ Qpsk, 16Qam, 64Qam), `TB.ErrTotalNbrDl.1`, `QosFlow.PdcpPduVolumeDL_Filter`, `DRB.MeanActiveUeDl`, `RRC.ConnMean`, `CARR.PDSCHMCSDist.Bin1–6`, `L1M.RS-SINR.Bin34–127`, `DRB.BufferSize.Qos`.
- **Estilo 4, formato 3 (por UE):** `DRB.UEThpDl` (corrigido pelo patch 0002: antes saía sempre 0), `QosFlow.PdcpPduVolumeDL_Filter`, `TB.*`, `RRU.PrbUsedDl`, `CARR.PDSCHMCSDist.*`, `L1M.RS-SINR.Bin*`, `DRB.BufferSize.Qos`, `DRB.NetworkSlicing.SST`, `HO.SrcCellQual.RS-SINR`, `DRB.EstabSucc.5QI`.

Problemas no KPM:

| Problema | Onde | Efeito |
| :-- | :-- | :-- |
| sem atraso (`DRB.RlcSduDelayDl`, `DRB.PdcpSduDelayDl`, `DRB.AirIfDelayDl`) | não implementado | xSlice, qSlice e RANSlicer não disparam pela regra de atraso; URLLC sem medida de SLA |
| sem RSRP/RSRQ da servidora e das vizinhas (`RF.serving.*`, medidas L3 de vizinhança) | só `HO.SrcCellQual.RS-SINR`, da servidora, em índice 3GPP | Load Balancer, Traffic Steering (próprio e o do O-RAN SC via QP), MRO, CCO e o AD/QP originais ficam sem entrada |
| `RRU.PrbAvailDl/Ul` fixo em 139 (`// TODO: make configurable`) | `E2-interface.cc` | errado para 10 e 50 MHz (S12, S14) e numerologias diferentes: carga e cota mal calculadas |
| `DRB.BufferSize.Qos` por UE sempre 0 (`// TODO: implement RLC buffer`) | `E2-interface.cc` | sem indicador de fila por UE |
| sem energia (`PEE.AvgPower`, `PEE.Energy`) | não implementado | EnergySaver e rApp GreenRAN sem consumo medido |
| fatia por medida própria `DRB.NetworkSlicing.SST` | `kpm-function-description.cc` | não é 3GPP TS 28.552; o KPM v3 prevê rótulo `sNSSAI` na medida (`RRU.PrbUsedDl.SNSSAI`, `DRB.UEThpDl.SNSSAI`) |
| sem posição do UE | — | o AD original usa x, y |
| só gatilho periódico | estilo 1 | sem relatórios por evento ou condição (estilos 2, 3 e 5) |

### 2.2 E2SM-RC v03.01 (OID `1.3.6.1.4.1.53148.1.3.2.3`)

| Controle | Estilo e ação anunciados | Situação |
| :-- | :-- | :-- |
| Cota de PRB por fatia | estilo **1** ("Radio Bearer Control"), ação 6 "Slice-level PRB quota" | **desvio:** na especificação E2SM-RC a ação 6 "Slice-level PRB quota" pertence ao estilo **2** ("Radio Resource Allocation Control") |
| Handover | estilo 3, ação 1 "Handover Control" | conforme |
| Offset A3 | estilo 3, ação 65001 | extensão própria |
| Peso do escalonador | estilo 2, ação 65002 | extensão própria |

**Desvio principal:** o NORI escolhe o tipo de controle pelo `ricRequestorID` (`RAN_SLICING = 1003`, `RDL_HANDOVER = 1004`, `RDL_A3_OFFSET = 1005`, `RDL_SCHEDULER_WEIGHT = 1006`, além dos 1001 e 1002 herdados) e só depois confere o estilo e a ação do cabeçalho E2SM-RC. Pela O-RAN, o `ricRequestorID` identifica quem pede, e o tipo de controle vem do estilo e da ação. Uma xApp do O-RAN SC que mande "estilo 2, ação 6" com outro requestor não tem a cota aplicada.

Além disso, a cota de PRB (`--scheduler=rl`) e o peso do escalonador (`--scheduler=pf`) exigem escalonadores diferentes e não convivem na mesma execução.

### 2.3 E2SM-CCC (JSON, OID `1.3.6.1.4.1.53148.1.6.2.4`)

- **Controles:** potência (`O-NrCellDu`) e estado administrativo (LOCKED/UNLOCKED). O "desligamento" é emulado com a potência a −30 dBm, porque o 5G-LENA não desliga a célula.
- **Desvio:** a indicação reporta sempre `operationalState: ENABLED` e `cellState: ACTIVE`, mesmo com a célula em LOCKED. Um consumidor que leia o estado pelo CCC não vê a célula dormindo.

### 2.4 Topologia

- **Programa em uso:** 1 gNB, 2 UEs (eMBB e URLLC), sem mobilidade, só a cota de PRB atuável.
- **`nori-rdl-multicell` (patch 0003):** porte do `scenario_rdl_multicell` do ns-3.48 para o ns-3.42 com os mesmos argumentos do catálogo (`--gnbs`, `--ueGroups` com mobilidade, `--channel`, `--bandwidth`, `--txPowerDbm`, `--scheduler`, `--handoverAlgo`). Cada gNB vira um nó E2. **Compilado, nunca executado pelo RIC.**

## 3. Cenários S0–S15 × NORI

> Tabela de 2026-12-03, do NORI anterior. Para S9 a S15, vale a [situação atual](#o-que-sustenta-s9-a-s15-no-ric-real).

Legenda: **pronto** = roda hoje pelo RIC com a cadeia validada; **multicélula** = os controles existem no `nori-rdl-multicell`, falta portar e validar; **bloqueado** = falta medida no KPM ou recurso no NORI para o cenário ter sentido em malha fechada.

| Cenário | Requisitos (catálogo) | Controles | Situação no NORI | O que falta |
| :-- | :-- | :-- | :-- | :-- |
| S0 | 2 gNBs, 30 UEs; PRB + potência em células diferentes | PRB, TX_POWER | catálogo: **pronto** (5/5, 1 gNB); topologia real: multicélula | descrever a topologia nos argumentos do multicélula |
| S1 | 1 gNB, 20 UEs; conflito direto de PRB | PRB | **pronto** (catálogo 5/5) | malha fechada: o gatilho de atraso da xSlice exige `DRB.RlcSduDelayDl` |
| S2 | macro + small cell; reserva de PRB × handover | PRB, HANDOVER | catálogo: decisão completa, só a cota chega; handover: multicélula | atraso (xSlice) e RSRP de vizinhas (TS) para a malha fechada |
| S3 | 2 gNBs, 50 MHz; potência × potência | TX_POWER (CCC) | catálogo: decidido, **não atuável** no programa atual | multicélula com CCC; `PrbAvail` correto a 50 MHz |
| S4 | 2 gNBs, 40 UEs; handover para célula em economia | HANDOVER, TX_POWER | multicélula | RSRP de vizinhas (TS); estado CCC real |
| S5 | 2 gNBs, 24 UEs; ping-pong TS × LB | HANDOVER | multicélula; **bloqueado** em malha fechada | RSRP de vizinhas (o LB decide pela diferença de RSRP) |
| S6 | 4 gNBs; 8 propostas de 5 xApps | PRB, TX_POWER | catálogo: **pronto** (5/5, só PRB); completo: multicélula | RSRP e SINR em dB para LB e Beamformer |
| S7 | xApp rogue fora dos limites | PRB, TX_POWER | **pronto** (Safety Guard: 10/10 recusadas) | nada para a barreira; potência atuável só no multicélula |
| S8 | NORI, 300 Mb/s, teto eMBB × URLLC | PRB | **pronto** (catálogo 5/5 e malha fechada 12/12) | atraso para a xSlice e o qSlice protegerem a URLLC pelo SLA |
| S9 | NTN rural, LEO a 600 km; estado de célula + handover | CELL_STATE, HANDOVER | multicélula, **a verificar** | canal NTN-Rural no ns-3.42/5G-LENA do NORI (não testado); estado CCC real; RSRP |
| S10 | gNB em UAV a 100 m; potência + handover | TX_POWER, HANDOVER | multicélula | RSRP de vizinhas |
| S11 | V2X a 120 km/h; ping-pong | HANDOVER (A3/MRO) | multicélula | RSRP de vizinhas; estatísticas de handover para o MRO (`HO.ExeAtt`, `HO.ExeSucc`, falhas) |
| S12 | fábrica IIoT, InH, 10 MHz; PRB direto | PRB | multicélula; **bloqueado** pela medida | `PrbAvail` fixo em 139 (errado a 10 MHz); atraso para a xSlice |
| S13 | desastre: gNB falha + handover + economia | CELL_STATE, HANDOVER | multicélula | estado CCC real; RSRP |
| S14 | ISAC, UMi, 50 MHz; PRB direto | PRB | multicélula; **bloqueado** pela medida | `PrbAvail` correto a 50 MHz |
| S15 | NTN com xApp rogue (handover para célula inexistente, 90 dBm) | HANDOVER, PRB, TX_POWER | multicélula, **a verificar** (NTN) | canal NTN; a barreira já recusa o destino inexistente e a potência |

**Resumo:** prontos pelo RIC hoje: S1, S7 e S8 por inteiro; S0, S2, S6 com a cota de PRB (catálogo). Com o multicélula e as correções de medida, todos têm os controles necessários. O que trava a malha fechada na maioria é o KPM, não o RC.

## 4. Compatibilidade com o O-RAN SC

### 4.1 E2AP

Conforme. E2 Setup, subscrição pelo SubMgr, Indication, RIC Control, ACK e Failure pelo E2Term do Release J. Na campanha: 1026–1034 mensagens por execução com o tshark de acordo em todas; 258 Controls e 258 ACKs, todos pela subscrição da própria xApp, depois da correção do `ricInstanceID` e do patch do RtMgr.

### 4.2 E2SM-KPM

OID, estilos 1 e 4, formatos 1 e 3 e nomes 3GPP: compatíveis com o KPIMON-go e com as xApps do O-RAN SC no transporte. Para o conteúdo, faltam as medidas de §2.1. O conjunto que AD, QP e TS do O-RAN SC esperam (o do conjunto de dados Viavi: `RF.serving.RSRP/RSRQ/RSSINR`, vizinhas, posição) não existe no NORI. Por isso a bancada emula o AD e o QP no adaptador (docs/08, decisão D3).

### 4.3 E2SM-RC

- **Cota de PRB no estilo 1, ação 6:** deve ir para o estilo 2, ação 6, mantendo o estilo 1 como compatibilidade enquanto a RDL migra.
- **Despacho pelo `ricRequestorID`:** deve passar a usar estilo e ação, com o requestor só para correlação. É o que permite a uma xApp do O-RAN SC, ou à RC xApp (`ric-app-rc`, que manda o handover em estilo 3, ação 1), controlar o NORI.
- **Ações 65001 e 65002:** extensões legítimas, mas proprietárias. Para interoperar, o offset A3 cabe na ação de parâmetros de mobilidade do estilo 3, e o peso do escalonador num parâmetro do estilo 2, se houver equivalente na versão do E2SM-RC usada.
- **RAN Function Description:** já lista os estilos 1, 2 e 3 com as ações. Uma xApp que leia a descrição no E2 Setup acha o que existe.

### 4.4 E2SM-CCC

Formato JSON e objeto `O-NrCellDu` alinhados. O estado reportado precisa refletir o LOCKED, e o desligamento real (ou um estado "sleep" explícito) precisa ser distinguido da potência baixa.

## 5. Métricas de operação das xApps

| Métrica | O-RAN SC | Bancada |
| :-- | :-- | :-- |
| Contadores da xApp (mensagens RMR, erros, decisões) | xApp framework exporta Prometheus em `/ric/v1/metrics`, coletado pela plataforma | **ausente**: a kpm-probe registra "prometheus_client indisponível"; os eventos ficam em JSONL |
| Saúde e prontidão | `/ric/v1/health/alive` e `/ready` | presente na kpm-probe |
| Sucesso do RIC Control | contagem de ACK/Failure | medido por Control, correlacionado (258/258 ACK, 0 Failure) |
| Latência Control → ACK | não padronizada | medida: mediana 1,73 ms |
| Percepção → ação na RAN | não padronizada | medida no PCAP: mediana 8,6 ms |
| Tempo de decisão | não padronizado | medido: mediana 0,93 ms |
| Efeito na RAN | não padronizado | regras v5/v6 e leitura por Control |

A bancada mede mais e melhor que o O-RAN SC para auditoria da cadeia, mas não expõe as métricas no formato que a plataforma do O-RAN SC coleta (Prometheus/VES). Para interoperar com ferramentas do SMO, a kpm-probe, as proponentes e a RDL devem exportar os contadores do xApp framework e as métricas próprias em Prometheus.

## 6. rApps

| Item | O-RAN SC | Bancada | Situação |
| :-- | :-- | :-- | :-- |
| Políticas | A1-PMS (`/a1-policy/v2`) → A1 Mediator → xApp | igual | **conforme** |
| Dados de entrada | O1 (PM/VES) e DME/ICS (R1) | REST da RDL (`/governance`, `/kg`) e, no GreenRAN, um `--kpi-url` ou `--kpi-file` | **fora do padrão** |
| Fonte de KPI do GreenRAN | — | **nenhuma configurada** (os charts e scripts não passam `--kpi-url`) | o modo "SLA em risco" (SLA 0,75, que protegeria a URLLC no S8) nunca é ativado |
| Resiliência | — | sem tratamento do 503: caem em CrashLoopBackOff no modo catálogo | corrigir |
| Ciclo de vida | rApp Manager | Deployments do Helm | aceitável para a bancada |

## 7. Plano de atualização priorizado

| Prioridade | Mudança | Onde | Desbloqueia |
| :-- | :-- | :-- | :-- |
| P0 | KPM: atraso por UE e por fatia (`DRB.RlcSduDelayDl`, ou `DRB.PdcpSduDelayDl`) a partir do RLC/PDCP do 5G-LENA | patch 0005 no NORI | malha fechada de S1, S2, S8 e S12 (xSlice, qSlice, RANSlicer) |
| P0 | KPM: RSRP/RSRQ/SINR da servidora e das vizinhas por UE (medidas L3 que o 5G-LENA já calcula para o handover) | patch 0005 | TS, LB, MRO, CCO, AD/QP originais; S2, S4, S5, S9–S11, S13 |
| P0 | `RRU.PrbAvail*` pelo número real de RBs da portadora | patch 0005 | S12, S14 e qualquer largura diferente de 20 MHz |
| P0 | Fonte de KPI do rApp GreenRAN (`--kpi-url` apontando para um resumo do KPM) | chart dos rApps | modo "SLA em risco" e proteção da URLLC pela política |
| P1 | RC: despacho por estilo e ação; cota de PRB no estilo 2, ação 6 | patch 0006 no NORI + codec da RDL | interoperar com xApps e RC xApp do O-RAN SC |
| P1 | CCC: estado reportado real (LOCKED/sono) | patch 0006 | S9, S13, G2; leitura de estado por rApps |
| P1 | Rodar o `nori-rdl-multicell` pelo RIC (script de execução, várias subscrições, `bancada_ordem`) e portar S0–S7 para os argumentos dele | scripts + catálogo | malha fechada em S0–S15 |
| P1 | rApps tolerantes a 503; governança exposta também no modo catálogo | rApps + kpm-probe | campanhas em catálogo sem rApps caídos |
| P2 | Métricas Prometheus nas xApps (`prometheus_client` na kpm-probe e proponentes) | charts | coleta pela plataforma do O-RAN SC |
| P2 | Energia (`PEE.AvgPower`) pelo modelo de consumo; fatia por rótulo `sNSSAI` no lugar de `DRB.NetworkSlicing.SST` | patch 0005 | EnergySaver e conformidade 3GPP |
| P2 | Verificar o canal NTN-Rural no ns-3.42/5G-LENA do NORI | teste curto | S9, S15 |
| P2 | Medidas de handover (`HO.ExeAtt`, `HO.ExeSucc`, falhas) | patch 0005 | MRO (S11) |

Cada patch novo entra no chart `nori-ns3`, com o sha256 no `versions.lock`, e é detectado pelo entrypoint (achado 82). O R6 do certificador recusa patch fora do lock.

---

## Parte A — Relatório técnico dos patches do NORI (ns-3.42 + 5G-LENA + e2sim)

Base: NORI `8a30867` (ns-3.42, 5G-LENA, e2sim). Os patches ficam em [`deploy/helm/nori-ns3/files/patches`](../deploy/helm/nori-ns3/files/patches), com o sha256 em [`reproducibility/versions.lock`](../reproducibility/versions.lock) (`nori_patches`). O entrypoint do chart os aplica em ordem, com detecção cumulativa; um patch fora do lock reprova a regra R6. Cada número abaixo vem de uma execução identificada, decodificada do PCAP da interface E2.

| Patch | Assunto | Estado |
|---|---|---|
| 0001 `rc-control-ack` | RICcontrolAcknowledge para o Control E2SM-RC de cotas de PRB | aplicado |
| 0002 `rdl-controles-e2` | handover, A3, peso do escalonador (RC) e estado/potência da célula (CCC), com ACK ou Failure | aplicado |
| 0003 `rdl-cenarios-multicelula` | exemplo `nori-rdl-multicell` (um nó E2 por gNB) | aplicado |
| 0004 `rdl-control-no-tempo-simulado` | trabalho da thread do E2 executado no tempo simulado (achado 73) | aplicado |
| 0005 `rdl-medidas-kpm` | medidas do KPM para as xApps em malha fechada (este documento, §A.5) | validado na área de desenvolvimento (9707, §A.5.5); S8 oficial depende do `helm upgrade` do chart |

---

### A.5 Patch 0005 — medidas do KPM para as xApps em malha fechada

#### A.5.1 Problema

O KPM do NORI não sustentava as xApps em malha fechada: não reportava atraso por UE, RSRP, RSRQ nem potência; a fila por UE saía fixa em 0; e o número de PRBs estava fixo em 139, sem relação com a BWP.

#### A.5.2 Linha de base: primeira versão do 0005 (execução `nori_S8_B3_p5_seed9701`)

S8 em malha fechada, 40 s simulados, 2 UEs, 300 Mb/s por UE, 960 Indications decodificadas sem falha. Três medidas saíram impossíveis ou sem informação: RSRP de −247 dBm, atraso constante de 1,56 ms e fila de centenas de MB. A vazão saiu cerca de 12 vezes menor que a do FlowMonitor. Já `RRU.PrbAvailDl` deu 266: o valor fixo antigo (139) subestimava a portadora em 48 %.

#### A.5.3 Diagnóstico (lido no código do 5G-LENA, `contrib/nr/model`)

##### A.5.3.1 RSRP de −247 dBm

O trace `ReportUeMeasurements` usa a PSD do PSS de controle, que não passa pelo modelo de propagação do canal; o RSRQ dele é sempre 0. **Decisão:** calcular pela definição do 3GPP TS 38.215, com o modelo de propagação do próprio canal:

- RSRP da célula *c* (dBm por RE) = P_tx,c − 10·log10(12·N_RB,c) − L(c, UE);
- RSSI = Σ_c P_RE,c · 12 · N_RB (carga plena) + ruído k·T·Δf·12·N_RB·NF_UE;
- RSRQ = N_RB · RSRP_servidora / RSSI (dB).

**Descartados:** corrigir o PHY do UE (os patches só tocam `contrib/nori`) e derivar o RSRP da SINR L3 (que já inclui interferência). **Limitação:** o RSRP calculado não inclui o ganho de feixe nem o desvanecimento rápido; equivale a um RSRP filtrado em L3.

##### A.5.3.2 Atraso constante de 1,56 ms

No RLC UM, o carimbo de tempo é posto ao montar a PDU para o MAC, e não na chegada do SDU. O trace mede só MAC, HARQ e ar, sem a espera na fila, que é a parte que muda com a carga e com as cotas.

##### A.5.3.3 "Backlog" de centenas de MB

O RLC UM tem `MaxTxBufferSize` = 10 KB e descarta quase tudo o que excede. A estimativa "enviado pelo PDCP − recebido pelo RLC do UE" somava os descartes como se fossem fila.

##### A.5.3.4 Vazão do KPM 12 vezes menor que a do FlowMonitor

No patch 0002, a vazão por UE era o volume desde o último relatório dividido pela periodicidade nominal (1 s). Com 12 subscrições ativas, cada relatório cobria cerca de 1/12 s. **Correção:** dividir pela duração real da janela.

**Implicação:** decisões que usaram `DRB.UEThpDl` absoluto do NORI com várias xApps assinando viram uma vazão subestimada na proporção do número de subscrições. Razões entre fatias ou UEs não foram afetadas.

**Observação (5G-LENA):** com `m_enablePdcpDiscarding` ligado, o `TxDrop` dispara, mas o pacote continua armazenado. Esse modo não é usado no projeto.

#### A.5.4 Método adotado na segunda versão do 0005

A fila de transmissão do RLC de cada DRB é reconstruída pelos traces, sem mexer em `contrib/nr`:

| Evento | Trace | Efeito na fila *Q* |
|---|---|---|
| SDU entra no RLC | `TxPDU` do `NrPdcp` do DRB | Q += tamanho |
| SDU descartado (buffer cheio) | `TxDrop` do `NrRlc` | Q −= tamanho |
| PDU sai para o MAC | `TxPDU` do `NrRlc` | Q −= (tamanho − 2 bytes de cabeçalho estimados), com Q limitado a [0, MaxTxBufferSize] |

- **`DRB.BufferSize.Qos`:** Q no instante do relatório (bytes), por UE; no nó, a soma.
- **`DRB.RlcSduDelayDl`** (0,1 ms): espera na fila pela lei de Little (W_q = ΔÁrea / ΔBytes servidos) mais o atraso médio da PDU.
- **`DRB.RlcPacketDropRateDl` (%):** SDUs descartados ÷ SDUs que chegaram na janela.

O erro da estimativa fica abaixo de 0,2 % para PDUs de 1 KB. Em RLC AM a fila fica subestimada; as execuções do projeto usam UM.

#### A.5.5 Resultados da segunda versão

Duas execuções da S8 em malha fechada pelo RIC real (Release J), na configuração da §A.5.2: **`nori_S8_B3_p5f_seed9706`** (vazão ainda pelo PDCP) e **`nori_S8_B3_p5g_seed9707`** (versão final, com a vazão entregue pelo RLC do UE; sha256 `d754d9c988ec…`). As 958 Indications de cada uma foram decodificadas sem falha. Na 9707, a cadeia E2 saiu completa, com o tshark de acordo em 1052 mensagens e o ACK em 6,5 ms.

Medianas por UE:

<table>
<thead>
<tr><th rowspan="2">Medida</th><th colspan="2">9701 (1ª versão)</th><th colspan="2">9706</th><th colspan="2">9707 (final)</th><th rowspan="2">Referência independente</th></tr>
<tr><th>UE1</th><th>UE2</th><th>UE1</th><th>UE2</th><th>UE1</th><th>UE2</th></tr>
</thead>
<tbody>
<tr><td><code>RF.serving.RSRP</code> (dBm)</td><td colspan="2" align="center">−247</td><td align="right">−100,47</td><td align="right">−111,03</td><td align="right">−102,95</td><td align="right">−107,55</td><td>UMi-LOS (TR 38.901) sem ganho de feixe: ≈ −102 (20 m) e −108 dBm (40 m)</td></tr>
<tr><td><code>RF.serving.RSRQ</code> (dB)</td><td colspan="2" align="center">0</td><td align="right">−10,81</td><td align="right">−11,00</td><td align="right">−10,82</td><td align="right">−10,88</td><td>carga plena: 10·log10(1/12) ≈ −10,79 dB</td></tr>
<tr><td><code>RF.serving.RSSINR</code> (L3, dB)</td><td align="right">51,7</td><td align="right">37,0</td><td align="right">49,36</td><td align="right">36,68</td><td align="right">44,64</td><td align="right">39,94</td><td>SINR do 5G-LENA, com ganho dos arranjos</td></tr>
<tr><td><code>DRB.BufferSize.Qos</code> (fila do RLC)</td><td colspan="2" align="center">centenas de MB</td><td colspan="2" align="center">9486 B (máx. 10 034)</td><td colspan="2" align="center">9486 B (máx. 9780)</td><td><code>MaxTxBufferSize</code> = 10 KB</td></tr>
<tr><td><code>DRB.RlcSduDelayDl</code> (×0,1 ms)</td><td colspan="2" align="center">15,6 (constante)</td><td colspan="2" align="center">19,4</td><td colspan="2" align="center">19,4 (1,94 ms)</td><td>espera na fila (Little) + atraso de ar</td></tr>
<tr><td><code>DRB.RlcPacketDropRateDl</code></td><td colspan="2" align="center">—</td><td colspan="2" align="center">50,85 %</td><td colspan="2" align="center">50,85 %</td><td>perda da FlowMonitor: 50,85 %</td></tr>
<tr><td><code>DRB.UEThpDl</code></td><td colspan="2" align="center">12× menor que a FlowMonitor</td><td colspan="2" align="center">308,8 Mb/s (carga oferecida)</td><td colspan="2" align="center"><b>152,0 Mb/s</b></td><td>FlowMonitor: <b>151,49 Mb/s</b> por fluxo</td></tr>
<tr><td><code>PEE.AvgPower</code> (nó)</td><td colspan="2" align="center">520 W</td><td colspan="2" align="center">520,05 W</td><td colspan="2" align="center">520,05 W</td><td>EARTH com TxPower de 4 dBm (§A.5.7)</td></tr>
</tbody>
</table>

- **Vazão.** O volume do PDCP é a carga **oferecida**; a versão final mede o volume **entregue** e coincide com o FlowMonitor (erro de 0,3 %).
- **Rádio.** O RSRP fica dentro de 1 dB da referência do TR 38.901, e o RSRQ segue a carga plena. RSRP e SINR mudam entre a 9706 e a 9707; a causa não foi investigada.
- **Fila, atraso e descarte** são coerentes entre si e com a perda medida pelo FlowMonitor.
- **Efeito do RIC Control.** As regras v5 e v6 deram INCONSISTENT e NOT_TESTABLE: os tetos decididos (40 % e 60 %) não restringem com dois UEs saturados. Não está ligado ao 0005.
- **Proveniência.** As duas rodaram com o 0005 na área de desenvolvimento, e a proveniência lista só os patches 0001–0004. Validam a técnica, mas não entram em campanha certificada.

#### A.5.6 Falha de E2 Setup durante a validação: plataforma, não patch

Nas execuções 9702 a 9705, o NORI enviou o E2 Setup Request e não recebeu resposta.

- **O patch não é a causa.** A 9704, com um E2 Setup idêntico ao da 9701 (1757 bytes), também ficou sem resposta.
- **Primeira causa (9702–9704, achado 49).** O E2Mgr estava sem instância de E2T registrada (`/v1/e2t/list` vazio), e sem isso não aceita o E2 Setup. O E2Term não registra nada em log.
- **Segunda causa (9705, achado 84).** Um E2Term recém-reiniciado só tem rota para o E2Mgr quando o RtMgr distribui a tabela nova, o que levou 32 s. O E2 Setup que chega antes é perdido (`RMR_ERR_NOENDPT`, 12001), e o e2sim não o reenvia.

**Correção em `scripts/bancada_ordem.sh`:**

- **2b:** confere `/v1/e2t/list`; o `reparar` reinicia o E2Term quando a lista está vazia ou quando ele subiu antes do RtMgr.
- **3b:** confere no log que o RMR do E2Term está pronto ("stop sending E2_TERM_INIT" e, depois, nenhum `RMR_ERR_NOENDPT` com 12001); o `reparar` espera até 3 min.

**Lição para quem desenvolve xApps no O-RAN SC:** pods prontos não bastam. É preciso conferir o registro do E2T no E2Mgr, as rotas 12001 e 1101 nas tabelas do RtMgr e se o RMR do E2Term já as recebeu.

#### A.5.7 Pontos em aberto

- **`PEE.AvgPower`:** com o `TxPower` padrão do 5G-LENA (4 dBm), o termo de carga do modelo EARTH vale no máximo 0,05 W, e o PEE só distingue ativo de sono. Estudos de energia precisam de um `TxPower` realista.
- **RSRP × SINR:** o SINR L3 inclui o ganho dos arranjos de antena, e o RSRP calculado, não. Isso pesa ao comparar limiares de handover.
- **Handover com medidas ruidosas:** falta o filtro L3 (TS 38.331) sobre um RSRP com desvanecimento rápido.
- **`DRB.RlcPacketDropRateDl`** é a medida mais sensível para a xApp de fatiamento: mostra quanto cada fatia perde.

### A.6 Plataforma: laço Non-RT fechado (rApps, A1-PMS, A1 Mediator e RDL)

#### A.6.1 Sintoma

Em 3/12/2026, os rApps estavam em CrashLoopBackOff (59 reinícios), e o A1-PMS recebia 503 do A1 Mediator. A RDL decidia só com a configuração de base.

#### A.6.2 Causa (achado 82 do docs/07)

O DBaaS rodava sem persistência. Quando a bancada reiniciou, os tipos de política A1 se perderam; o A1 Mediator passou a recusar as políticas (503), o A1-PMS marcou o `ric1` como UNAVAILABLE e respondeu 423 aos rApps, que saíam com código 1.

#### A.6.3 Correção

- **Bancada** (`scripts/bancada_ordem.sh`, passo 6): verifica os 6 tipos A1 (20000, 20001, 20002, 21000, 21001 e 20008), o `ric1` AVAILABLE e os rApps prontos. O `reparar` recria os tipos pelo E2Mgr, reinicia o pod AD/QP (que registra o 20008) e reinicia os rApps parados.
- **rApps:** 423, 503 e RDL fora do ar passam a ser transitórios, e a política é republicada no ciclo seguinte (`tests/unit/test_rapps_resiliencia.py`).
- **Nome:** o rApp do GreenRAN passou a se chamar **Resource_Optimizer_GR** (`rapps/resource_optimizer_gr.py`, deployment `rapp-resource-optimizer-gr`). As instâncias `greenran-*` não mudaram, porque o mapa de donos usa esse ID. Desde 2026-12-15, o nome é **RO** (`rapps/ro.py`, deployment `rapp-ro`).

#### A.6.4 Verificação de ponta a ponta (3/12/2026, commit `e04c4b18`)

| Elo | Evidência |
| :-- | :-- |
| rApp → A1-PMS | Resource_Optimizer_GR publica 20001/`greenran-rdl`, 21000/`greenran-ranslicer` e 21001/`greenran-energysaver` com HTTP 201; a governança publica 20000/`rdl-governance` com HTTP 200 |
| A1-PMS → A1 Mediator | `ric1` AVAILABLE, `policytype_ids` = 20000, 20001, 20002, 20008, 21000, 21001; 5 políticas (`ts-limiar`, `rdl-governance`, `greenran-rdl`, `greenran-energysaver`, `greenran-ranslicer`) |
| A1 Mediator → RDL | eventos `a1_policy` na kpm-probe com `status: OK` e `applied: true`; a política efetiva muda `energy_weight`, `sla_weight` e `allow_neighbor_sleep` |

#### A.6.5 O que levar para o testbed

- DBaaS com persistência (§A.6.6). Sem ela, qualquer reinício do Redis abre o laço Non-RT sem aviso nos rApps.
- Um rApp de produção trata 423 e 503 como transitórios e expõe seu estado ao SMO, em vez de sair.
- `bancada_ordem.sh verificar` é o critério de "bancada em ordem": E2 (passos 1–5) e A1 (passo 6).

#### A.6.6 DBaaS persistente (achado 85; critério 5 do gate GA1)

O chart `dbaas` do ric-dep não tem opção de persistência no modo autônomo. Sem alterar o chart, o pós-renderizador do Helm (`deploy/ric/helm-postrenderer/ric_helm_post_renderer.py`) monta o ConfigMap em `/conf`, cria um PVC em `/data` e liga o AOF (`appendonly yes`, `appendfsync everysec`). O `scripts/deploy_ric.sh` faz isso por padrão:

```bash
bash scripts/deploy_ric.sh                                  # RIC_DBAAS_PERSIST=1, PVC de 1Gi
RIC_DBAAS_STORAGECLASS=<classe> bash scripts/deploy_ric.sh  # testbed: classe com reclaimPolicy Retain
RIC_DBAAS_PERSIST=0 bash scripts/deploy_ric.sh              # chart oficial, Redis sem disco
```

Quando a persistência muda, o script apaga e recria o StatefulSet do DBaaS, o que apaga o estado antigo. Depois disso, rode `bash scripts/bancada_ordem.sh reparar`. O `reparar` recria o E2Term com escala 0 e 1, porque o pod novo falhava com o antigo ainda vivo (`fs.inotify.max_user_instances=128` no WSL).

**Verificação na bancada (3/12/2026):** o pod do DBaaS foi apagado e recriado, e voltaram iguais as 23 chaves do Redis, os 6 tipos A1, as 5 políticas e o registro do E2T, com `verificar` em ordem sem `reparar`.

**No testbed.** Use uma StorageClass com `reclaimPolicy: Retain` e repita o teste: apague o pod do DBaaS e rode o `verificar` sem `reparar`. Isso fecha o critério 5 do GA1.
