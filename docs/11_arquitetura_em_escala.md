# 11 — Arquitetura em escala: grafos e fluxos para 5G-Advanced e 6G

> **Estado em 2026-12-17: proposta, com parte da etapa 1 implementada** ([seção 8.1](#81-etapa-1-o-que-foi-feito)) e conferida no RIC real com uma célula. Só o que está marcado como "existe" funciona hoje. As medidas são de processamento, com carga sintética; não são evidência de desempenho de rede. O 6G ainda não tem arquitetura fechada no 3GPP nem na O-RAN Alliance, então o desenho se apoia em adaptadores, não em interfaces que podem mudar.

## 1. Cenário de referência

| | Hoje (S8) | Campus | Bairro | Cidade | Metrópole |
| :-- | --: | --: | --: | --: | --: |
| Células | 1 | 7 | 57 | 300 | 1.000 |
| UEs | 3 | 700 | 5.700 | 30.000 | 100.000 |
| Propostas por célula e janela | 4 | 20 | 20 | 20 | 20 |

Há mais de 100 aplicações (xApps, rApps e agentes de IA), de vários fornecedores, e operadoras que dividem a mesma RAN. Cerca de 20 delas atuam em cada célula a cada janela. Os agentes traduzem a intenção dos usuários em objetivos.

## 2. Onde a RDL parava de crescer

"RDL de hoje", nesta seção, é a de antes da etapa 1.

Medido com [`scripts/escala/medir_decisao.py`](../scripts/escala/medir_decisao.py) (RDL-N1, um núcleo, 100 xApps). Dados: [`medidas_20261217.json`](assets/escala/medidas_20261217.json).

| Gargalo | Medida | Correção |
| :-- | :-- | :-- |
| **Gravação no SDL dentro da decisão:** cada proposta, conflito e resolução é uma ida síncrona | 56 idas por célula com 20 propostas; 0,155 ms cada | gravar tudo numa ida, depois do controle: 300 chaves levam 1,7 ms |
| **Uma RDL para todas as células** | 55 ms com 19 células e 20 propostas por célula, e cresce em linha reta | partições por grupo de células |
| **Busca no histórico do grafo:** percorre todos os eventos da célula | 0,4 ms com 100 conflitos; 9,9 ms com 1.600 | índice por alvo, com os eventos em ordem de tempo |
| **Muitas propostas na mesma célula** | 15 ms numa célula com 100 propostas, contra 3,8 ms com 20 | cota de propostas por aplicação e pré-seleção por classe |
| **Uma subscrição de KPM por xApp** ([01 §B.5.1](01_componentes_e_fluxos.md)) | 100 xApps em 300 células seriam 30.000 subscrições | uma subscrição por célula, com distribuição interna |
| **Grafo de estado com um nó por UE** (02 §4.5.1) | 30.000 UEs dariam 273.000 arestas por janela | grupos de UEs: 10.200 arestas |

### Crescimento projetado

![Tempo da decisão conforme o número de células](figures/03_escala/crescimento_decisao.png)

**Descrição:** tempo mediano da decisão com 20 propostas por célula. Com uma RDL só, o tempo passa da janela de 200 ms perto de 18 células. Gravando em lote, passa perto de 64. Com partições, ele fica constante e o que cresce é o número de partições.

| Cenário | RDL de hoje | Gravação em lote | Com partições de 19 células | Partições |
| :-- | --: | --: | --: | --: |
| Hoje (S8) | 4,5 ms | 1,3 ms | 1,3 ms | 1 |
| Campus | 80 ms | 22 ms | 22 ms | 1 |
| Bairro | 651 ms | 178 ms | 59 ms | 3 |
| Cidade | 3,4 s | 0,9 s | 59 ms | 16 |
| Metrópole | 11,4 s | 3,1 s | 59 ms | 53 |

A projeção vem de [`projetar.py`](../scripts/escala/projetar.py) ([resultado](assets/escala/projecao_20261217.json)). **Limites dela:**

- usa medianas; o p95 medido chegou a 2 vezes a mediana, e por isso a meta de mediana por partição é 100 ms, metade da janela;
- só até 19 células com 20 propostas foi medido; o resto é extrapolação em linha reta;
- não inclui a RDL-N2, o caminho RMR/E2 nem a conversa entre partições, que ainda não existe;
- **a linha "RDL de hoje" é otimista:** soma só o tempo de rede do Redis (0,155 ms por ida). Medida depois no Redis do cluster, com 19 células e 20 propostas, a decisão levou 492 ms, e não 217 ms ([seção 8.1](#81-etapa-1-o-que-foi-feito));
- as medidas foram feitas com a campanha do pré-registro 16 rodando ao lado. Devem ser refeitas com a máquina livre.

## 3. Princípios

1. **Dividir por região da rede, não por xApp.** Duas propostas só conflitam na mesma célula ou em vizinhas. Dividir por xApp separaria justamente quem precisa ser comparado.
2. **Decidir só com a memória.** Nenhuma consulta a banco no caminho da decisão. Redis, InfluxDB e Neo4j recebem cópias depois.
3. **Um só dono por célula.** Cada célula pertence a uma partição por vez, com concessão renovada no SDL.
4. **Prazo acima de perfeição.** Sem tempo, mantém-se o valor em vigor e descartam-se as propostas de menor prioridade. O Safety Guard nunca é pulado.
5. **Quem propõe não comanda.** Agente de IA e aplicação de terceiro entram como proponentes; só a RDL envia RIC Control.
6. **Aprender longe, decidir perto.** Padrões e modelos nascem no Non-RT e descem prontos.

## 4. Arquitetura

```mermaid
flowchart TB
    subgraph NRT["Non-RT RIC e SMO (acima de 1 s)"]
        AG["Agentes de IA e rApps"] --> INT["Tradutor de intenção<br/>objetivo em limites e metas"]
        INT --> GOV["Governança<br/>contratos, cotas, permissões"]
        NEO[("Neo4j<br/>histórico e padrões")] --> GOV
        NEO --> TR["Treino e gêmeo digital"]
        TS[("InfluxDB<br/>séries de medidas")] --> TR
    end
    subgraph NEAR["Near-RT RIC (10 ms a 1 s)"]
        COORD["Coordenador regional<br/>divisão das células e metas"]
        PORT["Portaria de propostas<br/>identidade, cota, célula"]
        subgraph P1["Partição 1"]
            R1["RDL-N1 e N2"] --- M1["grafos na memória"]
        end
        subgraph P2["Partição 2"]
            R2["RDL-N1 e N2"] --- M2["grafos na memória"]
        end
        SDL[("Redis (SDL)<br/>cópia e concessões")]
        XA["100 ou mais xApps"] --> PORT
        PORT --> R1
        PORT --> R2
        R1 <-->|"fronteira"| R2
        COORD --> R1
        COORD --> R2
        R1 -.-> SDL
        R2 -.-> SDL
    end
    subgraph RAN["RAN de vários fornecedores"]
        AD["Adaptadores por fornecedor"] --> CEL["Células 5G-A e 6G<br/>limites locais na DU"]
    end
    GOV -->|"A1"| COORD
    TR -->|"modelos e padrões"| COORD
    R1 --> AD
    R2 --> AD
    CEL -->|"KPM, uma vez por célula"| R1
    CEL -->|"KPM, uma vez por célula"| R2
    SDL -.->|"eventos"| NEO
    SDL -.->|"medidas"| TS
```

**Descrição:** linha cheia é caminho de decisão ou de política; tracejada é cópia, que pode atrasar sem afetar a decisão.

| Peça | Papel | Hoje |
| :-- | :-- | :-- |
| Partição da RDL | decide um grupo de 7 a 19 células vizinhas | existe uma só, para todas |
| Portaria de propostas | confere identidade, permissão e cota e entrega à partição dona da célula | registro de xApps e teto de prioridade existem; cota e roteamento, não |
| Coordenador regional | reparte as células, move as cheias e fixa metas por região; não entra em cada decisão | não existe |
| Adaptador por fornecedor | traduz parâmetros comuns para cada RAN e informa o que ela aceita | existe para NORI, srsRAN e OAI; os dois últimos não foram testados em RAN real |
| Limites locais na DU | piso da fatia crítica e reação abaixo de 10 ms | descrito em 02, Parte A; não implementado |
| Tradutor de intenção | transforma o pedido do agente em política A1 verificável | não existe; a política A1 existe |

## 5. Os grafos em três camadas

| Camada | Onde | Conteúdo | Tamanho |
| :-- | :-- | :-- | :-- |
| **Quente** | memória da partição | estado da janela, últimos conflitos por alvo, padrões recebidos | limitado pelo número de células, não de UEs |
| **Morna** | Redis, por partição | cópia para retomar depois de queda, concessões, estado das janelas com decisão | horas, com prazo de validade |
| **Fria** | Neo4j e InfluxDB, no Non-RT | histórico, padrões entre aplicações e séries | meses, resumido com o tempo |

**Grafo de estado.**

- **UEs em grupos:** cada célula guarda grupos por fatia e faixa de cobertura (cerca de 12). Só ganha nó próprio o UE citado por uma proposta, como um handover, enquanto ela é decidida.
- **Vizinhança:** cada partição guarda as próprias células e uma sombra das vizinhas de fronteira, só para leitura.
- **Novos nós do 6G**, quando houver interface: feixe, superfície refletora, sensoriamento, satélite e nó de computação. Entram como tipo de recurso com `AFFECTS` para os KPIs, sem mudar o motor.

**Grafo de conhecimento.**

- **Padrões no lugar de eventos:** no Non-RT, milhares de conflitos viram uma aresta entre duas aplicações, com contagem, taxa de vitória e efeito medido no KPI, por contexto.
- **O que desce:** só os padrões das aplicações ativas na partição. A consulta passa a ser direta, sem percorrer histórico.
- **Contrato da aplicação:** fornecedor, versão, parâmetros que pode propor, células, KPIs que diz afetar e cota. O efeito medido corrige o declarado.
- **Várias operadoras:** cada nó leva a operadora dona. Uma não lê o grafo da outra; o padrão compartilhado é só o agregado.

## 6. Fluxos

### 6.1 Decisão dentro da partição

```mermaid
sequenceDiagram
    participant C as Células
    participant X as xApps
    participant P as Portaria
    participant R as Partição dona
    participant V as Partição vizinha
    participant S as Redis
    C->>R: KPM da janela
    X->>P: propostas
    P->>R: só as autorizadas e dentro da cota
    R->>R: Safety Guard, conflitos, N1 ou N2 (memória)
    opt ação afeta célula de outra partição
        R->>V: pedido de reserva
        V-->>R: aceita ou recusa, com prazo
        Note over R,V: sem resposta no prazo, mantém o valor em vigor
    end
    R->>C: RIC Control
    C-->>R: ACK ou falha
    R-)S: registros e grafos, em até três gravações
```

**Regra da fronteira:** handover para outra partição, célula que dorme e potência reduzida exigem reserva da dona da célula afetada. A dona usa as regras entre células que já existem (`src/core/inter_cell.py`). O resto é decidido sem falar com ninguém. Com partições de células contíguas, a fronteira encolhe em relação ao total conforme a partição cresce.

### 6.2 Intenção do usuário

1. O usuário pede: "a videochamada da ambulância não pode falhar no trajeto".
2. O agente propõe um objetivo com área, prazo e prioridade. Ele não propõe potência nem PRB.
3. O tradutor o converte em metas e limites. A governança confere permissão, custo e conflito com outras intenções.
4. O resultado desce como política A1 às partições do trajeto, com validade.
5. As xApps propõem, a RDL decide e o efeito medido volta ao agente.

### 6.3 Aprendizado

1. As partições copiam eventos e medidas ao Non-RT.
2. Os padrões do grafo são refeitos, e os modelos são treinados com os registros completos das execuções.
3. O candidato roda em sombra: decide, mas não comanda, e é comparado com a regra em uso.
4. Só sobe com critério fixado antes. No [pré-registro 15](preregistros/15_s8_tres_bracos.md), a regra fixa venceu o modelo; modelo novo não entra só por ser modelo.

### 6.4 Sobrecarga e queda

| Situação | Reação |
| :-- | :-- |
| Prazo da janela perto do fim | a N2 cede à N1 (existe); depois, só propostas críticas; por fim, mantém-se o valor em vigor |
| Aplicação manda propostas demais | a portaria corta pela cota e avisa a governança |
| Partição cai | a reserva assume a concessão e remonta o grafo pelo Redis (a remontagem existe) |
| Partição cheia | o coordenador move células entre janelas, nunca no meio de uma |
| Non-RT fora do ar | as partições seguem com a última política válida |

## 7. Metas a validar

| Meta | Valor proposto |
| :-- | :-- |
| p99 da decisão por partição | abaixo de 200 ms, com mediana até 100 ms |
| Ganho ao dobrar partições | pelo menos 1,8 vez |
| Decisões iguais às da RDL única, sem ação de fronteira | 100% |
| Comandos conflitantes entre partições | zero |
| Retomada depois de queda | até 2 janelas |

São alvos de projeto, sem medida ainda. Devem ir a um pré-registro antes da campanha.

## 8. Etapas

| Etapa | O que entra | Até onde leva, pela projeção |
| :-- | :-- | :-- |
| **1. Arrumar a RDL única** | gravação em lote depois do controle e índice no histórico (**feitos**); UEs em grupos e limpeza das chaves antigas no Redis (faltam) | cerca de 32 células com 20 propostas (hoje, 8), com folga de metade da janela |
| **2. Partições** | divisão das células, dono único, reserva de fronteira, teste de igualdade com a RDL única | centenas de células |
| **3. Muitas aplicações** | contrato, cota, portaria e um KPM por célula | mais de 100 aplicações |
| **4. Conhecimento** | padrões no Neo4j, descida às partições, modelos em sombra | decisão melhor, sem custo na janela |
| **5. Intenção e várias redes** | tradutor, isolamento por operadora, adaptadores novos | agentes de IA e 6G |

### 8.1 Etapa 1: o que foi feito

| Mudança | Antes | Depois |
| :-- | :-- | :-- |
| Registros da decisão no SDL (propostas, conflitos, resoluções, recusas) | uma ida por registro, no meio da decisão | todos numa ida. No modo window do RIC, só depois do fim de decisão; nos outros modos, no fim da decisão |
| Conflitos de um alvo | percorria todas as ações da célula | índice por célula e parâmetro |
| Conflitos recentes, que decidem o roteamento para a RDL-N2 | percorria todo o histórico do alvo, em cada conflito | lista em ordem de tempo: lê só os recentes |
| Aresta repetida no grafo | regravada em cada conflito da mesma proposta | ignorada se não mudou |

**O que não mudou:**

- **As decisões.** As mesmas propostas, de 40 execuções gravadas e de 2 cargas sintéticas, passaram pelo código antigo e pelo novo, com RDL-N1 e com N1+N2. Nas 1.022 janelas, seleção, vencedores, nível, motivo do roteamento e recusas foram iguais.
- **A regra de falha.** Sem o SDL, os registros da decisão falham e a execução não vale. Antes a falha vinha antes do controle; agora vem depois dele.
- **O registro do pedido de controle**, que segue gravado antes do envio, para auditoria.

**Medida no Redis do cluster** (mediana de 3 rodadas alternadas, carga sintética, só RDL-N1; dados em [`etapa1_20261217.json`](assets/escala/etapa1_20261217.json)):

| Células | Propostas por célula | Decisão antes | Decisão depois | Gravação, já depois da decisão | Idas na decisão |
| --: | --: | --: | --: | --: | :-: |
| 1 | 4 | 8,7 ms | 1,8 ms | 0,5 ms | 19,5 → 0 |
| 7 | 4 | 62 ms | 11 ms | 1,4 ms | 136 → 0 |
| 19 | 4 | 164 ms | 28 ms | 2,5 ms | 364,5 → 0 |
| 1 | 20 | 25 ms | 4,6 ms | 0,8 ms | 56 → 0 |
| 7 | 20 | 159 ms | 36 ms | 3,1 ms | 391 → 0 |
| 19 | 20 | 492 ms | 85 ms | 7,3 ms | 1.069 → 0 |

Com 1.600 conflitos no mesmo alvo, a busca dos recentes passou de 12,8 ms para 0,004 ms, e o contexto da RDL-N2, de 32 ms para 1,8 ms.

**Para comparar campanhas:** o tempo de decisão (`decision_wall_ms`) e as consultas ao grafo (`kg_queries`) ficam menores do que nas campanhas anteriores. Não se deve comparar esses dois números entre versões.

**No RIC real (2026-12-17):** duas execuções com uma célula, só para conferir o funcionamento: S8D (semente 18190) e S8 (18191), braço `N12R`, commits `73c09501` (F1) e `1f9d49f` (F2). Dados em [`etapa1_ric_real_20261217.json`](assets/escala/etapa1_ric_real_20261217.json).

- As duas são válidas: 39 de 39 janelas decididas e nenhum erro de gravação.
- O Redis ficou com as 12 propostas de cada uma, as decisões, os conflitos e as recusas.
- Nas janelas com conflito, a decisão levou 1,0 ms na S8D e 3,6 ms no S8 (medianas). No código anterior, com as sementes 18101 a 18105, foram 2,8 e 5,4 ms. São poucas janelas (5 e 2, contra 40 e 16): indicam a direção, não o tamanho do ganho.
- A primeira janela depois de implantar ainda demora (5,8 s), porque a RDL-N2 carrega o modelo. Já era assim.

**Em uso no cluster local desde 2026-12-17,** junto com o grafo de estado e a regra com medidas ([pré-registro 16](preregistros/16_s8_regra_com_medidas.md)). Na execução de conferência (S8D, semente 18200), os estados das 14 janelas com decisão estavam iguais na RDL, no Redis e no Neo4j.

O ganho com 7 e 19 células só foi medido com carga sintética; a bancada roda uma célula.

**Falta:** refazer as medidas e a projeção com a máquina livre e na tomada, agrupar os UEs e limpar as chaves antigas. O cliente do SDL (`ricsdl`) não tem prazo de validade; a limpeza terá de ser da própria RDL.

A ordem importa: a etapa 1 é pequena, não muda decisão e multiplica a capacidade por 4. Sem ela, cada partição já nasceria lenta.

**Riscos em aberto:** o E2Term, o RtMgr e o SubMgr do O-RAN SC não foram testados com centenas de células e podem limitar antes da RDL; uma reserva de fronteira recusada pode piorar a decisão em relação à RDL única; e a bancada atual não comporta o cenário de cidade, que exige servidor e carga emulada.
