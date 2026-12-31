# 02 — Modelo de decisão da RDL-N1

Este documento reúne: [Parte A — Frameworks avaliados e ações críticas fora da janela de 200 ms](#parte-a--frameworks-avaliados-e-ações-críticas-fora-da-janela-de-200-ms); [Parte B — Governança hierárquica das xApps sob a RDL](#parte-b--governança-hierárquica-das-xapps-sob-a-rdl); [Parte C — Calibração dos pesos da arbitragem (TVS/EEVS) com dados](#parte-c--calibração-dos-pesos-da-arbitragem-tvseevs-com-dados).

Este documento descreve o modelo de decisão da xApp RDL na Fase 1 (RDL-N1). O mapa dos componentes, protocolos e fluxos da bancada está em [01](01_componentes_e_fluxos.md). Cada seção indica os arquivos de referência; quando o texto e o código divergirem, o código prevalece e o documento deve ser corrigido.

## 1. Papel no Near-RT RIC

A xApp RDL fica entre as xApps que querem controlar a RAN e o E2 Node. Ela recebe propostas de controle, detecta conflitos, decide quais ações aplicar e as envia como E2SM-RC. Também consome telemetria E2SM-KPM, usada pelos modelos de decisão.

```mermaid
flowchart TB
    subgraph XAPPS["xApps que propõem ações"]
        A1["xSlice<br/>PRB_QUOTA"]
        A2["Energy Saving<br/>TX_POWER"]
        A3["Traffic Steering<br/>HANDOVER"]
    end
    subgraph RDL["xApp RDL (src/rdl_xapp.py)"]
        W["Janela de decisão<br/>200 ms"]
        G["Safety Guard<br/>por proposta"]
        P["Perception<br/>src/core/perception.py"]
        R["Reasoning TVS/EEVS<br/>src/core/reasoning.py"]
        F["Refinement<br/>src/core/refinement.py"]
        D["ControlDispatcher<br/>src/e2/control_dispatcher.py"]
    end
    subgraph RIC["Plataforma Near-RT RIC"]
        SM["Subscription Manager<br/>(REST)"]
        ET["E2Term<br/>(RMR / SCTP)"]
    end
    NODE["E2 Node<br/>(gNB / simulador)"]

    A1 & A2 & A3 -->|"RMR mtype 30000"| W
    W --> G --> P --> R --> F --> D
    D -->|"RIC_CONTROL_REQUEST 12040<br/>com MEID"| ET --> NODE
    NODE -->|"ACK 12041 / Failure 12042"| ET --> D
    RDL -->|"POST /ric/v1/subscriptions"| SM
    SM -->|"notificação HTTP"| RDL
    NODE -->|"RIC_INDICATION 12050 (KPM)"| ET --> P
```

## 2. Modos de operação

| Modo (`RDL_MODE`) | Comportamento |
| :-- | :-- |
| `OFFLINE_SIMULATION` (padrão; apelido `SIMULATION`) | RMR simulado que nunca reporta envio com sucesso; SDL do RIC (DBaaS), como nos demais modos; capacidades estáticas registradas para o nó de `RDL_E2_NODE` (padrão `gnb_01`); subscrição só se `SUBMGR_URL` estiver definido. Usado em testes e nos experimentos de simulação. |
| `GOVERNANCE` (padrão do chart Helm) | RMR real: exige `ricxappframe`, e a partida falha sem ele. Fora do modo estrito: aceita xApps não registradas cuja origem não contradiga o registro (doc 02 §B.1); SDL do RIC (DBaaS); capacidades estáticas do nó de `RDL_E2_NODE`. Até 2026-11-13, este valor não era reconhecido e caía no RMR simulado, de modo que a RDL implantada pelo chart não recebia nem enviava mensagens (auditoria de 2026-11-13, R1). |
| `O_RAN_INTEROP` | Exige `ricxappframe`/RMR, SDL e `RAN_BACKEND` explícito; rejeita propostas externas (o transporte não autentica a xApp emissora); **bloqueia despacho e fica fora de `READY`** enquanto `protocol_interoperability_verified` for falso no backend, isto é, enquanto o codec E2 não for validado contra o ASN.1 oficial e uma implementação independente. |

**SDL obrigatório em todos os modos (desde 2026-12-02).** A RDL guarda ações, conflitos, resoluções, Controls, rollbacks e recusas no SDL do RIC, isto é, no DBaaS acessado pelo `ricsdl` (`src/infrastructure/sdl_repository.py`).
- **Endereço:** vem de `DBAAS_SERVICE_HOST` e `DBAAS_SERVICE_PORT`. No cluster, é `service-ricplt-dbaas-tcp.ricplt:6379`.
- **Namespace:** `RDL_SDL_NAMESPACE`; o padrão é `iqos-xapp-rdl`.
- **Sem DBaaS acessível, a RDL não sobe** (`SdlIndisponivel`). Não há armazenamento local de reserva: o `MemoryModule` e a variável `USE_FAKE_SDL` foram removidos. Até então, o padrão era a memória local, inclusive na kpm-probe da bancada.

Estados de saúde (`src/observability/health_server.py`): `STARTING`, `SUBSCRIBING`, `READY`, `DEGRADED`, `ERROR`, `STOPPED`. O endpoint `/ready` só responde 200 em `READY`.

## 3. Entrada de propostas

As propostas chegam por RMR (`RDL_ACTION_PROPOSAL`, mtype 30000) como JSON:

```json
{"xapp_id": "xslice", "node_id": "gnb_01", "parameter": "PRB_QUOTA", "value": 75, "priority": 90}
```

Validação na entrada (`RDLxApp._action_proposal_handler`): payload em bytes de até 64 KiB, objeto JSON, `xapp_id`/`node_id` não vazios de até 128 caracteres, `value` numérico finito (constantes como `NaN` são rejeitadas), `priority` inteiro em [0, 100]. O buffer da janela aceita até 4096 propostas (somadas às adiadas).

Campos opcionais (desde 2026-11-11): `defer_ok` (bool) pede que a proposta recusada só pela histerese seja reavaliada quando o bloqueio expirar; `ttl_ms` (até 60000) pede validade maior, limitada por `RDL_DEFER_MAX_TTL_MS` (seção 3.2).

O campo `xapp_id` é declarado pelo cliente e **não é credencial**; por isso o modo estrito rejeita propostas externas.

### 3.1 Classes de urgência e janela adaptativa

Desde 2026-11-10 (`src/core/decision_window.py`; motivação e alternativas fora da RDL no [doc 02 §A.2](02_modelo_de_decisao_h_rdl.md)):

| Classe | Critério | Tratamento |
| :-- | :-- | :-- |
| `CRITICAL` | prioridade ≥ 95 (`RDL_CRITICAL_PRIORITY`) ou (xApp, parâmetro) marcado como crítico (`RDL_CRITICAL_TARGETS="xapp:PARAM,*:PARAM"` ou política A1 `critical_targets`) | **caminho rápido**: decidida assim que chega, junto com as propostas pendentes para o mesmo nó ou para nós vizinhos (que saem da janela para competir com ela); passa pelo Safety Guard e pela arbitragem normalmente, com intervalo mínimo próprio de 100 ms no alvo (`critical_control_interval_ms`), não o de 1000 ms. Cota de `RDL_CRITICAL_MAX_PER_S` (5) críticas por segundo por xApp; o excedente vira `URGENT`. A decisão sai com `reason = CRITICAL_FAST_PATH` e fica no `CausalTracker` (`fast_path_decisions`) |
| `URGENT` | prioridade ≥ 80 | janela fixa: fecha a janela na hora (comportamento anterior); janela adaptativa: espera no máximo 20 ms |
| `NORMAL` | demais | 200 ms; com `RDL_ADAPTIVE_WINDOW=true`, o tempo para acumular 8 propostas à taxa de chegada recente, entre 50 e 500 ms |

A janela adaptativa está **ligada por padrão desde 2026-11-11** (`RDL_ADAPTIVE_WINDOW=false` volta à janela fixa). As campanhas nativas e NORI não passam por ela: o harness chama o pipeline direto, por janela do catálogo. O laço de decisão acorda a cada 50 ms ou na hora, quando chega uma proposta `CRITICAL` ou `URGENT`; a janela normal de 200 ms fecha, portanto, entre 200 e 250 ms.

### 3.2 Propostas não atendidas: registro, aviso, adiamento e validade

Desde 2026-11-11 (`src/core/proposal_registry.py`; doc 02 §A.2.4). Toda proposta que não vira RIC Control é registrada com o motivo:

| Motivo | Quando | Exemplo |
| :-- | :-- | :-- |
| `SAFETY` | Safety Guard: limites físicos, parâmetro desconhecido, política A1, destino de handover fora da topologia | potência de 60 dBm ou cota de PRB de 150 % (S7) |
| `HYSTERESIS` | o alvo recebeu controle há menos que o intervalo mínimo, de 1000 ms por padrão; vem com `retry_after_ms` | subir a potência 0,4 s depois de baixá-la |
| `LOST_ARBITRATION` | perdeu para outra proposta ou para a ação já confirmada; vem com a vencedora | cota de 80 % contra 30 % na mesma célula |
| `STALE` | esperou mais que a validade antes de ser decidida (`RDL_PROPOSAL_MAX_AGE_MS`, 1000 ms) | decisão atrasada por fila longa |
| `OVERFLOW` | fila cheia na chegada | mais de 4096 propostas pendentes |
| `DISPATCH_FAILED` | admitida, mas o RIC Control não foi enviado | falha no envio pelo RMR |
| `UNAUTHORIZED` | xApp fora do registro no modo estrito, origem RMR que não confere ou xApp em quarentena ([Parte B](#parte-b--governança-hierárquica-das-xapps-sob-a-rdl)) | xApp em quarentena depois de 5 recusas `SAFETY` |

A mensagem malformada (JSON inválido, sem `xapp_id` ou com valor não numérico) é descartada na entrada, só com registro no log: não chega a ser proposta e não recebe motivo.

**Como uma proposta perde na arbitragem (`LOST_ARBITRATION`):**

| Caso | O que acontece |
| :-- | :-- |
| conflito direto | duas xApps pedem valores diferentes para o mesmo alvo; fica a de maior TVS (§4.2) |
| conflito indireto | parâmetros diferentes afetam o mesmo KPI, como potência e cota de PRB; fica o subconjunto compatível de maior EEVS (§4.3) |
| conflito entre células | handover para célula que reduz potência ou desliga, handover que desfaz outro recente (pingue-pongue) ou duas vizinhas desligadas na mesma decisão |
| proposta repetida | a mesma xApp mandou outra, mais nova, para o mesmo alvo |
| pedido igual | outra xApp pediu o mesmo valor, e um só controle basta |

**Quando várias são recusadas juntas.** A decisão é por alvo (nó e parâmetro):

- **Uma vence:** as outras do alvo recebem `LOST_ARBITRATION`.
- **O valor em vigor vence:** todas as novas do alvo recebem `LOST_ARBITRATION`.
- **A vencedora é barrada** pelo intervalo mínimo ou pelo Safety Guard: todas as do alvo recebem esse motivo. Nenhuma perdedora assume o lugar dela.

Uma proposta fora dos limites é recusada sozinha, antes da disputa, e não derruba as legítimas (§4.0).

**O que é feito com a recusa:**

- **Consulta:** `GET /rejections?xapp_id=&node_id=&reason=&since=&limit=` (porta 8080) devolve as entradas mais recentes e o resumo por motivo e por xApp; `GET /decisions?node=&since=` é o atalho por nó. O registro guarda `RDL_REJECTION_LOG_SIZE` (5000) entradas; cada uma também vai para a memória da RDL (`save_rejection`, no SDL do RIC).
- **Aviso à xApp:** RMR `RDL_ACTION_RESULT` (mtype 30001), JSON com `status = REJECTED`, motivo, `retry_after_ms`, `deferred` e a xApp vencedora. Cada xApp filtra pelo próprio `xapp_id`; a rota do 30001 tem de chegar a todas as xApps que propõem. Desligável com `RDL_NOTIFY_XAPPS=false`.
- **Adiamento:** só para `HYSTERESIS` e só se a xApp pediu (`defer_ok`). A proposta volta para a janela quando o bloqueio expira, se ainda estiver na validade (padrão 2000 ms, máximo `RDL_DEFER_MAX_TTL_MS` = 3000 ms), e é reavaliada do zero, contra o estado atual. A RDL não executa depois uma ação decidida antes.
- **Validade:** medida no relógio monotônico da RDL, desde a chegada. A idade não usa o relógio de quem enviou.
- **Métricas:** `rdl_proposals_rejected_total{reason}`, `rdl_proposals_deferred_total`, `rdl_critical_path_decisions_total`, `rdl_critical_downgraded_total`.

## 4. Pipeline de decisão

Implementado em `RDLxApp._process_action_group`. A cada fechamento de janela (200 ms após a primeira proposta, ou antes, se chegar proposta com prioridade ≥ 80):

**O caminho de uma proposta:**

![Fluxo da decisão da RDL-N1](figures/01_arquitetura_e_modelagem/fluxo_decisao_rdl_n1.png)

**Descrição:** cada xApp envia uma proposta, e não um comando. A proposta espera as concorrentes, passa pelo Safety Guard, disputa com as outras e vira um controle ou uma recusa com o motivo. Versão editável: [`.drawio`](figures/01_arquitetura_e_modelagem/fluxo_decisao_rdl_n1.drawio).

| Etapa | O que faz | Exemplo ou regra |
| :-- | :-- | :-- |
| **1. Propostas** | as xApps pedem pelo RMR 30000, cada uma com o próprio objetivo | RANSlicer: cota de PRB, para o SLA; EnergySaver: potência ou célula desligada; Traffic Steering: handover |
| **2. Janela de decisão** | junta os pedidos que concorrem | crítica: na chegada; urgente: até 20 ms; normal: de 50 a 500 ms (§3.1) |
| **3. Safety Guard** | recusa o que está fora dos limites, uma proposta por vez | cota de 150 % ou potência de 60 dBm (§4.0) |
| **4. Percepção** | encontra os conflitos | direto: 80 % contra 30 % de PRB na mesma célula; indireto: cota e potência, que afetam a vazão; entre células: handover para uma célula que vai desligar (§4.1) |
| **5. Arbitragem** | TVS escolhe um vencedor por alvo; EEVS, o melhor conjunto compatível | o TVS pondera SLA, vazão, energia, estabilidade e prioridade; o EEVS inclui o índice de Jain (§4.2 e §4.3) |
| **6. Refinamento** | confere outra vez os limites e o intervalo mínimo | 1 s entre controles do mesmo alvo, ou 100 ms em ação crítica (§4.4) |
| **7. Despacho ou recusa** | envia o RIC Control e avisa quem perdeu, pelo RMR 30001 | potência e estado da célula por E2SM-CCC; os demais por E2SM-RC (§4.6 e §3.2) |

- **Crítica não é isenta:** ela pula a espera, mas passa pelo Safety Guard e pela arbitragem.
- **Por que o Safety Guard vem antes:** se viesse depois, um pedido absurdo de uma xApp com defeito poderia derrubar, na mesma disputa, um pedido legítimo.
- **Quando uma ação do conjunto não é admissível:** o conjunto escolhido pelo EEVS para aquele conflito cai inteiro, e fica o valor em vigor. As decisões dos outros alvos continuam.
- **Conflito implícito:** é o que nenhuma ação confirmada explica, como tráfego numa célula desligada. A RDL só o percebe no KPM, depois da ação. Por isso ele não entra na arbitragem: vai para o grafo e para o relatório de governança. Essa verificação existe na `RDLxApp`, e não na `kpm-probe` da bancada (§B.4).
- **Variação máxima por passo (slew-rate):** existe e está desligada por padrão.
- **Na bancada NORI**, as classes de urgência não se aplicam: a janela fecha com o KPM de todas as células e o aviso de cada xApp ([01 §8.9](01_componentes_e_fluxos.md#89-uma-janela-da-rdl-n1-no-ric-real-do-kpm-ao-efeito)).

**Algoritmo de uma janela** (`_decide_group`, em [`src/rdl_xapp.py`](../src/rdl_xapp.py)):

```text
Entrada: P  propostas autorizadas e no prazo, em ordem de chegada
         I  última ação confirmada pela RAN em cada alvo (incumbente)
         L  limites físicos, limites da A1 e intervalo mínimo por alvo
         W  pesos, ajustáveis pela A1;  M  medidas do KPM
         N  vizinhança das células e tabela parâmetro -> KPI
Saída:   C  controles enviados;  R  propostas recusadas, com motivo

 1  C, R, rep, bloqueado <- vazios
 2  para cada p em P fora dos limites: recusa com SAFETY
 3  da mesma xApp para o mesmo alvo, fica a proposta mais recente; as outras: LOST_ARBITRATION
 4  (K_D, K_I, K_C) <- conflitos diretos, indiretos e entre células em P e I, com N

 5  para cada conflito direto c em K_D, no alvo t:
 6      w <- maior U_TVS(a; W, M) em c      # empate: prioridade, menor |valor|, identificador
 7      se w é incumbente ou admissível: rep[t] <- w
 8      senão: guarda o motivo; rep[t] <- incumbente de t ou, sem ela, bloqueia t

 9  para cada c em K_I e, depois, cada c em K_C:
10      A <- ações de c que representam o seu alvo, sem os alvos bloqueados,
             e a incumbente que representa um alvo de c, se ela também se opõe às outras
11      se c é pingue-pongue: mantém o handover confirmado e recusa a volta sem prioridade suficiente
12      se A não opõe duas xApps em dois alvos, ou só tem incumbentes: próximo c
13      S <- maior U_EEVS(S'; W) entre os subconjuntos compatíveis e não vazios de A
14      se alguma ação nova de S não é admissível: S <- vazio
15      para cada alvo t de A: rep[t] <- ação de S ou, sem ela, a incumbente; sem as duas, bloqueia t

16  para cada alvo t com propostas:
17      se t está bloqueado, ou a vencedora do TVS foi barrada: recusa todas com o motivo guardado
18      a <- rep[t] ou, sem conflito, a proposta de maior prioridade (empate: a mais recente)
19      se a é incumbente: recusa todas com LOST_ARBITRATION
20      se a não é admissível: recusa todas com HYSTERESIS ou SAFETY
21      C <- C + {a}; recusa as demais com LOST_ARBITRATION

22  inicia o intervalo mínimo dos alvos de C; registra a decisão
23  envia cada a de C por RIC Control; se o envio falha, a vai para R com DISPATCH_FAILED
24  devolve R às xApps
```

- **Admissível:** está nos limites, e o intervalo mínimo do alvo já passou.
- **Antes da janela:** xApp não autorizada ou em quarentena (`UNAUTHORIZED`), proposta vencida (`STALE`) e fila cheia (`OVERFLOW`).
- **Determinismo:** as mesmas propostas, na mesma ordem, com o mesmo estado, as mesmas medidas e a mesma política A1, produzem a mesma decisão.
- **Linhas 3, 8 e 10:** corrigidas em 2026-12-26 (achados 117 e 118), na `main` desde `70986bc4`. As campanhas até o pré-registro 26, inclusive, usam a versão anterior; a correção vai ao cluster depois dele.

### 4.0 Safety Guard por proposta

Cada proposta passa por `Refinement.check_bounds` antes de qualquer arbitragem: parâmetro conhecido, valor finito, prioridade válida, formato (inteiro para `PRB_QUOTA`, `SCHEDULER_WEIGHT` e `HANDOVER`; no máximo uma casa decimal para `TX_POWER`) e limites (seção 5). Propostas reprovadas são descartadas individualmente.

Motivo: antes desse passo, uma ação insegura que conflitasse com uma legítima fazia a validação rejeitar a resolução inteira, e uma xApp maliciosa conseguia vetar ações legítimas (observado no cenário S7).

### 4.1 Percepção: conflitos agrupados por alvo

`Perception.detect_action_group` não compara proposta a proposta; agrupa por alvo, o que mantém o número de eventos limitado por O(P²) por nó (P = parâmetros), independentemente do volume de propostas.

- Propostas repetidas da mesma xApp para o mesmo (nó, parâmetro) são deduplicadas: vale a mais recente, também na seleção final (achado 117).
- **Conflito direto:** um evento por (nó, parâmetro) quando há candidatos de xApps diferentes com valores diferentes. A última ação confirmada pela RAN para aquele alvo (a *incumbente*) entra como candidata, salvo se a própria dona fez nova proposta.
- **Conflito indireto:** um evento por par de parâmetros do mesmo nó que compartilham KPIs no grafo de dependências abaixo, com pelo menos um parâmetro com proposta nova e xApps diferentes envolvidas.

| Parâmetro | KPIs afetados |
| :-- | :-- |
| `PRB_QUOTA` | `DRB.UEThpDl`, `RRU.PrbUsedDl` |
| `SCHEDULER_WEIGHT` | `DRB.UEThpDl`, `DRB.RlcSduDelayDl` |
| `TX_POWER` | `L1M.DL-sinr`, `DRB.UEThpDl` |
| `HANDOVER` | `DRB.UEThpDl`, `RRU.PrbUsedDl` |
| `BEAM_COLUMNS` (largura do feixe, [08](08_malha_fechada.md) §4.4) | `L1M.DL-sinr`, `DRB.UEThpDl` |
| `BEAM_INDEX` (feixe de um UE, [08](08_malha_fechada.md) §4.4) | `L1M.DL-sinr`, `DRB.UEThpDl` |
| `VERTICAL_DOWNTILT`, `BEAM_WEIGHTS` | `L1M.DL-sinr`, `DRB.UEThpDl` |
| `SENSING_RATIO`, `LOAD_THRESHOLD` | `RRU.PrbUsedDl`, `DRB.UEThpDl` |
| `PING_INTERVAL` | `DRB.RlcSduDelayDl` |
| `CELL_STATE` | `DRB.UEThpDl`, `RRU.PrbUsedDl`, `L1M.DL-sinr` |

`HANDOVER` e `BEAM_INDEX` são controles por UE. Pedidos para UEs diferentes não disputam entre si, e um valor já confirmado não entra em conflito indireto depois.

**Conflitos entre células** (`ConflictType.INTER_CELL`, desde 2026-11-10; regras em `src/core/inter_cell.py`). Os conflitos acima são agrupados por `node_id`; os entre células são detectados à parte, indexando só as ações relevantes (`HANDOVER`, `CELL_STATE` e `TX_POWER` abaixo do limiar) e gerando um evento por (regra, par de nós). Só valem entre xApps diferentes e nós diferentes:

| Regra | Condição | Severidade |
| :-- | :-- | :-: |
| `HANDOVER_INTO_REDUCED_CELL` | uma xApp move UEs para a célula X enquanto outra desliga X (`CELL_STATE = 0`) ou reduz a potência de X para ≤ `low_power_threshold_dbm` (padrão 10 dBm). Só redução conta: a proposta, em relação à potência atual; a potência já confirmada, em relação à inicial. Sem esses valores, vale só o limiar | HIGH |
| `HANDOVER_PING_PONG` | handovers em sentidos opostos entre o mesmo par de células, de xApps diferentes, a até `pingpong_window_s` (padrão 5 s) um do outro | MEDIUM |
| `NEIGHBOR_SLEEP` | duas células vizinhas desligadas por xApps diferentes na mesma decisão; só com topologia configurada e `allow_neighbor_sleep = false` | MEDIUM |

- A célula de destino de um `HANDOVER` é obtida trocando o índice final do nó de origem pelo valor (`gnb_0` com valor 1 → `gnb_1`; `…#g0` → `…#g1`), como no catálogo de cenários.
- Para alvos sem proposta na janela entra a última ação confirmada pela RAN: estados persistentes (célula desligada, potência reduzida) sempre. O handover é um evento, mas seu efeito (UEs servidos pela célula de destino) persiste: um handover confirmado protege a célula de destino até ser substituído por outro handover do mesmo nó de origem, ou por `handover_hold_s` segundos quando configurado. O ping-pong exige os dois handovers a até `pingpong_window_s` um do outro.
- No experimento nativo (B3), a Percepção e o Refinement usam o relógio simulado e cada proposta recebe o instante simulado do fechamento da janela (`scripts/certification/run_conflict_experiment.py`).
- A topologia (vizinhança) e os parâmetros vêm de um JSON em `RDL_TOPOLOGY_FILE` (exemplo em `configs/testbed_ufpa/topology.example.json`). Sem arquivo, as duas regras de handover continuam ativas e a de vizinhas dormindo fica inativa.
- **Limitação:** quando a incumbente perde a arbitragem (por exemplo, a potência reduzida já aplicada numa célula para a qual um handover vence), a RDL-N1 não a reverte por conta própria: só arbitra propostas. Restaurar a célula exige uma proposta de outra xApp.

### 4.2 Estágio 1 — TVS (conflitos diretos)

Para cada conflito direto, `Reasoning._resolve_direct_conflict` escolhe **um** vencedor maximizando

$$U_{TVS}(a) = 0{,}40\,s_{SLA} + 0{,}25\,s_{vazão} + 0{,}15\,s_{energia} + 0{,}10\,s_{estab} + 0{,}10\,s_{prio}$$

com desempate de ordem fixa por (utilidade, prioridade, menor |valor|, `action_id`). As componentes são regras calibradas à mão, não modelos analíticos completos:

| Componente | Regra no código |
| :-- | :-- |
| $s_{vazão}$ | `PRB_QUOTA`: v/100 limitado a [0,05; 1] (com fatias, em avaliação: vazão total medida, [pré-registro 18](preregistros/18_correcoes_rdl_n1.md)); `TX_POWER`: 0,4 + 0,6·(v + 10)/(P_max + 10) limitado a [0,1; 1]; demais: 0,70 |
| $s_{SLA}$ | prioridade ≥ 90: 0,98 se PRB ≥ 70, 0,45 se potência < 15 dBm, senão 0,85; ≥ 75: 0,82; ≥ 60: 0,75; senão 0,65. Zera para xApps de energia quando o KPM do nó indica atraso acima de 5 ms. **Disputa de cota de PRB com fatiamento (padrão desde 2026-12-24):** vale o atendimento medido da fatia pior atendida com cada teto; sem medida, vale a regra por prioridade ([pré-registro 22](preregistros/22_termo_sla_medido.md)). `RDL_SLICE_SERVICE=false` volta à regra por prioridade. |
| $s_{energia}$ | `TX_POWER`: modelo linear de potência (4 TRX, P₀ = 130 W, ΔP = 4,7) normalizado entre consumo mínimo e máximo; `PRB_QUOTA`: max(0,2; 1 − v/150); demais: 0,60 |
| $s_{estab}$ | 0,75 para `HANDOVER`, 0,90 para os demais |
| $s_{prio}$ | (prioridade + reforço A1)/100 limitada a [0,1; 1]; o reforço (`urllc_priority_boost`) só vale para prioridade ≥ 90 |

Para `CELL_STATE`: $s_{vazão}$ = 0,20 (desligada) ou 0,80 (ativa); $s_{energia}$ = 1 − P_sleep/P₀ ≈ 0,97 (desligada) ou 0,30 (ativa); o $s_{SLA}$ de um desligamento zera quando o KPM do nó indica atraso acima do limite, como para as xApps de energia.

Os pesos de TVS e EEVS podem ser ajustados por política A1 (seção 7.1).

### 4.3 Estágio 2 — EEVS (conflitos indiretos)

Os conflitos indiretos são resolvidos só entre os vencedores do estágio 1 (perdedores não voltam a competir). `Reasoning._resolve_indirect_conflict` escolhe o subconjunto S que maximiza

$$U_{EEVS}(S) = 0{,}45\,QoS(S) + 0{,}20\,\overline{energia}(S) + 0{,}15\,J(S) - 0{,}35\,viol(S)$$

- **Agregação** (`RDL_EEVS_AGGREGATION`, achado 66): o padrão é `additive`, desde a troca proposta no pré-registro 09 (H10.1–H10.3 confirmadas). Nesse modo, $QoS$ e energia dividem as contribuições pelos alvos do conflito, e não pelo tamanho de S; assim, acrescentar uma ação compatível nunca baixa esses termos. `mean` reproduz as campanhas até a 10 (baseline B3M).
- **Risco a acompanhar no modo aditivo:** uma ação de energia de baixa prioridade compatível com uma ação de prioridade ≥ 90 na mesma célula passa a ser admitida junto com ela, porque a penalidade de 0,20 por combiná-las não compensa o ganho somado de energia (`tests/unit/test_evaluation_fixes.py`). Mudar essa penalidade mudaria o algoritmo pré-registrado: exige novo pré-registro.
- $QoS$: SLA médio ponderado pela prioridade; $J$: índice de Jain sobre os SLAs; $viol$: (prioridade máxima do conflito − prioridade máxima de S)/30, mais 0,20 se S combina uma xApp de energia com uma ação de prioridade ≥ 90.
- Subconjuntos com dois valores diferentes para o mesmo (nó, parâmetro), ou que violam uma regra entre células (seção 4.1), valem −∞. Os conflitos `INTER_CELL` são resolvidos pelo EEVS depois dos indiretos, com a mesma redução aos vencedores do estágio 1.
- A busca exata enumera só subconjuntos compatíveis (no máximo uma ação por alvo): $\prod_k (n_k+1) - 1$ combinações. Acima de `max_exact_subsets` (padrão $2^{16}-1$) usa-se uma busca gulosa de ordem fixa, sem garantia de ótimo.
- Alvos sem vencedor no EEVS são bloqueados no lote.

Se o vencedor de um alvo é a incumbente, o valor atual é mantido e nada é reenviado.

Confiança registrada: 0,92 (TVS), 0,88 (EEVS exato), 0,70 (EEVS guloso). A resolução por histórico (`_resolve_by_history`) existe no código, mas a memória sempre retorna lista vazia, então ela não é usada.

### 4.4 Refinement

`Refinement.validate` (resoluções) e `validate_single_action` (propostas sem conflito) verificam:

- limites e formato (seção 5);
- **histerese**: no máximo um controle por alvo a cada 1000 ms (`minimum_control_interval_ms`); para ações da classe `CRITICAL`, 100 ms (`critical_control_interval_ms`). Em avaliação, desligado por padrão (`release_service_return`): a xApp pode desfazer a própria redução de potência ou religar a célula depois de 100 ms ([pré-registro 18](preregistros/18_correcoes_rdl_n1.md));
- **slew-rate** (desligado por padrão): variação máxima de 3 dB em `TX_POWER` e 30 pontos em `PRB_QUOTA` em relação ao último valor confirmado pela RAN, lido da Perception. Ligado sem fonte de estado confirmado, falha fechado.
- **destino de HANDOVER**: com topologia configurada, o destino tem de ser uma célula conhecida; um handover para fora da topologia é rejeitado (cenário S15);
- **faixa de potência do satélite**: em S9 e S15, `TX_POWER` só passa entre 57 e 77 dBm (`tx_power_limits_dbm`, na topologia do catálogo); nos demais cenários, entre −10 e 43 dBm. O máximo é a potência nominal do cenário. O mínimo desconta 20,2 dB, a faixa dinâmica da 3GPP TS 38.108 (tabela 6.3.3.2-1, 20 MHz e 15 kHz);
- **restrições de política A1** (seção 7.1): teto de `PRB_QUOTA` (`max_cell_prb_limit`), proibição de desligar células (`energy_saving_allowed = false`) e intervalo mínimo de controle (`cooling_lockout_ms`). Uma política só restringe dentro dos limites físicos, nunca os amplia.

Os carimbos de tempo da histerese só são gravados depois que o lote inteiro é decidido.

### 4.5 Grafo de conhecimento

A RDL organiza o que sabe em **dois grafos**. Nos dois, cada nó tem um tipo e atributos, e cada relação tem nome e direção.

| | Grafo de conhecimento | Grafo de estado da rede (§4.5.1) |
| :-- | :-- | :-- |
| Pergunta que responde | o que afeta o quê, o que foi pedido e o que se decidiu? | como a rede estava quando se decidiu? |
| De onde vem | configuração e a própria RDL | KPM da janela e controles com ACK |
| Unidade | a execução: um grafo só, que cresce | a janela: um grafo novo a cada uma |
| O que fica guardado | até 5.000 eventos | até 500 janelas com decisão |
| Código | `src/core/knowledge_graph.py` | `src/core/state_graph.py` |
| Consulta | `GET /kg` | `GET /state` |

```mermaid
flowchart LR
    subgraph K["Grafo de conhecimento"]
        direction LR
        PAR["parameter"] -->|AFFECTS| KPI["kpi"]
        XA["xapp"] -->|PROPOSED| AC["action"]
        CO["conflict"] -->|INVOLVES| AC
        CO -->|RESOLVED_BY| DE["decision"]
        DE -->|SELECTED| AC
        PO["policy"] -->|GOVERNS| DE
        AC -->|TARGETS| CE["cell"]
        CE <-->|NEIGHBOR_OF| CE
    end
    subgraph E["Grafo de estado da rede, um por janela"]
        direction LR
        ST["state"] -->|HAS_CELL| CS["cell_state"]
        CS <-->|NEIGHBOR_OF| CS
        CS -->|HAS_SLICE| SS["slice_state"]
        UE["ue_state"] -->|CONNECTED_TO| CS
        UE -->|IN_SLICE| SS
        UE -->|MEASURES| CS
    end
    DE ==>|OBSERVED| ST
    CS ==>|STATE_OF| CE
```

Descrição: os dois grafos e, nas setas grossas, as duas ligações entre eles.

**O que o grafo de conhecimento relaciona**

| Relação | De → para | O que diz | Quando entra |
| :-- | :-- | :-- | :-- |
| `AFFECTS` | parâmetro → KPI | o controle mexe com esse indicador; dois parâmetros com KPI em comum podem conflitar | na partida |
| `NEIGHBOR_OF` | célula ↔ célula | são vizinhas na topologia do cenário | na partida |
| `PROPOSED` | xApp → ação | quem pediu | com o conflito ou a decisão |
| `TARGETS` | ação → célula | onde, com o parâmetro como atributo | com o conflito ou a decisão |
| `INVOLVES` | conflito → ação | as ações em disputa, incluindo a que já está em vigor | ao detectar o conflito |
| `RESOLVED_BY` | conflito → decisão | qual decisão tratou o conflito | ao decidir |
| `SELECTED` | decisão → ação | o que foi escolhido para envio | ao decidir |
| `GOVERNS` | política → decisão | a política A1 em vigor naquele momento | ao decidir |
| `OBSERVED` | decisão → estado | o estado da rede que a RDL via | ao decidir |

**O que o grafo de estado relaciona**

| Relação | De → para | O que diz |
| :-- | :-- | :-- |
| `HAS_CELL` | janela → célula na janela | as células daquele instante, com carga e ajustes em vigor |
| `STATE_OF` | célula na janela → célula | de qual célula do grafo de conhecimento é a medida |
| `NEIGHBOR_OF` | célula ↔ célula, na janela | vizinhança da configuração |
| `HAS_SLICE` | célula na janela → fatia | vazão, PRBs e atraso por fatia |
| `CONNECTED_TO` | UE → célula na janela | a célula que serve o UE |
| `IN_SLICE` | UE → fatia | a fatia do UE |
| `MEASURES` | UE → célula na janela | a RSRP que o UE mede de cada célula |

**Como os dois se ligam.** São dois pontos: a decisão aponta para a janela que observou (`OBSERVED`), e a célula tem o mesmo identificador nos dois, como `gnb_0`. Com isso, um controle pode ser explicado de ponta a ponta. Exemplo do S8 com a regra em uso (`pr22_S8_B3F_seed18501`, aos 11 s):

1. **Quem pediu:** a ISAC Radar propôs 40 % de cota de PRB para a célula.
2. **Com quem conflitou:** com o teto de 79 % da RANSlicer, já em vigor. É um conflito direto.
3. **Sob qual regra:** o TVS decidiu com a política A1 daquela janela.
4. **O que a rede mostrava:** a eMBB com 147,5 Mb/s e a URLLC com 77,2 Mb/s.
5. **O que saiu:** a cota de 40 % foi escolhida.

**A decisão lê as tabelas, não os grafos.** A tabela parâmetro → KPI e a vizinhança ficam na Percepção (`perception.py`) e nas regras entre células (`inter_cell.py`). São elas que a decisão usa, e são elas que preenchem a parte declarada do grafo na partida. As medidas de vazão vêm direto do KPM. Em 40 execuções do RIC real, com 766 janelas com proposta, a decisão fez **nenhuma consulta e 2.073 escritas** no grafo de conhecimento. Portanto, desligar os grafos não muda a RDL-N1; tirar o conhecimento declarado pode mudar: as regras entre células mudam a decisão em 7 dos 18 cenários do catálogo (§4.5.2). Leem o histórico só a RDL-N2, como contexto do MAPPO, e o modo sob demanda da xApp autônoma (Parte B, §B.3).

**Tamanho e custo por janela**

| Cenário | Células | Fatias | UEs | Relações | Montar (ms) | Gravar (ms) |
| :-- | --: | --: | --: | --: | --: | --: |
| S8 | 1 | 2 | 2 | 10 | 0,10 | 0,45 |
| S1 | 1 | 2 | 17 | 55 | 0,37 | 0,74 |
| S2 | 2 | 4 | 29 | 128 | 0,65 | 1,12 |
| S6 | 4 | 2 | 30 | 70 | 0,54 | 0,91 |

Descrição: medianas do grafo de estado, no RIC real. O S6 tem menos relações que o S2 porque o KPM dele não traz a RSRP das vizinhas. Montar é antes da decisão; gravar é depois do controle. Números de [`rdl_grafos_e_ordem_20261227.json`](../reports/avaliacao/rdl_grafos_e_ordem_20261227.json), pelo [`medir_grafos.py`](../scripts/closed_loop/medir_grafos.py).

**O que os grafos não relacionam:**

- **Recusa sem conflito.** Uma proposta barrada pelos limites físicos, ou pela trava de 1 s, sem disputar com outra, não vira nó. Ela está no registro de recusas (§3.2).
- **O UE de um handover.** A ação guarda a célula e o parâmetro, e não o UE. O UE está no registro da janela.
- **O efeito do controle.** Não há relação entre a decisão e o KPM seguinte. O efeito se vê comparando dois estados.

As próximas partes detalham o grafo de conhecimento, o de estado (§4.5.1) e a diferença entre conhecimento declarado e histórico (§4.5.2).

**Grafo de conhecimento.** Fica em memória, sem dependências externas, e é compartilhado com a Fase 2. A Percepção o preenche com a topologia e o grafo parâmetro → KPI. A `RDLxApp` registra cada conflito e cada decisão; eventos antigos saem com as arestas depois de `RDL_KG_MAX_EVENTS` (padrão 5000). Consulta: `GET /kg` (contagens) e `GET /kg?full=true` (grafo em JSON) na porta 8080. Na Fase 2, `context_features` dá ao MAPPO o histórico de conflitos e decisões por alvo.

**Cópia no SDL.** Depois do despacho, a RDL grava no SDL (DBaaS) os eventos que mudaram: propostas, conflitos e decisões, uma chave `kg:<hash>` por evento, com as arestas dele. Ao voltar de uma queda, ela remonta o grafo a partir dessas chaves. A topologia e o grafo parâmetro → KPI não são gravados, porque vêm da configuração.

| Onde a RDL roda | Grava no SDL | Recarrega na partida |
| :-- | :-- | :-- |
| xApp RDL autônoma e decisor persistente da `kpm-probe` (modo `xapps`) | sim | sim |
| `kpm-probe` no modo `window` (uma decisão por janela) | sim, no espaço da execução | não: cada execução começa com o grafo vazio |
| Simulação nativa e modos `catalog`, `hrdl` e `multicell` | não | não |

Se o SDL falhar, a decisão segue, o erro vai para o log e as mudanças entram na próxima gravação. Os conflitos recarregados levam `restored: true` e mantêm a idade real, para um conflito de antes da queda não contar como recente no roteamento da RDL-N2.

**Custo das consultas (17/12, [01 §C.8.1](01_componentes_e_fluxos.md#c81-etapa-1-o-que-foi-feito)):** o grafo mantém um índice dos conflitos por alvo, e outro em ordem do instante do roteamento, que a RDL-N2 lê para saber se a disputa é recorrente. Os registros da decisão vão ao SDL juntos e, no modo window, depois do fim de decisão.

#### 4.5.1 Grafo de estado da rede

`src/core/state_graph.py`: como a RAN estava no fim de cada janela. O grafo de conhecimento guarda o que a RDL decidiu; este guarda o que ela via ao decidir. **Só registra: nenhuma decisão o consulta**, e um teste confere que as decisões são as mesmas com ele ligado e desligado.

| Nó | Conteúdo | Ligações |
| :-- | :-- | :-- |
| `state` | a janela: execução e instante simulado | `HAS_CELL` às células |
| `cell_state` | carga, número de UEs, teto de PRB, peso, potência, margem do A3 e célula dormindo | `STATE_OF` à célula do grafo de conhecimento, `NEIGHBOR_OF`, `HAS_SLICE` |
| `slice_state` | UEs, vazão, PRBs e atraso da fatia | |
| `ue_state` | fatia, SINR, vazão e atraso do UE | `CONNECTED_TO` (servidora), `IN_SLICE`, `MEASURES` (RSRP por célula) |

As medidas vêm do KPM da janela e os ajustes, do último ACK da RAN. Medida que o KPM não trouxe fica ausente, não vira zero.

**Ligação com a decisão.** No grafo de conhecimento, cada decisão aponta para o estado da janela dela (`decision -OBSERVED-> state`). O nó `state` traz o namespace e a chave do SDL em que o estado está.

| Onde | O que guarda | Quando grava |
| :-- | :-- | :-- |
| Memória da RDL (Near-RT) | o estado atual e os das janelas com decisão | antes da decisão |
| SDL, no namespace da execução | `state:current` e `state:<t_ms>` | depois do fim de decisão, para não atrasar o controle |
| Neo4j (Non-RT) | os estados das janelas com decisão | pelo CronJob, a cada minuto (Parte B, §B.6.1) |

**Consulta:** `GET /state` na porta 8080 (contagens), `GET /state?full=true` (estado atual) e `GET /state?history=true` (janelas com decisão; `since` e `limit` pedem em lotes).

**Configuração:** `rdl.stateGraph: false` no Helm (`RDL_STATE_GRAPH`) desliga. `RDL_STATE_MAX_SNAPSHOTS` (500) limita os estados guardados por execução; acima disso, sai o mais antigo, também do SDL.

**Falha:** um erro ao montar ou gravar o estado não impede a decisão. Ele vai para o evento `state_graph` da kpm-probe, e a gravação é refeita na janela seguinte.

**Conferido no RIC real (2026-12-17):** em duas execuções de uma célula, o estado foi montado nas 39 janelas de cada uma. O histórico da RDL, o Redis e o Neo4j ficaram iguais (10 janelas com decisão por execução), com as decisões ligadas ao estado. Gravar levou 0,5 ms por janela, depois do controle, com 3 a 5 kB (medianas); ler o estado atual do Redis levou 0,3 ms. Números em [01 §C.8.1](01_componentes_e_fluxos.md#c81-etapa-1-o-que-foi-feito).

**Limite:** existe só na decisão por janela (`RC_DECISION=window`), com a RDL no braço. A xApp RDL autônoma e o decisor persistente (modo `xapps`, usado com RAN real) ainda não o montam.

#### 4.5.2 Conhecimento declarado e histórico

O grafo reúne duas coisas de natureza diferente. A primeira é o que se informou à RDL sobre a rede; a segunda, o que ela fez.

| | Declarado | Histórico |
| :-- | :-- | :-- |
| O que é | o que afeta o quê, e quem é vizinho de quem | o que foi pedido, o que conflitou e o que se decidiu |
| De onde vem | configuração: a tabela em `perception.py` e a topologia | da própria execução, janela a janela |
| Quando existe | antes da primeira proposta | só depois de haver propostas |
| Muda durante a execução | não | cresce a cada janela, até `RDL_KG_MAX_EVENTS` |
| Nós | `parameter`, `kpi`, `cell` | `action`, `conflict`, `decision`, `xapp`, `policy` |
| Relações | `AFFECTS`, `NEIGHBOR_OF` | `PROPOSED`, `TARGETS`, `INVOLVES`, `RESOLVED_BY`, `SELECTED`, `GOVERNS` |
| Cópia no SDL | não: volta da configuração | sim |
| A RDL-N1 usa para decidir | sim, pelas tabelas da Percepção, que também preenchem o grafo | não |
| Pergunta que responde | estas duas ações podem conflitar? | por que esta ação foi enviada, e sob qual política? |

Descrição: as duas partes do grafo. As três regras entre células (`HANDOVER_INTO_REDUCED_CELL`, `HANDOVER_PING_PONG`, `NEIGHBOR_SLEEP`) também são conhecimento declarado, mas ficam no código (`inter_cell.py`) e usam a mesma vizinhança que preenche o grafo.

**Exemplo real.** Grafo da execução `nori3_S2_B3_seed9903` (S2 no NORI v3.00, 2026-12-19), guardado em [`grafo_exemplo_nori3_S2_B3_seed9903.json`](../reports/avaliacao/grafo_exemplo_nori3_S2_B3_seed9903.json). O [`figuras_grafo_conhecimento.py`](../scripts/figuras_grafo_conhecimento.py) o lê com o NetworkX, separa as partes e gera a tabela e a figura.

| Parte | Nós | Arestas | Exemplo, tirado do arquivo |
| :-- | --: | --: | :-- |
| declarado | 17 | 24 | `PRB_QUOTA` afeta `DRB.UEThpDl` e `RRU.PrbUsedDl`; `HANDOVER` afeta os mesmos dois; `gnb_0` é vizinha de `gnb_1` |
| histórico | 27 | 43 | aos 6 s, a `traffic_steering` pede handover na `gnb_0`, onde já vale a cota de 25 % pedida pela `qslice` aos 5,6 s |

Descrição: tamanho de cada parte. As células e as políticas aparecem ligadas às ações, por isso a soma dos nós passa dos 42 do grafo.

![Conhecimento declarado e histórico numa execução real do S2](figures/04_grafo_conhecimento/declarado_e_historico.png)

Como as partes se juntam nesse conflito:

1. **O declarado detecta.** A cota e o handover têm dois KPIs em comum, então o par vira um conflito `INDIRECT`.
2. **O EEVS decide.** As duas ações são compatíveis: o handover é enviado, e a cota continua valendo.
3. **O histórico guarda a cadeia:** quem pediu, sobre qual célula, qual conflito, qual decisão e a política A1 em vigor (peso de SLA 0,75 e de energia 0,1).

A cota de 5,6 s entra no conflito dos 6 s porque é o último valor confirmado da célula. Esse valor vem do registro de ações da Percepção, e não de uma consulta ao histórico.

**O que cada parte já mostrou.**

| Uso | Evidência | Relevância |
| :-- | :-- | :-- |
| Auditoria | nas execuções B3, 246 de 246 conflitos têm a cadeia completa e 298 de 298 decisões têm a política A1 | alta: é a contribuição mais segura |
| Tabela parâmetro → KPI | no S1, detectou 203 conflitos indiretos, mas os comandos foram iguais aos do B3K, sem esse conhecimento, nas 5 sementes | explica o conflito, não muda a decisão |
| Regras entre células | mudam a decisão em 7 dos 18 cenários do catálogo; efeito na RAN ainda não medido com a única diferença sendo o conhecimento | alta: é a que pode provar o valor |
| Histórico | a RDL-N1 não o consulta; só encaminha conflitos à RDL-N2 | não serve para validar a Fase 1 |

Descrição: evidência de cada uso. As duas primeiras linhas vêm das execuções válidas da campanha do pré-registro 14 da bancada local (sementes 9901 a 9905), interrompida em 2026-12-21; servem para auditoria, não para comparar braços. A terceira vem do [pré-registro 13, §3](preregistros/13_ablacao_conhecimento_rdl_n1.md#3-o-que-já-se-sabe-decisões-sem-ns-3).

**Hipótese que o grafo pode responder.** Conhecer a vizinhança evita ações incompatíveis entre células, como mandar usuários para uma célula que outra xApp está desligando. É a **H14.2** do [pré-registro 13](preregistros/13_ablacao_conhecimento_rdl_n1.md); a **H14.3** mede o custo em atraso. As duas são relatadas juntas.

### 4.6 Seleção e despacho

Uma ação por alvo é selecionada: o vencedor arbitrado ou, sem conflito, a proposta de maior prioridade (convergentes têm o mesmo valor). A `RDLDecision` é formalizada antes do despacho e cada ação gera um `RIC_CONTROL_REQUEST`.

## 5. Parâmetros controláveis

Catálogo canônico (`src/e2/rc/control_parameter.py`); outros parâmetros são rejeitados (*default-deny*).

| Parâmetro | ID | Faixa | Unidade |
| :-- | :-: | :-- | :-- |
| `PRB_QUOTA` | 1 | 0–100 | % |
| `SCHEDULER_WEIGHT` | 2 | 1–100 | peso |
| `TX_POWER` | 3 | −10 a 43 (ou o máximo anunciado pela capacidade do nó) | dBm |
| `HANDOVER` | 4 | 0–65535 | ID da célula de destino |
| `CELL_STATE` | 5 | 0 (desligada) ou 1 (ativa) | estado |

`CELL_STATE` atende à economia de energia por desligamento de células do GreenRAN (atividade A1.3 da proposta). O E2SM-RC não tem um Control Style padrão para isso; o caminho normativo provável é o E2SM-CCC (Cell Configuration and Control). Por isso não há capacidade padrão registrada: a RDL-N1 decide sobre `CELL_STATE`, mas o despacho falha fechado até que o nó anuncie a capacidade.

## 6. Integração E2

### 6.1 Subscrição E2SM-KPM

`SubscriptionManager` (`src/infrastructure/subscription_manager.py`) usa a API REST do Subscription Manager do O-RAN SC:

1. `POST /ric/v1/subscriptions` com corpo `SubscriptionParams` (`ClientEndpoint` com host e portas, `Meid`, `RANFunctionID`, Event Trigger e Action Definition E2SM-KPM como listas de octetos, `TimeToWait` válido).
2. A resposta só traz o `SubscriptionId`; a xApp fica em `SUBSCRIBING`.
3. O resultado E2 chega por `POST /ric/v1/subscriptions/response` no servidor HTTP da xApp. Com `E2EventInstanceId` > 0 e sem `ErrorCause`, a xApp passa a `READY`; caso contrário, a subscrição é descartada e, sem nenhuma ativa, a xApp vai a `DEGRADED`.

### 6.2 Controle E2SM-RC

`ControlDispatcher.dispatch_control`:

- valida o parâmetro e a capacidade anunciada pelo nó, aloca `RICrequestID` (correlação por nó, RAN Function, requestor e instância) e codifica pelo backend;
- envia por `send_rmr_message` (`src/infrastructure/rmr_transport.py`), que aloca o buffer RMR **com o MEID** do E2 Node. O `rmr_send(payload, mtype, retries)` do `ricxappframe` não define MEID e, sem ele, o E2Term não roteia a mensagem;
- ACK e Failure são correlacionados pela chave completa; RICrequestID duplicado enquanto pendente é rejeitado.

### 6.3 Timeout, falha e rollback

| Evento | Ação |
| :-- | :-- |
| `RIC_CONTROL_ACK` | transação `ACKNOWLEDGED`; a ação passa a ser o estado confirmado (incumbente) |
| `RIC_CONTROL_FAILURE` | transação `FAILED`; **sem rollback** (`NOT_REQUIRED`), pois o E2 Node não aplicou o controle |
| timeout (padrão 5 s) | transação `TIMEOUT`; rollback para o último valor confirmado, se conhecido e dentro dos limites |

O rollback é uma nova transação (RICrequestID próprio, `noAck`) codificada pelo mesmo backend; `SENT_UNCONFIRMED` significa só que o RMR aceitou o envio. Transações finalizadas são removidas após 5 minutos e os históricos têm tamanho máximo.

### 6.4 Codecs

| Codec | Situação |
| :-- | :-- |
| E2AP (`src/e2/e2ap/`) | módulo pycrate reduzido escrito no projeto, não gerado do ASN.1 oficial |
| E2SM-KPM (`src/e2/kpm*`) | codec local; os *golden vectors* foram gerados pelo próprio encoder (validação circular) |
| E2SM-RC (`src/e2/rc_encoder.py`) | **perfil simplificado, não normativo**: falta o CHOICE `controlHeader-Format1` com UEID e os `RANParameter-ValueType`; `ranParameterName` não existe na norma |

Um E2 Node conforme rejeitaria os controles. O NORI oficial usa E2AP/E2SM **v3.01**; a interoperabilidade exige substituir os codecs por código gerado do ASN.1 oficial e validá-los contra implementação independente.

## 7. Observabilidade

| Interface | Porta | Conteúdo |
| :-- | :-: | :-- |
| HTTP (`/health`, `/ready`, `/status`, `/ric/v1/subscriptions/response`, `/kg`, `/state` (na `kpm-probe`), `/rejections`, `/decisions`, `/governance`) | 8080 | saúde, callback do SubMgr, grafo de conhecimento, propostas não atendidas e relatório de governança para o SMO ([doc 02, Parte B](02_modelo_de_decisao_h_rdl.md#parte-b--governança-hierárquica-das-xapps-sob-a-rdl)) |
| Prometheus | 8081 | contadores de KPM, conflitos, resoluções, controles, ACKs, falhas, timeouts, recusas por motivo, adiamentos e caminho crítico |

O `CausalTracker` (`src/observability/causal_tracker.py`) registra propostas, conflitos, decisões e respostas de controle por correlação.

### 7.1 Políticas A1

#### 7.1.1 O que uma política A1 faz

A A1 é a interface pela qual o Non-RT RIC orienta o Near-RT RIC. **A política diz o que priorizar; não escolhe a xApp vencedora nem envia comando à RAN.** A xApp propõe, a rApp ajusta os pesos e as regras, e a RDL decide.

A rApp RO ([`rapps/ro.py`](../rapps/ro.py)) publica a política 20001 com um destes perfis:

| Perfil | Quando | Peso do SLA | Peso da energia | Desligar vizinha |
| :-- | :-- | --: | --: | :-: |
| sem política | padrão da RDL | 0,40 | 0,15 | regra ativa |
| dia | 6h às 22h, sem risco | 0,60 | 0,10 | não |
| noite | 22h às 6h, sem risco | 0,35 | 0,45 | sim |
| SLA em risco | vazão ou atraso da eMBB fora do alvo | 0,75 | 0,10 | não |

A rApp GO ([`rapps/go.py`](../rapps/go.py)) publica a política 20000, de governança: quarentena e teto de prioridade por xApp.

**Exemplo: a mesma disputa em cada perfil.** No S8, a eMBB pede teto de 79 %, e outra xApp, de 40 %. O teto baixo só vence se a nota de SLA dele passar a do alto por esta diferença:

| Perfil | Diferença mínima | O que significa |
| :-- | --: | :-- |
| sem política | 0,16 | vazão e prioridade favorecem o teto alto |
| dia | 0,13 | o SLA pesa mais, e a medida decide com menos |
| SLA em risco | 0,10 | a medida decide com a menor vantagem |
| noite | −0,04 | a energia já favorece o teto baixo |

Descrição: cálculo com os pesos do TVS sobre a disputa da semente 18501, aos 11 s. Dados: [JSON](../reports/avaliacao/rdl_n1_pr22_disputas_20261226.json), gerado por [`disputas_pr22.py`](../scripts/closed_loop/disputas_pr22.py).

**O sentido da nota importa mais que o peso.** Com a regra fixa, a nota favorece o teto alto (0,98 contra 0,82), e dar mais peso ao SLA reforça o erro. Com a regra ajustada, a nota aponta quem perde vazão, e o mesmo peso corrige a cota ([doc 06 §4.9](06_metodologia_e_resultados.md#49-medir-o-atendimento-de-cada-fatia-corrige-o-s8)).

**Nas campanhas com o NORI:**

- **Hora fixa em 2h** ([`values-window.yaml`](../deploy/helm/rapps/values-window.yaml)): toda execução começa no perfil da noite, a qualquer hora do dia.
- **Risco de SLA:** a rApp confere a cada 10 s de relógio se a eMBB recebe menos de 90 % da oferta. No pré-registro 22, o perfil passou a "SLA em risco" entre 5 e 8 s de simulação e ficou assim, menos na S8C.
- **Na S8C, a política reage ao resultado.** Quando a eMBB é bem atendida, volta o perfil da noite: 145 de 195 janelas com a regra ajustada e 93 de 195 com a fixa. É efeito da malha fechada e faz parte da comparação.
- **A prioridade fixa (B2) não usa A1.**

#### 7.1.2 Como a RDL recebe e aplica

O receptor A1-P (`src/interfaces/a1_policy_receiver.py`) valida as políticas e, desde 2026-11-10, está ligado à decisão: a cada criação, atualização ou remoção, a `RDLxApp` aplica a **política efetiva** sobre a configuração de base. A política efetiva é a união das políticas ativas: em cada campo vence o dono de maior precedência do mapa `RDL_A1_FIELD_OWNERS`, e, entre iguais ou em campo sem dono, a escrita mais recente. Escritas concorrentes com valores diferentes são reportadas como conflito entre rApps ([doc 02 §B.5.1](02_modelo_de_decisao_h_rdl.md)). Remover todas as políticas restaura a base. O servidor HTTP só sobe com `A1_RECEIVER_PORT` e só aceita *loopback* (não tem autenticação); serve para testes locais.

**Caminho O-RAN** (`src/interfaces/a1_rmr.py`, doc 01, Parte A): o A1-PMS do Non-RT RIC cria a instância no A1 Mediator, que a entrega à xApp por RMR `A1_POLICY_REQUEST` (20010); a xApp aplica e responde `A1_POLICY_RESPONSE` (20011). Na partida, pede as instâncias existentes com `A1_POLICY_QUERY` (20012). Os tipos são registrados no mediador por `scripts/a1/register_policy_types.py`.

| Tipo | Campo | Efeito |
| :-- | :-- | :-- |
| 20000 `ORAN_RDL_Governance_Policy` | `urllc_priority_boost` (0–50) | soma à prioridade de ações com prioridade ≥ 90 no $s_{prio}$ |
| | `energy_saving_allowed` (bool) | `false` bloqueia `CELL_STATE = 0` no Refinement |
| | `max_cell_prb_limit` (10–100) | teto de `PRB_QUOTA` no Refinement |
| | `cooling_lockout_ms` (100–5000) | intervalo mínimo de controle por alvo |
| | `critical_targets` (lista `xapp:PARAM` ou `*:PARAM`, até 32) | marca alvos como `CRITICAL` (substitui `RDL_CRITICAL_TARGETS` enquanto a política vale) |
| | `critical_control_interval_ms` (20–1000) | intervalo mínimo da classe `CRITICAL` |
| | `xapp_modes` (lista `xapp:MANAGED\|ON_DEMAND\|QUARANTINED`) | modo de supervisão por xApp ([doc 02 §B.3](02_modelo_de_decisao_h_rdl.md)) |
| | `xapp_priority_caps` (lista `xapp:N`) | teto de prioridade por xApp |
| 20001 `GreenRAN_Intent_Policy` | `energy_weight` (0–0,6) | peso de energia no TVS e no EEVS |
| | `sla_weight` (0,1–0,8) | peso de SLA no TVS e de QoS no EEVS |
| | `allow_neighbor_sleep` (bool) | desliga a regra `NEIGHBOR_SLEEP` |
| | `low_power_threshold_dbm` (−10 a 43) | limiar de potência reduzida das regras entre células |
| 20002 `CARDL_Model_Policy` | `marl_enabled` (bool), `min_confidence` (0–1) | só a RDL-N2 (Fase 2) usa: liga o MAPPO e define a confiança mínima; a RDL-N1 armazena e ignora |

O tipo 20001 é o ponto de contato com o rApp RO (ver [`compliance/GREENRAN_UFPA_TESTBED_PROFILE.md`](compliance/GREENRAN_UFPA_TESTBED_PROFILE.md)); os campos são uma proposta a combinar com a equipe do rApp.

## 8. Limitações conhecidas

1. Interoperabilidade E2 não demonstrada; codecs não normativos (seção 6.4).
2. Conflitos entre células: detectados para handover × célula desligada/reduzida, ping-pong e vizinhas dormindo (seção 4.1), sem reverter a incumbente que perde; outros acoplamentos entre células (interferência, balanceamento de carga) não são modelados.
3. Identidade das xApps não autenticada no transporte de propostas.
4. As utilidades TVS/EEVS são regras com pesos fixos, sem calibração experimental publicada.
5. Descoberta E2 (RAN Function Definition) não implementada: no modo estrito a xApp não obtém os IDs de função e permanece fora de `READY`.
6. Políticas A1 ligadas à decisão (seção 7.1), mas o receptor não tem autenticação e o tipo 20001 ainda não foi combinado com o rApp do GreenRAN.

---

## Parte A — Frameworks avaliados e ações críticas fora da janela de 200 ms

Avaliação de 2026-11-10 para o projeto GreenRAN (testbed UFPA).

### A.1 Frameworks e ferramentas

| Framework | O que é | O que acrescentaria | Custo / risco | Recomendação |
| :-- | :-- | :-- | :-- | :-- |
| **O-RAN SC Non-RT RIC — A1 Policy Management Service** ([docs](https://docs.o-ran-sc.org/projects/o-ran-sc-nonrtric-plt-a1policymanagementservice/en/latest/developer-guide.html)) | NBI REST para políticas A1 em todos os Near-RT RICs; charts Helm em `it/dep` (`nonrtric/helm/policymanagementservice`) | o caminho O-RAN real para o rApp RO chegar à RDL (A1-PMS → A1 Mediator → RMR 20010) | um serviço Java no k3s; cabe na bancada | **adotar** (doc 01, Parte A) |
| **SMO completo (ONAP + O-RAN SC)** | orquestração, O1/O2, inventário, rApps, AI/ML workflow | fidelidade ao GreenRAN (Rede-5G-Green com SMO) | dezenas de GB de RAM; só no testbed | **documentar passo a passo** para o testbed (doc 01 §A.4) |
| **NORI** (UFPA/LASSE, já em uso) | ns-3 + 5G-LENA com E2 real para o Near-RT RIC do O-RAN SC | já é a bancada E2 do projeto | atraso de aplicação do Control (achado 36), KPM limitado (achados 30–31) | **manter**; propor upstream o ACK do RC (achado 26) |
| **ns-O-RAN** (Mavenir/Northeastern, [artigo](https://deepai.org/publication/ns-o-ran-simulating-o-ran-5g-systems-in-ns-3)) e seu ambiente Gym | ns-3 (mmWave/LTE) ligado ao RIC; Gym para DRL | ambiente Gym de referência para comparar o MAPPO | pilha diferente da do projeto (ns-3-mmwave, não 5G-LENA) | **referência metodológica**; não trocar a pilha |
| **OpenRAN Gym / ColO-RAN / SCOPE** ([artigo](https://arxiv.org/pdf/2207.12362)) | coleta de dados, RIC leve e teste de xApps em Colosseum, Arena, POWDER | transferência simulação → testbed real | depende de Colosseum/PAWR (EUA) | **referência**; útil se houver acesso a testbed PAWR |
| **dApps** (Lacava et al., [arXiv 2501.16502](https://arxiv.org/pdf/2501.16502v2); O-RAN nGRG, [relatório v2.0](https://mediastorage.o-ran.org/ngrg-rr/nGRG-RR-2025-05-dApps%20Architecture%20and%20Interfaces-v2.0.pdf)) | aplicações na DU/CU com interface E3, laço < 1 ms, código aberto sobre OAI | o caminho para ações críticas que não podem esperar a janela (seção 2) | ainda não é especificação O-RAN; exige OAI | **adotar como alternativa para ações críticas** se o testbed usar OAI |
| **QACM** (Wadud et al., IEEE TGCN 2024, [arXiv 2405.07324](https://arxiv.org/pdf/2405.07324)) e o CMF de [arXiv 2305.07117](https://arxiv.org/pdf/2305.07117) | mitigação de conflitos maximizando xApps com QoS atendida | baseline da literatura para comparar com TVS/EEVS e MAPPO | sem código público confirmado; reimplementação | **adotar como baseline B4** (reimplementado e declarado como tal) |
| **Mitigação por escalonador A2C** ([arXiv 2504.06867](https://arxiv.org/html/2504.06867v3)) | reconcilia ações de xApps por aprendizado, sem treino conjunto das xApps | comparação direta com o MAPPO da RDL-N2 | reimplementação | **referência** para a Fase 2 |
| **NTN no ns-3** (Sandri et al., TR 38.811, [WNS3 2023](https://www.nsnam.org/workshops/wns3-2023/04-sandri-slides-wns3-2023.pdf)) | modelos de propagação NTN | S9 (NTN) e o caso Skylo/direct-to-cell do GreenRAN | **já presente** no ns-3.48 instalado (`ThreeGppNTN*PropagationLossModel`) | **usar** na reconstrução do S9 |
| **NR V2X do 5G-LENA** ([v1.0](https://5g-lena.cttc.es/blog/26/)) | sidelink NR (Mode 2) | V2X real para o S11 | ramo separado (`nr-v2x-dev`) sobre ns-3 com patch (3.42); incompatível com a pilha nativa 3.48 | **não adotar agora**; S11 reconstruído com Uu (gNBs na rodovia) e handover |
| **Módulo de energia do ns-3** (`BasicEnergySource`) | fonte de energia com consumo | bateria do UAV (S10) e nós rurais (GreenRAN) | presente no ns-3.48 | **usar** no S10 |
| **NetworkX** | grafos em Python | grafo de conhecimento | já é dependência comum | **não necessário**: o grafo da RDL é implementado sem dependência externa (doc 02) |

### A.2 Ações críticas que não podem esperar a janela de 200 ms

#### A.2.1 Antes de 2026-11-10

Uma proposta com prioridade ≥ 80 antecipava o fechamento da janela de 200 ms, mas passava pela arbitragem do lote inteiro.

#### A.2.2 Classes de urgência (implementado)

Critérios e tratamento no §3.1. Garantias do caminho rápido `CRITICAL`:

- **Safety Guard e arbitragem valem.** Duas críticas no mesmo alvo são decididas pelo TVS.
- **Intervalo mínimo próprio** de 100 ms no alvo, e não de 1000 ms.
- **Cota por xApp:** 5 críticas por segundo; o excedente vira `URGENT`.
- **Limite:** o que domina o tempo até a RAN é o E2. Uma ação abaixo de 10 ms não cabe no Near-RT RIC.

#### A.2.3 Alternativas fora da RDL

| Camada | Mecanismo | Escala de tempo | Quando usar |
| :-- | :-- | :-- | :-- |
| **DU/CU — dApp** | lógica na própria DU (E3), com limites fixados pela RDL ou pelo rApp | < 1 ms a 10 ms | preempção URLLC, ajuste de escalonador por slot, desligamento de *layer* quando o tráfego some; ações que precisam do estado do slot |
| **DU — guarda local no escalonador** (RAN-CodeUpdates) | piso garantido de PRB para a fatia crítica, aplicado pelo escalonador antes de qualquer Control | por TTI | garantir que nenhum Control da RDL derrube a fatia crítica abaixo do mínimo; a RDL só ajusta acima do piso |
| **Near-RT RIC — E2SM-RC Policy/Insert** | a xApp instala uma política no nó E2 (Style de Policy) ou é consultada por Insert, e o nó decide no evento | ms (no nó) | regras do tipo "se a fatia URLLC passar de X ms, aplique Y" sem ida e volta à xApp |
| **Near-RT RIC — xApp de emergência dedicada** | xApp separada, só para eventos críticos, com prioridade de RMR | 10–100 ms | quando a ação crítica é rara e precisa de lógica própria; a RDL a trata como incumbente de alta prioridade |
| **Non-RT RIC — A1 / rApp** | política que pré-autoriza ações críticas (lista de parâmetros e faixas) e define os pisos da DU | > 1 s | configurar o que é crítico, não executá-lo |

**Recomendação para o GreenRAN:**

1. Caminho rápido `CRITICAL` na RDL, para não depender de nada novo no testbed.
2. Piso de PRB da fatia crítica no escalonador da DU, junto com as atividades 1.1 e 1.2.
3. dApp, se o testbed usar OAI, para ações abaixo de 10 ms (por exemplo, desligar *layer* SDM quando a carga zera).

#### A.2.4 Propostas que não cabem na janela: registro, aviso e adiamento (implementado)

Descrito no §3.2. **Princípio:** guardar para consultar, sempre; executar depois, só com validade curta e nova avaliação. Uma proposta que perdeu a arbitragem não volta sozinha: quem decide repropor é a xApp, com dados novos.

#### A.2.5 Acima de 1000 ms: Non-RT RIC e SMO

Com a histerese de 1000 ms, a RDL está no teto do Near-RT RIC. Ficam no rApp, por política A1, a intenção com horizonte maior que 1 s, o que é crítico (`critical_targets`, intervalos mínimos) e o aprendizado sobre os conflitos (lendo `GET /rejections` e as métricas Prometheus). A exportação ativa para o SMO (O1/VES ou R1) não existe.

#### A.2.6 xApps fora do "guarda-chuva" da RDL (implementado em 2026-11-11)

Uma xApp que manda RIC Control (12040) direto ao E2Term passa por fora da RDL. A governança da [Parte B](#parte-b--governança-hierárquica-das-xapps-sob-a-rdl) trata isso em quatro níveis. Para as xApps do próprio projeto, bastam o nível 1 e as propostas por RMR 30000; a interceptação serve para xApps prontas de terceiros.

---

## Parte B — Governança hierárquica das xApps sob a RDL

Implementado em 2026-11-11 (achado 62 de [`07`](07_certificacao_e_achados.md)). Cada nível cobre o que o anterior não alcança. O quinto aspecto trata do conflito entre **rApps** (§B.5.1).

| Nível | Onde atua | Mecanismo | Escala de tempo | Código |
| :-: | :-- | :-- | :-- | :-- |
| 1 | plataforma (Kubernetes + RMR) | registro de xApps, descritores, NetworkPolicy e tabela de rotas | implantação | `src/governance/xapp_registry.py`, `deploy/helm/ric-governance` |
| 2 | Near-RT RIC (RMR) | interceptação por rota do RIC Control de xApps de terceiros | ms | `src/governance/interception.py` |
| 3 | Near-RT RIC (KPM) | conflito implícito: KPM incoerente com a ação confirmada | segundos | `src/core/implicit_conflict.py` |
| 4 | Non-RT RIC / SMO | rApp GO (governança): quarentena e teto de prioridade por A1, recomendação de retirada | segundos a minutos | `rapps/go.py` |
| 5.º aspecto | A1 (entre Non-RT e Near-RT) | dono e precedência por campo da política A1; conflito entre rApps detectado e reportado | a cada escrita A1 | `src/interfaces/a1_policy_receiver.py` |

![Arquitetura da governança em quatro níveis](figures/01_arquitetura_e_modelagem/governanca_4_niveis_arquitetura.svg)

O teto de prioridade é aplicado antes da classificação de urgência. `ON_DEMAND` sem disputa pula só a janela.

![Caminho de uma proposta pelas verificações da governança](figures/01_arquitetura_e_modelagem/governanca_caminho_da_proposta.svg)

### B.1 Nível 1 — plataforma: a RDL é o único caminho de RIC Control

**Registro de xApps** (`RDL_XAPP_REGISTRY`, exemplo em [`configs/xapp_registry.example.json`](../configs/xapp_registry.example.json)). Para cada xApp:

- `sources`: expressões regulares para a origem RMR do remetente (`hostname:porta`);
- `mode`: modo de supervisão (seção 3);
- `max_priority`: teto de prioridade;
- `intercept_requestor_ids` e `default_priority`: dados para o nível 2.

Como o registro decide se uma proposta entra:

- **Modo estrito (`O_RAN_INTEROP`):** a proposta só entra se a xApp está registrada e a origem confere. Sem registro configurado, toda proposta externa é descartada, como antes.
- **Fora do modo estrito:** xApps não registradas são aceitas, como na bancada. Uma origem que contradiz o registro é recusada.
- **Toda recusa** é registrada como `UNAUTHORIZED` (`GET /rejections`).

**Por que a NetworkPolicy é necessária.** A origem RMR pode ser declarada pelo próprio remetente (`RMR_SRC_ID`), e uma xApp pode forjar a própria tabela de rotas. O registro, sozinho, não basta. O chart [`deploy/helm/ric-governance`](../deploy/helm/ric-governance) instala:

| Objeto | Efeito |
| :-- | :-- |
| `NetworkPolicy e2term-rmr-data-rdl-only` (ricplt) | a porta RMR de dados do E2Term (38000) só aceita a plataforma (ricplt), a RDL e a kpm-probe da bancada; o E2 Setup (SCTP 36422), as métricas e o namespace do NORI (`ricsim`) continuam abertos |
| `NetworkPolicy rdl-rmr-data-proposers-only` (ricxapp) | a porta RMR de dados da RDL (4560) só aceita a plataforma e os pods com o rótulo `rdl.governance/proposer: "true"`, que os charts das xApps de referência agora aplicam. Desde 2026-11-13, a rota RMR (4561) só aceita o namespace da plataforma, e as portas HTTP (8080, sem autenticação: `/governance`, `/rejections`, `/decisions`, `/kg`) e de métricas (8081) só aceitam `rdlPolicy.httpAllowedNamespaces` (padrão: `ricplt`, `ricxapp`, `nonrtric`, `monitoring`); `rdlPolicy.restrictHttp=false` volta ao comportamento anterior. Verificado só com `helm template`. O rótulo de proponente é atribuído por quem implanta a xApp: a identidade forte continua dependendo do registro e da autenticação do transporte (pendência 5 de `docs/07`) |
| `ConfigMap rdl-governance-routes` | tabela de rotas RMR (`RMR_SEED_RT`): 30000 → RDL, 30001 → xApps proponentes, 12040 de cada xApp interceptada → RDL, 12040 da RDL → E2Term |

O descritor da RDL ([`configs/xapp_descriptor.json`](../configs/xapp_descriptor.json)) é o único que declara `RIC_CONTROL_REQ` em `txMessages`. Ele também recebe `RIC_CONTROL_REQ`, por causa da interceptação.
O descritor da RDL ([`configs/xapp_descriptor.json`](../configs/xapp_descriptor.json)) é o único que declara `RIC_CONTROL_REQ` em `txMessages`. A kpm-probe da bancada embute o RDL-N1 e está na lista de controladores autorizados (`ricxapp.e2Controllers`). No modo catálogo, as propostas nascem dentro do processo dela e não passam pelo registro de xApps.

**Verificado no cluster da bancada** (k3s, O-RAN SC Release I), em 2026-11-11:

| Origem → E2Term:38000 | Sem a política | Com a política |
| :-- | :-: | :-: |
| kpm-probe (ricxapp, autorizada) | aberta | aberta |
| a1pms-osc-adapter (nonrtric, não autorizada) | aberta | **recusada** (`ConnectionRefused`) |

O controlador de NetworkPolicy do k3s (kube-router) aplica a regra. **Não verificado:** o E2 Setup do NORI com a política ativa. A regra libera o namespace `ricsim` inteiro justamente para não depender de a implementação reconhecer SCTP.

### B.2 Nível 2 — interceptação por rota (xApps de terceiros)

Para xApps que não podem ser alteradas, uma rota com remetente (`mse|12040,<origem>|-1|<RDL>`) entrega o RIC Control Request delas à RDL em vez do E2Term. A RDL então:

1. Decodifica o E2AP e o E2SM-RC. Formatos entendidos:
   - E2SM-RC v03.01 do NORI, Style 2 / Action 6 (cotas por fatia → `PRB_QUOTA` com o teto da SST 1);
   - o perfil próprio da RDL (um parâmetro por mensagem).
   Outros formatos recebem Failure.
2. Cria a proposta com a identidade e a prioridade do registro (`intercept_requestor_ids`). Um RICrequestorID desconhecido recebe Failure e entra no registro como `UNAUTHORIZED`.
3. Arbitra a proposta como qualquer outra. Se ela vence, a RDL envia o controle ao nó com o próprio RICrequestID.
4. Responde à xApp por *return to sender*, com o RICrequestID e o RANfunctionID que ela usou:
   - **Acknowledge**, quando o nó confirma o controle da RDL;
   - **Failure** (Cause `ricRequest / control-failed-to-execute`), quando a proposta é recusada, o nó falha ou o tempo esgota;
   - **Failure** com Cause `unspecified`, depois de 10 s sem desfecho.

**Verificado** com RMR simulado (`tests/unit/test_governance.py`). **Não verificado** com RMR real, uma xApp de terceiros e uma rota de remetente no RtMgr.

### B.3 Supervisão sob demanda: gerenciar uma xApp só quando é preciso

Cada xApp tem um modo, definido no registro ou na política A1 20000 (`xapp_modes`):

| Modo | Tratamento |
| :-- | :-- |
| `MANAGED` (padrão) | toda proposta passa pela janela de decisão |
| `ON_DEMAND` | a proposta é decidida **na chegada, sozinha** (Safety Guard e intervalo mínimo valem). Vai para a janela só quando há disputa: outra xApp propôs para o mesmo nó ou para um vizinho nos últimos `RDL_ON_DEMAND_LOOKBACK_S` (2 s), há proposta pendente nesses nós ou o grafo registra conflito recente no alvo |
| `QUARANTINED` | toda proposta é recusada como `UNAUTHORIZED` |

**Para que serve o `ON_DEMAND`.** Uma xApp que raramente disputa recursos não paga a espera da janela. Quando aparece concorrência, a RDL a trata como `MANAGED` enquanto a disputa durar. A decisão sai com `reason = ON_DEMAND`. Ligar e desligar a própria xApp é papel do SMO.

**Teto de prioridade** (`max_priority` no registro, `xapp_priority_caps` na A1). A proposta é rebaixada ao teto, e a prioridade pedida fica em `requested_priority`. Um teto abaixo de 95 impede a xApp de usar o caminho crítico pela prioridade.

### B.4 Nível 3 — conflito implícito

Comparação com as outras detecções de anomalia do projeto (AD original e AD emulado): [doc 08, Parte A](08_malha_fechada.md#parte-a--detecção-de-anomalias-no-projeto).

A RDL confere cada relatório KPM contra as ações que o nó confirmou:

| Ação confirmada | Violação |
| :-- | :-- |
| `CELL_STATE = 0` | vazão DL > 0,5 Mb/s ou PRBs em uso |
| `PRB_QUOTA = q` | fatia SST 1 com mais de q + 10 % dos PRBs (só quando o KPM traz a fatia: `sst1_prb_share_pct`) |

Para não confundir transitório com conflito, a verificação começa `RDL_IMPLICIT_GRACE_S` (2 s) depois do ACK. A violação precisa se repetir em `RDL_IMPLICIT_PERSISTENCE` (3) relatórios seguidos, e cada episódio gera um único achado.

O achado vira `ConflictType.IMPLICIT`. Ele fica no grafo de conhecimento, nas métricas (`rdl_implicit_conflicts_total`) e no relatório `GET /governance`, com uma lista de suspeitas:

- xApps interceptadas ou que propuseram para o nó nos últimos 30 s;
- ou `out-of-band`, se não houver nenhuma.

`TX_POWER`, `SCHEDULER_WEIGHT` e `HANDOVER` ficam sem verificação: o KPM disponível não mede potência nem célula servidora por UE.

### B.5 Nível 4 — Non-RT RIC / SMO

`GET /governance` (porta 8080) devolve:

- recusas por motivo e por xApp;
- conflitos implícitos;
- rebaixamentos de ações críticas por xApp;
- o registro, com os modos efetivos;
- interceptações pendentes;
- o estado da janela.

O [`rapps/go.py`](../rapps/go.py) lê esse relatório e aplica regras fixas:

| Evidência | Ação |
| :-- | :-- |
| ≥ 5 recusas `SAFETY` | `QUARANTINED` |
| ≥ 20 recusas `UNAUTHORIZED` | `QUARANTINED` |
| ≥ 10 ações críticas acima da cota | teto de prioridade 94 |
| xApp registrada suspeita de conflito implícito | `QUARANTINED` e candidata à retirada |
| xApp fora do registro suspeita | recomendação de retirada |
| `out-of-band` | investigação pelo operador |

As ações sobre a RDL saem numa única instância A1 20000 (`rdl-governance`), publicada no A1-PMS. A retirada (`DELETE /ric/v1/xapps/{nome}` no AppMgr) só acontece com `--undeploy`; sem isso, a recomendação é só impressa. **Sair da quarentena é decisão do operador.** Perder arbitragem não é falta: o rApp não pune quem perde.

#### B.5.1 Quinto aspecto: conflito entre rApps na política A1

Dois rApps, ou um rApp e o operador, podem escrever o mesmo campo da política A1 (achado 64; relatório [`reports/avaliacao/relatorio_tecnico_rapps_governanca_20261111.md`](../reports/avaliacao/relatorio_tecnico_rapps_governanca_20261111.md)).

**Mapa de donos** (`RDL_A1_FIELD_OWNERS`, exemplo em [`configs/a1_field_owners.example.json`](../configs/a1_field_owners.example.json)):

- **Formato:** para cada tipo e campo, uma lista de padrões (glob) de `policy_instance_id`, em ordem de precedência.
- **Identidade:** o A1 Mediator repassa à xApp só o ID da instância, que é o `policy_id` dado pelo rApp no A1-PMS, e não o serviço do A1-PMS. Por isso o dono é identificado pelo ID da instância. Convenção: instâncias do operador começam com `operator`.

| Situação | O que a RDL faz |
| :-- | :-- |
| instância fora da lista de donos escreve o campo | recusa a instância inteira (`put_policy` falso; resposta A1 20011 com `status = ERROR` e o motivo, o que deixa a política `NOT_ENFORCED` no A1-PMS) |
| dois donos escrevem o mesmo campo | vence o de maior precedência (o primeiro da lista), mesmo que tenha escrito antes; entre donos de mesma precedência, a escrita mais recente |
| campo fora do mapa | livre; vale a escrita mais recente, como antes |
| duas instâncias com valores diferentes no mesmo campo | **conflito entre rApps**: aparece em `GET /governance` (`rapp_conflicts`: campo, regra aplicada, vencedor, valor efetivo e escritores em ordem de precedência), no log e em `rdl_a1_field_conflicts` |
| a instância vencedora é removida | a próxima na precedência passa a valer; o conflito some se sobrar um só valor |

O rApp GO (governança) transforma cada `rapp_conflicts` numa recomendação `RESOLVE_A1_FIELD_CONFLICT` para o operador. Ele não decide quem fica: a RDL já aplica a precedência, e mudar o mapa de donos é decisão de operação.
O rApp GO (governança) transforma cada `rapp_conflicts` numa recomendação `RESOLVE_A1_FIELD_CONFLICT` para o operador. **Limite:** a identidade é o ID da instância, que o próprio rApp escolhe; isso só se fecha no SMO, com a autorização da R1 (CAPIF).

### B.6 Onde ficam o estado e o grafo

| Pergunta | Resposta |
| :-- | :-- |
| O dbaas (Redis) é do Near-RT ou do Non-RT? | Do **Near-RT RIC**: o `dbaas` roda no namespace `ricplt` e é o SDL das xApps. O Non-RT RIC (A1-PMS) tem banco próprio, desligado na bancada. |
| O modo catálogo fica no dbaas? | **Não.** O cenário e o baseline da kpm-probe ficam em arquivos no volume dela (`/data/rdl_scenario`, `/data/rdl_baseline`). No modo `O_RAN_INTEROP`, a RDL grava no SDL (dbaas) os pedidos de controle, as decisões e as recusas (`rejection:<id>`). |
| Onde atua o grafo de conhecimento próprio? | Dentro da RDL, no Near-RT RIC: em memória, escrito a cada decisão, lido pela RDL-N2 e pelo modo sob demanda, e exposto em `GET /kg`. Uma cópia dos eventos fica no SDL, para a RDL remontar o grafo depois de uma queda (seção 4.5 da Parte A). |
| E o grafo de estado da rede? | Também no **Near-RT RIC**: na memória da RDL, com cópia no SDL depois de cada janela (seção 4.5.1 da Parte A). O estado muda a cada janela, e quem decide precisa dele na hora. Ao Non-RT vão só os estados das janelas com decisão, para o histórico no Neo4j. |
| A governança e o treino leem o Neo4j? | **Não.** Os rApps GO e RO leem `GET /governance` da RDL, e o treino da RDL-N2 usa os registros das execuções. O Neo4j é histórico para consulta. |
| Onde atua o NetworkX? | **Fora do laço de decisão:** análise do grafo exportado (centralidade, componentes, caminhos de conflito) num notebook, num teste ou no rApp (`src/core/kg_export.py: to_networkx`; extra `kg`). |
| Onde atua o Neo4j? | **No SMO / Non-RT RIC:** histórico persistente, que sobrevive ao reinício da RDL e é consultado pelos rApps. A RDL não depende dele. Um banco de grafos externo no caminho de cada decisão poria latência de rede dentro da janela de 200 ms. Na bancada, roda pelo chart `kg-neo4j` (seção 6.1); para uma exportação avulsa, há `scripts/kg/export_kg.py` (Cypher para `cypher-shell`, ou gravação direta com `--neo4j-uri` e senha em `NEO4J_PASSWORD`). |

#### B.6.1 Histórico no Neo4j: chart `kg-neo4j`

O chart [`deploy/helm/kg-neo4j`](../deploy/helm/kg-neo4j) instala, no namespace do SMO (`nonrtric` na bancada):

| Objeto | Função |
| :-- | :-- |
| Deployment `kg-neo4j` | Neo4j 5.26 Community: heap de 256 MiB, page cache de 64 MiB, limite de 768 MiB; `emptyDir` por padrão (`neo4j.persistence.enabled=true` usa PVC `local-path`) |
| Secret `kg-neo4j-auth` | senha do usuário `neo4j`, gerada na primeira instalação e mantida nas atualizações |
| CronJob `kg-neo4j-export` | a cada minuto, lê `GET /kg?full=true` da RDL e grava pela API HTTP transacional do Neo4j. Usa `python:alpine` e só a biblioteca padrão; o script é `files/export_kg_job.py`, com os mesmos comandos de `src/core/kg_export.py`, o que um teste garante |
| (o mesmo CronJob) | lê também `GET /state?history=true` e grava os estados da rede das janelas com decisão (seção 4.5.1 da Parte A), em lotes de 10 janelas. A marca `exported` evita reenvio; uma fonte sem `/state` fica só com o `/kg` |
| `kg-test-source` (opcional) | para a bancada sem RDL implantada: serve um grafo gravado por `scripts/kg/dump_catalog_kg.py`, produzido pelo RDL-N1 real decidindo o catálogo (sem ns-3). Não é evidência experimental, e as células de cenários diferentes se fundem |

```bash
python scripts/kg/dump_catalog_kg.py --out kg_catalogo.json
helm upgrade --install kg-neo4j deploy/helm/kg-neo4j -n nonrtric --set testSource.enabled=true --set-file testSource.kgJson=kg_catalogo.json
# com a RDL implantada: sem testSource; o CronJob lê GET /kg da RDL na kpm-probe (service-ricxapp-kpm-probe-http.ricxapp:8080,
# docs/04 §A.6.1); com a xApp RDL autônoma: --set source.url=http://service-ricxapp-iqos-xapp-rdl-http.ricxapp:8080
```

**Verificado em 2026-11-11:** a primeira exportação gravou 531 nós e 1016 arestas em 8,3 s, e a seguinte não duplicou nada. O Neo4j ocupou 376 MiB.

**Limites:** um evento que entra e sai da RDL entre duas exportações não chega ao Neo4j. Nada é apagado, e com `emptyDir` o histórico se perde quando o pod é recriado.

### B.7 Configuração

| Variável | Padrão | Efeito |
| :-- | :-- | :-- |
| `RDL_XAPP_REGISTRY` | — | arquivo JSON do registro |
| `RDL_ADAPTIVE_WINDOW` | `true` (desde 2026-11-11) | janela adaptativa; `false` volta à janela fixa de 200 ms |
| `RDL_ON_DEMAND_LOOKBACK_S` | 2,0 | quanto tempo uma disputa mantém a xApp `ON_DEMAND` na janela |
| `RDL_IMPLICIT_GRACE_S` | 2,0 | período de graça do conflito implícito |
| `RDL_IMPLICIT_PERSISTENCE` | 3 | persistência do conflito implícito |
| `RDL_A1_FIELD_OWNERS` | — | mapa de donos e precedência por campo da A1 (seção 5.1) |

Na política A1 20000, os campos `xapp_modes` (lista `xapp:MODO`) e `xapp_priority_caps` (lista `xapp:N`) sobrepõem o registro enquanto a política vale.

---

## Parte C — Calibração dos pesos da arbitragem (TVS/EEVS) com dados

> **Situação (2026-12-15): desenho, não executado.** A etapa A (campos `scope`, `slice_sst` e `ratio_kind`, guarda de SLA e motivo `SLA_PROTECTION`) foi implementada no ramo `campos-escopo-sla-protection` (`723b2120`, 2026-11-13), fora do `main`. Em 2026-12-23, o termo de vazão medido no KPM, sem a curva, entrou como opção desligada ([pré-registro 18](preregistros/18_correcoes_rdl_n1.md)). A etapa B não foi executada: a RDL usa os pesos padrão de `src/core/reasoning.py`. O EEVS aditivo é o padrão desde a campanha 10 (achado 66).
>
> O desenho detalhado, de 2026-11-12, está no histórico do git (commit `9b153425`). Por decisão do autor, o pré-registro 13 roda em malha fechada, e a enumeração da etapa B tem de ser revista antes do registro.

### C.1 Decisões

1. **Corrigir a raiz semântica antes dos pesos** (etapa A). No S8, o termo de vazão do TVS ordena as opções ao contrário da vazão total medida.
2. **O peso de energia é preferência do operador** e chega por A1. A calibração o fixa e ajusta só os demais.
3. **Objetivo:** o menor arrependimento máximo entre os cenários. Segurança e proteção da fatia crítica são restrições, não termos ponderados. Desempate pela maior margem.
4. **Calibração e avaliação com sementes e cenários separados.**

### C.2 O problema, com números

#### C.2.1 A decisão do S8 e o que ela custou

Margem do TVS no S8 com os pesos padrão (`artigos/dados/insights/p1_tvs_s8_decomposicao.csv`, calculado com a classe `Reasoning` real):

| Termo | xSlice (teto eMBB 25 %, prio. 90) | eMBB (teto eMBB 80 %, prio. 60) | Diferença ponderada |
| :-- | --: | --: | --: |
| SLA | 0,85 | 0,75 | +0,0400 |
| vazão | 0,25 | 0,80 | −0,1375 |
| energia | 0,833 | 0,467 | +0,0550 |
| estabilidade | 0,90 | 0,90 | 0 |
| prioridade | 0,90 | 0,60 | +0,0300 |
| **U_TVS** | 0,7075 | 0,7200 | **−0,0125** |

O xSlice passaria a vencer com `w_sla` ≥ 0,47, `w_throughput` ≤ 0,23, `w_energy` ≥ 0,18 ou `w_priority` ≥ 0,14. O `urllc_priority_boost` não vira a decisão.

Efeito medido com E2 real (pré-registro 07, 30 pares):

| Baseline | Cotas eMBB/URLLC | eMBB (Mb/s) | URLLC (Mb/s) | Total (Mb/s) |
| :-- | :-: | --: | --: | --: |
| B0, B2 | 25/75 | 95,24 | 151,49 | 246,73 |
| B1, B3 | 80/20 | 151,49 | 76,45 | 227,93 |

O B3 entregou 18,79 Mb/s a menos no total e metade da vazão da URLLC.

#### C.2.2 As políticas do rApp não resolvem, e uma delas acerta pelo motivo errado

Margem do S8 com os valores de `rapps/ro.py`:

| Política A1 do rApp | `w_sla` | `w_energy` | Margem (xSlice − eMBB) | Vence |
| :-- | --: | --: | --: | :-- |
| nenhuma (padrão) | 0,40 | 0,15 | −0,0125 | eMBB |
| `DAY` | 0,60 | 0,10 | −0,0108 | eMBB |
| `NIGHT` | 0,35 | 0,45 | +0,0925 | xSlice |
| `NIGHT` com energia prioritária | 0,35 | 0,55 | +0,1292 | xSlice |
| SLA em risco | 0,75 | 0,10 | +0,0042 | xSlice |

De dia, a política que dá mais peso ao SLA ainda escolhe o eMBB. À noite, o xSlice vence pelo termo de energia, que supõe menos PRBs ativos; no NORI, as duas opções somam 100 % dos PRBs.

### C.3 Diagnóstico: a raiz semântica

A mesma ação `PRB_QUOTA` significa coisas diferentes conforme o backend, e o `XAppAction` não diz qual:

| Backend | O que `PRB_QUOTA = v` faz | Onde |
| :-- | :-- | :-- |
| ns-3 nativo (S\*, G\*) | máscara de RBG da **célula inteira**: v % dos RBGs para todos os UEs | `RdlActuation::Apply`, `simulations/ns3/rdl-nr-common.h` (`SetDlNotchedRbgMask`) |
| NORI (S8, malha fechada) | teto **da fatia eMBB** = v, e a URLLC recebe 100 − v | `quotas_for`, `src/closed_loop/hrdl_slice_loop.py` |

Os escores supõem que um valor maior é mais recurso para todos. Isso vale na célula inteira do ns-3 e erra na cota por fatia, nos termos de vazão, SLA e energia. Nenhum vetor de pesos faz a decisão certa pelo motivo certo.

### C.4 Etapa A: modelo de efeito por fatia

- **Esquema:** campos opcionais `scope` (`cell` ou `slice`), `slice_sst` e `ratio_kind` (`max`, `min` ou `dedicated`), com padrão declarado no perfil de backend.
- **Efeito previsto:** a vazão de cada fatia sai da curva teto → vazão medida no NORI (`slice_cap_curve_v5.json`, fora do repositório, sha256 `d7c2f54e…8282d`). No teto de 25 %, fora da amostra, o erro foi de −0,025 % (n = 64). A curva vale só na condição calibrada (100 MHz, 300 Mb/s); a transferência para 50 MHz foi refutada (H6.4).
- **Guarda de SLA:** uma candidata que leva uma fatia com SLA abaixo do requisito é inelegível se outra o mantém. A recusa sai como `SLA_PROTECTION`, e não como `LOST_ARBITRATION`.
- **Sem curva válida:** valem os escores atuais, com `effect_model: "heuristic"` no log.
- **Previsão para o S8:** a margem passaria de −0,0125 para **+0,244** a favor do xSlice. São os mesmos dados que motivaram a correção, e por isso não testam a generalização.

### C.5 Etapa B: calibração dos pesos

O script `scripts/calibration/decision_regions.py` e a saída `experiments/calibration/weights/weights_selection.json` ainda não existem.

- **O que se calibra:** os pesos do TVS e do EEVS, menos os de energia.
- **Método:** em malha aberta, a decisão é constante por partes nos pesos. As regiões são enumeradas por programação linear, e cada cronograma distinto é medido no ns-3.
- **Seleção:** elegível pelas restrições (nenhuma ação insegura; no S8, cronograma 25/75), menor arrependimento, maior margem e menor distância aos pesos padrão. Sem elegível, os pesos padrão ficam.
- **Limites:** várias regiões produzem os mesmos cronogramas e são indistinguíveis. As regiões valem para as propostas fixas do catálogo; em malha fechada, o mapa muda com o estado.

### C.6 O que reaproveitar da Fase 2

A curva e a verificação de sha256 (`cardl/marl/calibration.py`) e o protocolo de seleção (`cardl/marl/select.py`). A política MAPPO e o ambiente de treino não servem como substituto do ns-3.

### C.7 Etapas

Implementar a etapa A, mapear as regiões, medir os cronogramas novos, escolher os pesos, registrar o pré-registro 13 e avaliar.

### C.8 Lista de correções (divergências achadas)

| # | Onde | Divergência | Proposta |
| :-: | :-- | :-- | :-- |
| C18.1 | `src/rdl_xapp.py`, `_apply_a1_policy` | `sla_weight` escreve `w_sla` **e** `w_qos_ind`, e `energy_weight` escreve `w_energy` **e** `w_energy_ind`. TVS e EEVS têm escalas e termos diferentes (o EEVS subtrai violações), então o mesmo número não significa o mesmo nos dois | campos A1 separados, ou multiplicadores relativos aos pesos de base |
| C18.2 | `Reasoning.apply_policy` | não renormaliza: com `DAY`, a soma do TVS é 1,15, e margens de políticas diferentes não são comparáveis | renormalizar os pesos não fixados, ou documentar que a escala muda |
| C18.3 | `Reasoning._calculate_action_scores` (`PRB_QUOTA`) | s_vazão, s_SLA e s_energia supõem "*v* maior = mais recurso de quem propõe". Isso só vale na célula inteira (ns-3), não na cota por fatia (NORI) | Parte A |
| C18.4 | `docs/02` §4 e catálogo | a semântica de `PRB_QUOTA` por backend não está escrita. O S8 diz "teto eMBB 25 %", e o G1 diz "reserva 80 % para as câmeras", o que no ns-3 é um teto da célula inteira | documentar por backend; no G1, dizer "teto de 80 % da célula" |
| C18.5 | `docs/08` §9 | o rascunho do pré-registro 11 usa as sementes 12001–12005, já usadas no pré-registro 09 | trocar, por exemplo, para 16001–16005 |
| C18.6 | artigo SBRC, Limitações | o texto fala só da margem | acrescentar que a política `DAY` também escolhe o eMBB (−0,0108) e que o termo de vazão ordena as opções ao contrário da vazão total medida (−18,79 Mb/s) |

### C.9 Rascunho do pré-registro 13 (não registrado)

Previa comparar B3, B3S (modelo de efeito, pesos padrão) e B3C (pesos calibrados), no ns-3 com as sementes 14001–14005 e no NORI com S8 (5101–5110) e um S8b novo (5201–5210). Hipóteses, critérios e comandos estão no texto original; precisam ser reescritos para malha fechada antes de qualquer registro.
