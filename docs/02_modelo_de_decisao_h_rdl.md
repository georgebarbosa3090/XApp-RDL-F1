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

| Motivo | Quando |
| :-- | :-- |
| `SAFETY` | Safety Guard: limites físicos, política A1, destino de handover fora da topologia |
| `HYSTERESIS` | o alvo recebeu controle há menos que o intervalo mínimo; vem com `retry_after_ms` |
| `LOST_ARBITRATION` | perdeu no TVS/EEVS ou para a ação já confirmada; vem com a vencedora |
| `STALE` | esperou mais que a validade antes de ser decidida (`RDL_PROPOSAL_MAX_AGE_MS`, 1000 ms) |
| `OVERFLOW` | fila cheia na chegada |
| `DISPATCH_FAILED` | admitida, mas o RIC Control não foi enviado |
| `UNAUTHORIZED` | xApp fora do registro no modo estrito, origem RMR que não confere ou xApp em quarentena ([doc 02, Parte B](02_modelo_de_decisao_h_rdl.md#parte-b--governança-hierárquica-das-xapps-sob-a-rdl)) |

- **Consulta:** `GET /rejections?xapp_id=&node_id=&reason=&since=&limit=` (porta 8080) devolve as entradas mais recentes e o resumo por motivo e por xApp; `GET /decisions?node=&since=` é o atalho por nó. O registro guarda `RDL_REJECTION_LOG_SIZE` (5000) entradas; cada uma também vai para a memória da RDL (`save_rejection`, no SDL do RIC).
- **Aviso à xApp:** RMR `RDL_ACTION_RESULT` (mtype 30001), JSON com `status = REJECTED`, motivo, `retry_after_ms`, `deferred` e a xApp vencedora. Cada xApp filtra pelo próprio `xapp_id`; a rota do 30001 tem de chegar a todas as xApps que propõem. Desligável com `RDL_NOTIFY_XAPPS=false`.
- **Adiamento:** só para `HYSTERESIS` e só se a xApp pediu (`defer_ok`). A proposta volta para a janela quando o bloqueio expira, se ainda estiver na validade (padrão 2000 ms, máximo `RDL_DEFER_MAX_TTL_MS` = 3000 ms), e é reavaliada do zero, contra o estado atual. A RDL não executa depois uma ação decidida antes.
- **Validade:** medida no relógio monotônico da RDL, desde a chegada. A idade não usa o relógio de quem enviou.
- **Métricas:** `rdl_proposals_rejected_total{reason}`, `rdl_proposals_deferred_total`, `rdl_critical_path_decisions_total`, `rdl_critical_downgraded_total`.

## 4. Pipeline de decisão

Implementado em `RDLxApp._process_action_group`. A cada fechamento de janela (200 ms após a primeira proposta, ou antes, se chegar proposta com prioridade ≥ 80):

### 4.0 Safety Guard por proposta

Cada proposta passa por `Refinement.check_bounds` antes de qualquer arbitragem: parâmetro conhecido, valor finito, prioridade válida, formato (inteiro para `PRB_QUOTA`, `SCHEDULER_WEIGHT` e `HANDOVER`; no máximo uma casa decimal para `TX_POWER`) e limites (seção 5). Propostas reprovadas são descartadas individualmente.

Motivo: antes desse passo, uma ação insegura que conflitasse com uma legítima fazia a validação rejeitar a resolução inteira, e uma xApp maliciosa conseguia vetar ações legítimas (observado no cenário S7).

### 4.1 Percepção: conflitos agrupados por alvo

`Perception.detect_action_group` não compara proposta a proposta; agrupa por alvo, o que mantém o número de eventos limitado por O(P²) por nó (P = parâmetros), independentemente do volume de propostas.

- Propostas repetidas da mesma xApp para o mesmo (nó, parâmetro) são deduplicadas (vale a mais recente).
- **Conflito direto:** um evento por (nó, parâmetro) quando há candidatos de xApps diferentes com valores diferentes. A última ação confirmada pela RAN para aquele alvo (a *incumbente*) entra como candidata, salvo se a própria dona fez nova proposta.
- **Conflito indireto:** um evento por par de parâmetros do mesmo nó que compartilham KPIs no grafo de dependências abaixo, com pelo menos um parâmetro com proposta nova e xApps diferentes envolvidas.

| Parâmetro | KPIs afetados |
| :-- | :-- |
| `PRB_QUOTA` | `DRB.UEThpDl`, `RRU.PrbUsedDl` |
| `SCHEDULER_WEIGHT` | `DRB.UEThpDl`, `DRB.RlcSduDelayDl` |
| `TX_POWER` | `L1M.DL-sinr`, `DRB.UEThpDl` |
| `HANDOVER` | `DRB.UEThpDl`, `RRU.PrbUsedDl` |
| `VERTICAL_DOWNTILT`, `BEAM_WEIGHTS` | `L1M.DL-sinr`, `DRB.UEThpDl` |
| `SENSING_RATIO`, `LOAD_THRESHOLD` | `RRU.PrbUsedDl`, `DRB.UEThpDl` |
| `PING_INTERVAL` | `DRB.RlcSduDelayDl` |
| `CELL_STATE` | `DRB.UEThpDl`, `RRU.PrbUsedDl`, `L1M.DL-sinr` |

**Conflitos entre células** (`ConflictType.INTER_CELL`, desde 2026-11-10; regras em `src/core/inter_cell.py`). Os conflitos acima são agrupados por `node_id`; os entre células são detectados à parte, indexando só as ações relevantes (`HANDOVER`, `CELL_STATE` e `TX_POWER` abaixo do limiar) e gerando um evento por (regra, par de nós). Só valem entre xApps diferentes e nós diferentes:

| Regra | Condição | Severidade |
| :-- | :-- | :-: |
| `HANDOVER_INTO_REDUCED_CELL` | uma xApp move UEs para a célula X enquanto outra desliga X (`CELL_STATE = 0`) ou reduz a potência de X para ≤ `low_power_threshold_dbm` (padrão 10 dBm) | HIGH |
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
| $s_{vazão}$ | `PRB_QUOTA`: v/100 limitado a [0,05; 1]; `TX_POWER`: 0,4 + 0,6·(v + 10)/(P_max + 10) limitado a [0,1; 1]; demais: 0,70 |
| $s_{SLA}$ | prioridade ≥ 90: 0,98 se PRB ≥ 70, 0,45 se potência < 15 dBm, senão 0,85; ≥ 75: 0,82; ≥ 60: 0,75; senão 0,65. Zera para xApps de energia quando o KPM do nó indica atraso acima de 5 ms. |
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
- **histerese**: no máximo um controle por alvo a cada 1000 ms (`minimum_control_interval_ms`); para ações da classe `CRITICAL`, 100 ms (`critical_control_interval_ms`);
- **slew-rate** (desligado por padrão): variação máxima de 3 dB em `TX_POWER` e 30 pontos em `PRB_QUOTA` em relação ao último valor confirmado pela RAN, lido da Perception. Ligado sem fonte de estado confirmado, falha fechado.
- **destino de HANDOVER**: com topologia configurada, o destino tem de ser uma célula conhecida; um handover para fora da topologia é rejeitado (cenário S15);
- **restrições de política A1** (seção 7.1): teto de `PRB_QUOTA` (`max_cell_prb_limit`), proibição de desligar células (`energy_saving_allowed = false`) e intervalo mínimo de controle (`cooling_lockout_ms`). Uma política só restringe dentro dos limites físicos, nunca os amplia.

Os carimbos de tempo da histerese só são gravados depois que o lote inteiro é decidido.

### 4.5 Grafo de conhecimento

`src/core/knowledge_graph.py`: grafo de propriedades em memória, sem dependências externas, compartilhado com a Fase 2. Guarda:

- células e vizinhança (`NEIGHBOR_OF`);
- parâmetros e os KPIs que afetam (`AFFECTS`);
- propostas (`PROPOSED`, `TARGETS`);
- conflitos (`INVOLVES`) e decisões (`RESOLVED_BY`, `SELECTED`), com a política A1 efetiva no momento (`GOVERNS`).

A Percepção o preenche com a topologia e o grafo parâmetro → KPI. A `RDLxApp` registra cada conflito e cada decisão; eventos antigos saem com as arestas depois de `RDL_KG_MAX_EVENTS` (padrão 5000). Consulta: `GET /kg` (contagens) e `GET /kg?full=true` (grafo em JSON) na porta 8080. Na Fase 2, `context_features` dá ao MAPPO o histórico de conflitos e decisões por alvo.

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
| HTTP (`/health`, `/ready`, `/status`, `/ric/v1/subscriptions/response`, `/kg`, `/rejections`, `/decisions`, `/governance`) | 8080 | saúde, callback do SubMgr, grafo de conhecimento, propostas não atendidas e relatório de governança para o SMO ([doc 02, Parte B](02_modelo_de_decisao_h_rdl.md#parte-b--governança-hierárquica-das-xapps-sob-a-rdl)) |
| Prometheus | 8081 | contadores de KPM, conflitos, resoluções, controles, ACKs, falhas, timeouts, recusas por motivo, adiamentos e caminho crítico |

O `CausalTracker` (`src/observability/causal_tracker.py`) registra propostas, conflitos, decisões e respostas de controle por correlação.

### 7.1 Políticas A1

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

O tipo 20001 é o ponto de contato previsto com o rApp Resource_Optimizer_GR (ver [`compliance/GREENRAN_UFPA_TESTBED_PROFILE.md`](compliance/GREENRAN_UFPA_TESTBED_PROFILE.md)); os campos são uma proposta a combinar com a equipe do rApp.

## 8. Limitações conhecidas

1. Interoperabilidade E2 não demonstrada; codecs não normativos (seção 6.4).
2. Conflitos entre células: detectados para handover × célula desligada/reduzida, ping-pong e vizinhas dormindo (seção 4.1), sem reverter a incumbente que perde; outros acoplamentos entre células (interferência, balanceamento de carga) não são modelados.
3. Identidade das xApps não autenticada no transporte de propostas.
4. As utilidades TVS/EEVS são regras com pesos fixos, sem calibração experimental publicada.
5. Descoberta E2 (RAN Function Definition) não implementada: no modo estrito a xApp não obtém os IDs de função e permanece fora de `READY`.
6. Políticas A1 ligadas à decisão (seção 7.1), mas o receptor não tem autenticação e o tipo 20001 ainda não foi combinado com o rApp do GreenRAN.

---

## Parte A — Frameworks avaliados e ações críticas fora da janela de 200 ms

Avaliação feita em 2026-11-10 para o projeto GreenRAN (testbed UFPA). Para cada framework: o que oferece, o que acrescentaria à RDL e o custo de adoção nesta bancada (host com 7,7 GB de RAM; WSL com 5 GB).

### A.1 Frameworks e ferramentas

| Framework | O que é | O que acrescentaria | Custo / risco | Recomendação |
| :-- | :-- | :-- | :-- | :-- |
| **O-RAN SC Non-RT RIC — A1 Policy Management Service** ([docs](https://docs.o-ran-sc.org/projects/o-ran-sc-nonrtric-plt-a1policymanagementservice/en/latest/developer-guide.html)) | NBI REST para políticas A1 em todos os Near-RT RICs; charts Helm em `it/dep` (`nonrtric/helm/policymanagementservice`) | o caminho O-RAN real para o rApp Resource_Optimizer_GR chegar à RDL (A1-PMS → A1 Mediator → RMR 20010) | um serviço Java no k3s; cabe na bancada | **adotar** (doc 01, Parte A) |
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

A janela de decisão era de 200 ms. Uma proposta com prioridade ≥ 80 antecipava o fechamento da janela (*fast-flush*, doc 02 §3), mas ainda passava pela arbitragem do lote inteiro.

#### A.2.2 Classes de urgência (implementado)

Cada proposta é classificada na chegada (`src/core/decision_window.py`, `RDLxApp._enqueue`):

| Classe | Critério | Tratamento |
| :-- | :-- | :-- |
| `CRITICAL` | prioridade ≥ 95, ou (xApp, parâmetro) marcado como crítico em `RDL_CRITICAL_TARGETS` ou na política A1 20000 (`critical_targets`) | **caminho rápido**: o laço acorda na hora e decide a crítica junto com as propostas pendentes do mesmo nó e das células vizinhas, sem esperar a janela |
| `URGENT` | 80 ≤ prioridade < 95, ou crítica acima da cota | janela fixa: fecha na hora; janela adaptativa: espera no máximo 20 ms |
| `NORMAL` | demais | janela de 200 ms (fecha entre 200 e 250 ms, porque o laço acorda a cada 50 ms); adaptativa: 50–500 ms pela taxa de chegada |

**Garantias e limites do caminho rápido:**

- **Safety Guard e arbitragem valem.** Duas críticas no mesmo alvo caem no mesmo grupo e são decididas pelo TVS.
- **Intervalo mínimo próprio.** No alvo, vale `critical_control_interval_ms` (100 ms; ajustável pela política A1), não os 1000 ms da classe normal. Sem isso, uma ação crítica numa célula controlada há menos de 1 s seria recusada.
- **Cota por xApp.** No máximo `RDL_CRITICAL_MAX_PER_S` (5) críticas por segundo; o excedente vira `URGENT`. Isso impede uma xApp de se declarar crítica o tempo todo para furar a fila.
- **Auditoria.** A decisão sai com `reason = CRITICAL_FAST_PATH`, fica em `CausalTracker.fast_path_decisions` e conta em `rdl_critical_path_decisions_total`.
- **Medida.** A latência de decisão do pipeline RDL-N1 é de milissegundos; o que domina o tempo até a RAN é o E2 (RIC Control → ACK). Uma ação abaixo de 10 ms não cabe no Near-RT RIC (seção 2.3).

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

Nenhuma proposta some sem rastro: toda proposta que não vira RIC Control é registrada com o motivo (`SAFETY`, `HYSTERESIS`, `LOST_ARBITRATION`, `STALE`, `OVERFLOW`, `DISPATCH_FAILED`). Detalhes em doc 02 §3.2.

| Mecanismo | O que faz | Interface |
| :-- | :-- | :-- |
| Registro consultável | entrada com motivo, detalhe, vencedora, decisão e `retry_after_ms` | `GET /rejections`; SDL (`save_rejection`) na implantação |
| Aviso à xApp | resultado da proposta, para a xApp decidir se repropõe | RMR `RDL_ACTION_RESULT` (30001) |
| Adiamento | só para `HYSTERESIS` e só com `defer_ok`; volta à janela quando o bloqueio expira, se ainda estiver na validade, e é reavaliada contra o estado atual | campos `defer_ok` e `ttl_ms` da proposta |
| Validade | proposta mais velha que a validade é descartada como `STALE` antes da decisão | `RDL_PROPOSAL_MAX_AGE_MS` (1000 ms) |

**Princípio:** guardar para consultar, sempre; executar depois, só com validade curta e nova avaliação. Uma ação de RAN decidida sobre um estado velho é pior do que nenhuma ação. Por isso o adiamento é opcional, limitado a 3 s (`RDL_DEFER_MAX_TTL_MS`) e restrito à histerese. Uma proposta que perdeu a arbitragem não volta sozinha: quem decide repropor é a xApp, com dados novos.

#### A.2.5 Acima de 1000 ms: Non-RT RIC e SMO

As escalas do O-RAN são: tempo real (DU/CU) abaixo de 10 ms, Near-RT RIC de 10 ms a 1 s, Non-RT RIC acima de 1 s. Com a histerese de 1000 ms, a RDL muda cada alvo no máximo uma vez por segundo (fora da classe crítica): está no teto do Near-RT.

| O que | Onde deve ficar | Por quê |
| :-- | :-- | :-- |
| Intenção com horizonte maior que 1 s (desligar células à noite, trocar prioridades por período, metas de energia) | rApp → política A1 (20001 para objetivos, 20000 para regras) | a RDL aplica a política como parâmetro de cada decisão; virar proposta de 200 ms em 200 ms só gera recusas por histerese |
| O que é crítico, a cota e os intervalos mínimos | rApp → política A1 20000 (`critical_targets`, `critical_control_interval_ms`, `cooling_lockout_ms`) | configurar o caminho rápido é decisão de operação, não de cada xApp |
| Aprendizado sobre os conflitos (quem briga com quem, onde, quantas recusas por histerese) | Non-RT RIC (rApp ou *data lake* do SMO) | lê `GET /rejections` (resumo) e as métricas Prometheus e ajusta a política em segundos ou minutos |

**O que falta:** a exportação ativa para o SMO (O1/VES ou R1) não existe; hoje o rApp tem de ler `GET /rejections` e as métricas Prometheus. O rApp de exemplo (`rapps/resource_optimizer_gr.py`) ainda não lê esse resumo.

#### A.2.6 xApps fora do "guarda-chuva" da RDL (implementado em 2026-11-11)

Uma xApp que manda RIC Control (12040) direto ao E2Term passa por fora da RDL. Desde 2026-11-11 a governança é hierárquica, em quatro níveis, descrita no [doc 02, Parte B](02_modelo_de_decisao_h_rdl.md#parte-b--governança-hierárquica-das-xapps-sob-a-rdl):

1. **Plataforma:**
   - registro de xApps (identidade pela origem RMR);
   - `NetworkPolicy` que só deixa a RDL e a plataforma alcançarem a porta RMR de dados do E2Term (verificada no cluster da bancada);
   - porta RMR da RDL restrita às xApps proponentes;
   - tabela de rotas.
2. **Interceptação por rota:** o RIC Control de xApps de terceiros vira proposta, e a RDL responde ACK ou Failure.
3. **Conflito implícito:** KPM incoerente com a ação confirmada vira `IMPLICIT`, com suspeitas.
4. **Non-RT/SMO:** o rApp de governança põe a xApp em quarentena ou limita a prioridade dela por A1, ou recomenda retirá-la.

O doc 02, Parte B também traz a supervisão sob demanda (modo `ON_DEMAND`) e onde ficam o dbaas, o NetworkX e o Neo4j.

No GreenRAN, o RANSlicer-GreenRAN e o EnergySaver-GreenRAN são do próprio projeto: bastam o nível 1 e as propostas por RMR 30000. A interceptação só é necessária para xApps prontas de terceiros.

---

## Parte B — Governança hierárquica das xApps sob a RDL

Implementado em 2026-11-11 (achado 62 de [`07`](07_certificacao_e_achados.md)). Responde a duas perguntas:

1. Como garantir que nenhuma xApp mande RIC Control por fora da RDL?
2. Como supervisionar uma xApp só quando é preciso?

A governança tem quatro níveis. Cada nível cobre o que o anterior não alcança, e o mais lento fica no Non-RT RIC. Um quinto aspecto trata do conflito entre **rApps** (seção 5.1): dois rApps, ou um rApp e o operador, escrevendo o mesmo campo da política A1.

| Nível | Onde atua | Mecanismo | Escala de tempo | Código |
| :-: | :-- | :-- | :-- | :-- |
| 1 | plataforma (Kubernetes + RMR) | registro de xApps, descritores, NetworkPolicy e tabela de rotas | implantação | `src/governance/xapp_registry.py`, `deploy/helm/ric-governance` |
| 2 | Near-RT RIC (RMR) | interceptação por rota do RIC Control de xApps de terceiros | ms | `src/governance/interception.py` |
| 3 | Near-RT RIC (KPM) | conflito implícito: KPM incoerente com a ação confirmada | segundos | `src/core/implicit_conflict.py` |
| 4 | Non-RT RIC / SMO | rApp de governança: quarentena e teto de prioridade por A1, recomendação de retirada | segundos a minutos | `rapps/governance_rapp.py` |
| 5.º aspecto | A1 (entre Non-RT e Near-RT) | dono e precedência por campo da política A1; conflito entre rApps detectado e reportado | a cada escrita A1 | `src/interfaces/a1_policy_receiver.py` |

#### Figuras

**Onde cada nível fica na arquitetura:**

- **Nível 1:** a barreira em volta do E2Term; o RIC Control direto de uma xApp de terceiros é cortado ali.
- **Nível 2:** o 12040 interceptado chega à RDL.
- **Nível 3:** dentro da RDL, alimentado pelo KPM que volta da RAN.
- **Nível 4:** o rApp, que lê `GET /governance` e responde com a política A1 20000.

![Arquitetura da governança em quatro níveis](figures/01_arquitetura_e_modelagem/governanca_4_niveis_arquitetura.svg)

**O que acontece com uma proposta:**

- **Ordem das verificações:** a do código (`RDLxApp._action_proposal_handler` → `_enqueue` → `_process_action_group`).
- **Teto de prioridade antes da urgência:** é aplicado antes da classificação, então uma xApp com teto abaixo de 95 não chega ao caminho crítico.
- **`ON_DEMAND` sem disputa:** pula só a janela; a arbitragem e o Safety Guard continuam valendo.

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

**Modo catálogo (kpm-probe da bancada NORI) e a NetworkPolicy.** A kpm-probe embute o RDL-N1 e envia o RIC Control ela mesma. Por isso ela está na lista de controladores autorizados do E2Term (`ricxapp.e2Controllers`), e o teste no cluster confirmou o acesso (tabela abaixo).

- **O catálogo não é tráfego de rede.** As propostas vêm de `simulations/ns3/conflicts/catalog.json`, dentro do processo da kpm-probe; o cenário e o baseline vêm de arquivos no volume dela. A NetworkPolicy não se aplica a eles.
- **Não passam pelos níveis 1 e 3 da RDL.** As propostas do catálogo não passam pelo RMR 30000 nem pelo registro de xApps: `decide_catalog` chama o pipeline direto. Assim, também não há recusa `UNAUTHORIZED` nem modo `ON_DEMAND` no modo catálogo.
- **O que a NetworkPolicy garante na bancada:** só a RDL e a kpm-probe alcançam a porta RMR de dados do E2Term. A kpm-probe não tem política própria; ela recebe as Indications e o A1 da plataforma sem restrição adicional.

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

**Verificado:** decodificação dos dois formatos, montagem do ACK e do Failure, e o fluxo completo com RMR simulado (`tests/unit/test_governance.py`). **Não verificado:** com RMR real, uma xApp de terceiros e uma rota de remetente no RtMgr. A sintaxe de rota com remetente é a do RMR; a forma de expressá-la no RtMgr (rotas de plataforma) precisa ser confirmada no testbed.

### B.3 Supervisão sob demanda: gerenciar uma xApp só quando é preciso

Cada xApp tem um modo, definido no registro ou na política A1 20000 (`xapp_modes`):

| Modo | Tratamento |
| :-- | :-- |
| `MANAGED` (padrão) | toda proposta passa pela janela de decisão |
| `ON_DEMAND` | a proposta é decidida **na chegada, sozinha** (Safety Guard e intervalo mínimo valem). Vai para a janela só quando há disputa: outra xApp propôs para o mesmo nó ou para um vizinho nos últimos `RDL_ON_DEMAND_LOOKBACK_S` (2 s), há proposta pendente nesses nós ou o grafo registra conflito recente no alvo |
| `QUARANTINED` | toda proposta é recusada como `UNAUTHORIZED` |

**Para que serve o `ON_DEMAND`.** Uma xApp que raramente disputa recursos (por exemplo, o EnergySaver à noite) não paga a espera da janela. A RDL passa a supervisioná-la quando aparece concorrência e, depois disso, a trata como `MANAGED` enquanto a disputa durar. A decisão sai com `reason = ON_DEMAND` e conta em `rdl_on_demand_decisions_total`.

**Fora da RDL: ligar e desligar a própria xApp.** Isso é o ciclo de vida da xApp, papel do SMO:

- um rApp pede ao AppMgr (ou ao Helm) para implantar a xApp quando um gatilho de negócio aparece (horário, intenção A1, alarme) e para retirá-la depois;
- dá para escalar a zero por evento (por exemplo, KEDA);
- a xApp implantada sob demanda ainda passa pela RDL, nos modos acima.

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

O [`rapps/governance_rapp.py`](../rapps/governance_rapp.py) lê esse relatório e aplica regras fixas:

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

Antes de 2026-11-11, a RDL juntava as instâncias A1 ativas e, num mesmo campo, valia a escrita mais recente. Se dois rApps, ou um rApp e o operador, ajustassem o mesmo campo (por exemplo `cooling_lockout_ms` ou `energy_weight`), vencia quem escreveu por último, sem aviso (achado 64). É o conflito **horizontal** entre rApps; o tratamento dele no SMO ainda é pouco padronizado (relatório [`reports/avaliacao/relatorio_tecnico_rapps_governanca_20261111.md`](../reports/avaliacao/relatorio_tecnico_rapps_governanca_20261111.md)).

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

O rApp de governança transforma cada `rapp_conflicts` numa recomendação `RESOLVE_A1_FIELD_CONFLICT` para o operador. Ele não decide quem fica: a RDL já aplica a precedência, e mudar o mapa de donos é decisão de operação.

**Limites:**

- A identidade é o ID da instância, que o rApp escolhe. Um rApp que use o nome de outra instância a sobrescreve. Isso só se fecha no SMO, com a autorização da R1 (CAPIF) no testbed, e não na RDL.
- Os campos de tipos diferentes são juntados por nome. Hoje 20000, 20001 e 20002 não compartilham nomes de campo.

### B.6 Onde ficam o estado e o grafo

| Pergunta | Resposta |
| :-- | :-- |
| O dbaas (Redis) é do Near-RT ou do Non-RT? | Do **Near-RT RIC**: o `dbaas` roda no namespace `ricplt` e é o SDL das xApps. O Non-RT RIC (A1-PMS) tem banco próprio, desligado na bancada. |
| O modo catálogo fica no dbaas? | **Não.** O cenário e o baseline da kpm-probe ficam em arquivos no volume dela (`/data/rdl_scenario`, `/data/rdl_baseline`). No modo `O_RAN_INTEROP`, a RDL grava no SDL (dbaas) os pedidos de controle, as decisões e as recusas (`rejection:<id>`). |
| Onde atua o grafo de conhecimento próprio? | Dentro da RDL, no Near-RT RIC: em memória, consultado a cada decisão (contexto da RDL-N2, disputa do modo sob demanda) e exposto em `GET /kg`. |
| Onde atua o NetworkX? | **Fora do laço de decisão:** análise do grafo exportado (centralidade, componentes, caminhos de conflito) num notebook, num teste ou no rApp (`src/core/kg_export.py: to_networkx`; extra `kg`). |
| Onde atua o Neo4j? | **No SMO / Non-RT RIC:** histórico persistente, que sobrevive ao reinício da RDL e é consultado pelos rApps. A RDL não depende dele. Um banco de grafos externo no caminho de cada decisão poria latência de rede dentro da janela de 200 ms. Na bancada, roda pelo chart `kg-neo4j` (seção 6.1); para uma exportação avulsa, há `scripts/kg/export_kg.py` (Cypher para `cypher-shell`, ou gravação direta com `--neo4j-uri` e senha em `NEO4J_PASSWORD`). |

#### B.6.1 Histórico no Neo4j: chart `kg-neo4j`

O chart [`deploy/helm/kg-neo4j`](../deploy/helm/kg-neo4j) instala, no namespace do SMO (`nonrtric` na bancada):

| Objeto | Função |
| :-- | :-- |
| Deployment `kg-neo4j` | Neo4j 5.26 Community: heap de 256 MiB, page cache de 64 MiB, limite de 768 MiB; `emptyDir` por padrão (`neo4j.persistence.enabled=true` usa PVC `local-path`) |
| Secret `kg-neo4j-auth` | senha do usuário `neo4j`, gerada na primeira instalação e mantida nas atualizações |
| CronJob `kg-neo4j-export` | a cada minuto, lê `GET /kg?full=true` da RDL e grava pela API HTTP transacional do Neo4j. Usa `python:alpine` e só a biblioteca padrão; o script é `files/export_kg_job.py`, com os mesmos comandos de `src/core/kg_export.py`, o que um teste garante |
| `kg-test-source` (opcional) | para a bancada sem RDL implantada: serve um grafo gravado por `scripts/kg/dump_catalog_kg.py`, produzido pelo RDL-N1 real decidindo o catálogo (sem ns-3). Não é evidência experimental, e as células de cenários diferentes se fundem |

```bash
python scripts/kg/dump_catalog_kg.py --out kg_catalogo.json
helm upgrade --install kg-neo4j deploy/helm/kg-neo4j -n nonrtric --set testSource.enabled=true --set-file testSource.kgJson=kg_catalogo.json
# com a RDL implantada: sem testSource; o CronJob lê GET /kg da RDL na kpm-probe (service-ricxapp-kpm-probe-http.ricxapp:8080,
# docs/04 §A.6.1); com a xApp RDL autônoma: --set source.url=http://service-ricxapp-iqos-xapp-rdl-http.ricxapp:8080
```

**Verificado na bancada em 2026-11-11:**

- **Primeira exportação:** gravou os 531 nós (198 ações, 167 conflitos, 138 decisões, 10 xApps, 10 parâmetros, 4 células, 4 KPIs) e as 1016 arestas do grafo de teste, em 8,3 s.
- **Idempotência:** a exportação seguinte não duplicou nada (531 / 1016).
- **Memória:** o Neo4j ocupou 376 MiB.
- **Arranque:** as duas primeiras execuções do CronJob falharam com `Connection refused`, enquanto o Neo4j subia. O CronJob não tenta de novo na mesma execução e se recupera na seguinte.

**Limites:**

- **Cópias, não sincronia contínua.** Um evento que entra e sai da RDL entre duas exportações (mais de `RDL_KG_MAX_EVENTS` eventos num minuto) não chega ao Neo4j.
- **Nada é apagado.** O histórico cresce sem limite. Com `emptyDir`, ele se perde quando o pod do Neo4j é recriado.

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

> **Situação (2026-12-15): desenho.** A Parte A (campos `scope`, `slice_sst` e `ratio_kind`, guarda de SLA e motivo `SLA_PROTECTION`) foi implementada no ramo `campos-escopo-sla-protection` (`723b2120`, 2026-11-13), que não foi integrado ao `main`. A Parte B não foi executada (§C.5). O EEVS aditivo, que o desenho punha antes da calibração, é o padrão desde a campanha 10 (achado 66).

Status original: **desenho**, escrito em 2026-11-12 durante a campanha 10.

**Decisões do autor (2026-11-12):**
- Aprovados, para depois da campanha 10:
  - os campos opcionais da proposta `scope`, `slice_sst` e `ratio_kind`;
  - o motivo de recusa `SLA_PROTECTION`, separado de `LOST_ARBITRATION`.
- **Ordem:** o pré-registro 13 espera o doc 08 e roda em malha fechada, com as xApps originais no laço. Não há exceção para malha aberta.
  - Em malha fechada, a decisão deixa de ser constante por partes nos pesos, porque as propostas reagem ao KPM. Por isso a enumeração exata da Parte B (seção 5.2) tem de ser revista antes do registro.
  - O merge de `eevs-aditivo-padrao`, já previsto para o fim da campanha 10, vem antes da calibração.

Limite que este desenho resolve (artigo SBRC, seção Limitações): *"Os pesos da arbitragem são calibrados à mão. Com E2 real, uma margem de 0,0125 no TVS fez a RDL preferir um pedido de eMBB à proteção da URLLC."*

### C.1 Decisões

1. **Antes de calibrar pesos, corrigir a raiz semântica (Parte A).** No S8, o termo de vazão do TVS ordena as duas opções ao contrário da vazão total medida. Calibrar pesos sobre um escore com erro de sinal só desloca a fronteira de decisão. Isso acertaria o S8 pelo motivo errado.
2. **Separar modelo de preferência.** O peso de energia frente à QoS é preferência do operador e já chega por A1 (`energy_weight`, tipo 20001; o rApp usa 0,10 de dia e 0,45 à noite). Ele não se aprende com dados de vazão. A calibração **fixa** `w_energy` e `w_energy_ind` nos valores padrão e ajusta só os pesos que dependem do modelo.
3. **Método da Parte B: enumeração exata das regiões de decisão, e não otimização bayesiana.** Em malha aberta, a decisão é uma função determinística e constante por partes dos pesos (seção 5.2). O espaço tem poucas regiões, que a programação linear enumera de forma exata.
4. **Objetivo:** o menor arrependimento máximo entre os cenários (vazão e atraso). Segurança e proteção da fatia crítica entram como **restrições**, e não como termos ponderados, a mesma ideia do CMDP da Fase 2. O desempate é pela **maior margem**: o raio da maior bola de pesos em que nenhuma decisão muda. É a resposta direta à margem de 0,0125.
5. **Separação estrita entre calibração e avaliação:**
   - **calibração:** campanha 10 (sementes 11001–11005), rodadas de calibração nessas mesmas sementes e o S8 do pré-registro 07;
   - **avaliação:** sementes novas (14001–14005 no ns-3; 5101–5110 e 5201–5210 no NORI) e cenários que não entraram na calibração (S1–S7 e um S8b novo).

### C.2 O problema, com números

#### C.2.1 A decisão do S8 e o que ela custou

Margem do TVS no S8, xSlice menos eMBB, com os pesos padrão 0,40/0,25/0,15/0,10/0,10. Fonte: `artigos/dados/insights/p1_tvs_s8_decomposicao.csv`, calculado com a classe `Reasoning` real.

| Termo | xSlice (teto eMBB 25 %, prio. 90) | eMBB (teto eMBB 80 %, prio. 60) | Diferença ponderada |
| :-- | --: | --: | --: |
| SLA | 0,85 | 0,75 | +0,0400 |
| vazão | 0,25 | 0,80 | −0,1375 |
| energia | 0,833 | 0,467 | +0,0550 |
| estabilidade | 0,90 | 0,90 | 0 |
| prioridade | 0,90 | 0,60 | +0,0300 |
| **U_TVS** | 0,7075 | 0,7200 | **−0,0125** |

- **Limiares** (`p1_tvs_s8_limiares.csv`, com os demais pesos reescalados): o xSlice passaria a vencer com `w_sla` ≥ 0,47, `w_throughput` ≤ 0,23, `w_energy` ≥ 0,18 ou `w_priority` ≥ 0,14.
- **Reforço A1:** o `urllc_priority_boost` não vira a decisão. A prioridade normalizada satura em 1,0, e a margem máxima atingível é −0,0025.
- **Deslocamento mínimo** (derivado da tabela acima): transferir 0,014 de peso da vazão para a energia zera a margem. A decisão está a 0,014 de peso de virar.
- **No simplex dos 5 pesos** (2 milhões de pontos Dirichlet(1), cálculo deste desenho com os escores da tabela): o xSlice vence em 67 % dos vetores de peso. O ponto padrão está na minoria.
- **Efeito medido com E2 real** (pré-registro 07, 30 pares, desvio-padrão entre sementes < 0,01 Mb/s):

  | Baseline | Cotas eMBB/URLLC | eMBB (Mb/s) | URLLC (Mb/s) | Total (Mb/s) |
  | :-- | :-: | --: | --: | --: |
  | B0, B2 | 25/75 | 95,24 | 151,49 | 246,73 |
  | B1, B3 | 80/20 | 151,49 | 76,45 | 227,93 |

  O B3 entregou 18,79 Mb/s a menos no total e metade da vazão da URLLC.

#### C.2.2 As políticas do rApp não resolvem, e uma delas acerta pelo motivo errado

A política A1 escreve `w_sla` e `w_energy` sem renormalizar (`RDLxApp._apply_a1_policy` e `Reasoning.apply_policy`). Os demais pesos ficam no padrão. Margem do S8 com os valores de `rapps/resource_optimizer_gr.py`, calculada com a classe `Reasoning` real (código no Apêndice A):

| Política A1 do rApp | `w_sla` | `w_energy` | Margem (xSlice − eMBB) | Vence |
| :-- | --: | --: | --: | :-- |
| nenhuma (padrão) | 0,40 | 0,15 | −0,0125 | eMBB |
| `DAY` | 0,60 | 0,10 | −0,0108 | eMBB |
| `NIGHT` | 0,35 | 0,45 | +0,0925 | xSlice |
| `NIGHT` com energia prioritária | 0,35 | 0,55 | +0,1292 | xSlice |
| SLA em risco | 0,75 | 0,10 | +0,0042 | xSlice |

- **De dia:** a política que dá mais peso ao SLA ainda escolhe o eMBB.
- **À noite:** o xSlice vence pelo termo de **energia**, que supõe que uma cota de 25 % ativa menos PRBs. Com a semântica de cota por fatia do NORI, as duas opções somam 100 % dos PRBs (seção 3).
- **SLA em risco:** a decisão vira por 0,0042.

### C.3 Diagnóstico: a raiz semântica

A mesma ação `PRB_QUOTA` com valor *v* significa coisas diferentes conforme o backend, e o `XAppAction` não diz qual (`src/conflict_types.py`: não há campo de fatia nem de escopo).

| Backend | O que `PRB_QUOTA = v` faz | Onde |
| :-- | :-- | :-- |
| ns-3 nativo (S\*, G\*) | máscara de RBG da **célula inteira**: v % dos RBGs para todos os UEs | `RdlActuation::Apply`, `simulations/ns3/rdl-nr-common.h` (`SetDlNotchedRbgMask`) |
| NORI (S8, malha fechada) | teto **da fatia eMBB** = v, e a URLLC recebe 100 − v | `quotas_for`, `src/closed_loop/hrdl_slice_loop.py` |

Os escores de `Reasoning._calculate_action_scores` supõem que um *v* maior é mais recurso para quem propõe e menos economia de energia:

- s_vazão = v/100;
- s_SLA, com prioridade ≥ 90: 0,98 se v ≥ 70, senão 0,85;
- s_energia = max(0,2; 1 − v/150).

Na célula inteira do ns-3, essa leitura está certa: um teto maior é mais recurso para todos. Na cota por fatia, ela erra três vezes:

1. **Vazão:** a opção com s_vazão maior (80/20) entrega 18,79 Mb/s a menos no total. O termo tem o sinal trocado em relação à grandeza que ele diz representar.
2. **SLA:** a ação que protege a URLLC (25) recebe s_SLA = 0,85, menor que o 0,98 que receberia se pedisse 70 % ou mais. A ação protetora é penalizada por proteger.
3. **Energia:** 25/75 e 80/20 ativam os mesmos 100 % de PRBs, mas o termo dá 0,833 a um e 0,467 ao outro.

Nenhum vetor de pesos faz a decisão certa pelo motivo certo. Por isso a Parte A vem antes da Parte B.

### C.4 Parte A: modelo de efeito por fatia

#### C.4.1 Esquema da proposta

- Campos opcionais em `XAppAction` e na mensagem RMR 30000:
  - `scope`: `cell` ou `slice`;
  - `slice_sst`;
  - `ratio_kind`: `max`, `min` ou `dedicated`, os três campos do RRM Policy Ratio que o codec já monta: `SlicePrbQuota(sst, max_prb_ratio, min_prb_ratio, dedicated_prb_ratio)` em `src/e2/v3/codec.py`.
- **Padrão por backend:** declarado no perfil de backend (`docs/10` §4), e não inferido.
  - ns-3 nativo: `scope = cell`;
  - NORI: `scope = slice`, SST 1, com complemento no SST 2, como faz `quotas_for`;
  - srsRAN e OAI: campo a confirmar no TB0.

#### C.4.2 Efeito previsto

- Para cada candidata, a RDL monta a alocação depois da decisão, a′ (teto por fatia), e prevê a vazão de cada fatia:

  T̂_s(a′) = T_s^livre · r_s(a′_s)

- r_s é a curva teto → vazão relativa medida no NORI: `XApp-RDL-F1/experiments/calibration/slice_cap_curve_v5.json`, sha256 `d7c2f54e…8282d`, idêntico à cópia da Fase 2. A interpolação só usa níveis que restringem (regra v6, achados 41 e 42), como em `CapCurve.ratio`.
- **Validação já feita fora da amostra:** no teto de 25 %, previsto 95,2155 contra medido 95,2397 Mb/s, erro de −0,025 %, n = 64 (`p2_calibracao_validacao_fora_amostra.csv`). Os pontos da curva são 10, 15, 20 e 30 %, com saturação estimada em 39,99 %.
- **T_s^livre:**
  - o KPM do NORI **não** mede vazão por UE (`DRB.UEThpDl` sai sempre 0) e superestima o `RRU.PrbUsedDl` (225 de 139; `docs/06` §5.4, `hrdl_slice_loop.py`);
  - por isso, no NORI, T_s^livre é a vazão de base da condição de calibração (151,488 Mb/s por fatia, `base_throughput_mbps` da curva), e o KPM só informa quais fatias têm UEs;
  - **o modelo de efeito vale só na condição calibrada** (100 MHz, 300 Mb/s). O pré-registro 06 refutou a transferência para 50 MHz (H6.4), e fora dela o modelo cai no modo heurístico (seção 4.5).
  - Com um agente E2 que meça vazão por fatia (testbed), T_s^livre vem do KPM_t0. Se a fatia já estiver limitada, ele vem da inversa da curva na região que restringe.

#### C.4.3 Escores novos para `PRB_QUOTA` com `scope = slice`

- s_vazão(a) = Σ_s T̂_s(a′) ÷ Σ_s T_s^livre.
- s_SLA(a) = min, sobre as fatias com SLA, de min(1, T̂_s(a′)/T_s^req).
  - T_s^req vem da política A1 21000 (`embb_min_thp_mbps` das câmeras) ou, sem SLA declarado, é T_s^livre.
  - Fatia com SLA: prioridade ≥ 90 ou declarada na política.
- s_energia(a): pelo modelo do docs/10, Parte A, a partir da ocupação prevista Σ_s min(teto_s, demanda_s). Com cotas complementares que somam 100 % e demanda que satura, as duas opções empatam, como deve ser.

#### C.4.4 Guarda de SLA (restrição, não peso)

- **Regra:** uma candidata cuja previsão leva uma fatia com SLA abaixo do requisito (s_SLA < 1) é inelegível se outra candidata do mesmo conflito mantém s_SLA = 1.
- **Se todas violam:** vence a de maior s_SLA.
- **Motivo de recusa novo:** `SLA_PROTECTION`. Hoje são 7 motivos (`REASONS`, `src/core/proposal_registry.py`).
  - A recusa não pode ser contada como `LOST_ARBITRATION`. O rApp aumenta o peso de energia quando o EnergySaver perde arbitragens à noite (`resource_optimizer_gr.py`), e uma recusa por proteção de SLA não deve alimentar essa regra.
- **Analogia com a Fase 2:** é a restrição de custo do CMDP da RDL-N2 (`cost_limit` = 0,05 em `cardl/marl/mappo.py`) levada à heurística. A diferença é que a guarda é uma regra determinística, não um multiplicador de Lagrange.

#### C.4.5 Modo heurístico

- Sem curva válida para o backend e a condição, ou sem informação de fatia, a RDL usa os escores atuais e registra `effect_model: "heuristic"` no log de decisão. Com o modelo de efeito, registra `effect_model: "curve:<sha256>"`.
- **Em malha aberta no ns-3:** as propostas do catálogo têm `scope = cell` e não há KPM. A Parte A **não muda nenhum cronograma do ns-3**, o que se verifica antes do registro (H14.0). Ela age onde há fatia e modelo de efeito: no NORI, no testbed e na malha fechada do docs/08.

#### C.4.6 Previsões do desenho (a confirmar na implementação)

**S8** (25/75 contra 80/20), com os valores medidos no pré-registro 07:

- s_vazão = 246,73/302,98 = 0,814 contra 227,93/302,98 = 0,752;
- s_SLA (URLLC) = 1,0 contra 0,5046;
- a guarda já elimina 80/20. Sem a guarda, com os pesos padrão, a margem seria 0,40 × 0,495 + 0,25 × 0,062 + 0,10 × 0,30 = **+0,244** a favor do xSlice, contra −0,0125 hoje.
- **Ressalva:** esses números vêm dos mesmos dados que motivaram a correção. O S8 confirma a implementação, mas não testa a generalização.

**S8b** (novo, para avaliação; teto eMBB de 35 % pelo xSlice com prioridade 90, contra 55 % pelo eMBB com prioridade 60). Pela curva:

- 35/65 dá eMBB 0,8763 × 151,49 = 132,75 e URLLC 151,49, total 284,24 Mb/s;
- 55/45 deixa as duas fatias acima da saturação de 39,99 %, com total previsto de 302,98 Mb/s;
- a guarda não age, porque as duas opções protegem a URLLC;
- **com os pesos padrão, o TVS ainda escolhe o xSlice** por +0,0145, e só o termo de prioridade (+0,03) supera a perda de vazão prevista (−0,0155). O custo previsto é de 18,74 Mb/s.

O S8b mostra o que a Parte A não resolve: o termo de prioridade continua favorecendo quem tem prioridade maior mesmo quando o pedido dela não protege nada. Esse é um papel da Parte B, testado fora da calibração.

### C.5 Parte B: calibração dos pesos

**Situação (2026-12-15): planejada, não executada.** O script `scripts/calibration/decision_regions.py` e a saída `experiments/calibration/weights/weights_selection.json` descritos abaixo ainda não existem; a RDL usa os pesos padrão de `src/core/reasoning.py`.

#### C.5.1 O que se calibra

- **TVS:** `w_sla`, `w_throughput`, `w_stability` e `w_priority`, com `w_energy` = 0,15 fixo. Como o argmax não muda se todos os pesos forem multiplicados pela mesma constante positiva, normaliza-se a soma em 0,85, um simplex de 3 dimensões.
- **EEVS:** `w_qos_ind`, `w_fairness_ind` e `w_viol_ind`, com `w_energy_ind` = 0,20 fixo e soma 0,80, um simplex de 2 dimensões.
- **Agregação do EEVS:** a que for padrão depois do merge de `eevs-aditivo-padrao` (pendência citada no status do `docs/08`), declarada no pré-registro.
- **Valores de preferência fixados** (`w_energy` e `w_energy_ind`): continuam ajustáveis por A1. A avaliação confere as decisões nos pontos `DAY`, `NIGHT` e "SLA em risco" do rApp.

#### C.5.2 Por que enumeração exata e não otimização bayesiana

- Em malha aberta, os escores de cada candidata são constantes (sem KPM, `Reasoning.kpm_by_node` fica vazio), e o histórico está desligado (`get_similar_resolutions` devolve `[]` em `memory_module.py` e `sdl_repository.py`).
- Cada decisão do TVS é o argmax de w·s_a sobre as candidatas. Cada decisão do EEVS é o argmax de w·(Q, E, J, −V) sobre os subconjuntos compatíveis. Ambas são lineares em w.
- O cronograma de um cenário é, então, constante dentro das células de um arranjo de hiperplanos w·(s_a − s_b) = 0.
- Um processo gaussiano supõe um objetivo suave, mas aqui o objetivo é feito de platôs com degraus. A otimização bayesiana gastaria avaliações caras do ns-3 para reaprender degraus que a programação linear acha de forma exata e barata.
- A otimização bayesiana volta a fazer sentido na malha fechada do docs/08, em que a decisão depende do KPM e cada avaliação é uma co-simulação. Fica como extensão.

#### C.5.3 Algoritmo (`scripts/calibration/decision_regions.py`, novo, depois da campanha)

1. **Instrumentar sem alterar a decisão.** Interceptar `Reasoning.resolve`, como `run_conflict_experiment.py` já faz com `capture_resolve`. Para cada conflito, gravar o vetor de escores de cada candidata (TVS) ou de cada subconjunto compatível (EEVS).
2. **Hiperplanos.** Para cada par de candidatas, w·(s_a − s_b) = 0, restrito à face de pesos da seção 5.1.
3. **Células do arranjo.** Para cada padrão de sinais viável, resolver um LP de viabilidade com folga. Em cada célula, achar o **centro de Chebyshev** w_c e o raio ρ_c (LP).
4. **Ponto fixo.** Rodar `decide()` (`scripts/certification/run_conflict_experiment.py`) em cada w_c, em todos os cenários de calibração. Uma decisão numa janela muda o estado das seguintes (ações confirmadas, histerese, regras entre células) e pode criar conflitos novos. Os hiperplanos novos entram, e o ciclo se repete até uma rodada sem cronograma novo.
5. **Saída:** para cada região, o sha256 do cronograma por cenário, w_c, ρ_c e a fração do volume da face, estimada com 10⁵ pontos.

**Custo:** a decisão leva mediana de 0,376 ms por janela (710 janelas; `artigos/dados/insights/p1_latencia_resumo.csv`, linha `TODAS`). Mesmo com milhares de pontos e algumas dezenas de janelas por cenário, são minutos de CPU em Python, sem ns-3.

#### C.5.4 Medida de cada cronograma distinto

- **Cronograma igual** (sha256 do `action_schedule.csv`) ao de uma execução B0–B3 da campanha 10 no mesmo cenário: reaproveitam-se as métricas das 5 sementes.
- **Cronograma novo:** vira **rodada de calibração** com as sementes 11001–11005, pelo executor certificado, em `experiments/calibration/weights/<região>/`. Fica fora de `experiments/runs/` e, portanto, fora das análises dos artigos.
- **Orçamento** (fixado antes): se houver mais de 30 pares (cenário, cronograma novo), só se medem as regiões com volume ≥ 1 % da face. As demais ficam "não medidas" e inelegíveis.
- **S8:** os dois cronogramas possíveis (25/75 e 80/20) já estão medidos no pré-registro 07, com 30 ou mais sementes cada. A calibração não precisa de rodada nova no NORI.

#### C.5.5 Objetivo, restrições e seleção

As métricas vêm de `analyze_conflict_runs.py`, na janela de conflito do catálogo, com a média das 5 sementes de calibração.

- **Arrependimento por cenário s e cronograma σ**, sobre todos os cronogramas medidos de s:
  - r_vazão(σ) = (max_σ′ thp − thp(σ)) ÷ max_σ′ thp;
  - r_atraso(σ) = (atraso(σ) − min_σ′ atraso) ÷ min_σ′ atraso.
- **Objetivo:** R(região) = max sobre s e sobre {vazão, atraso} do arrependimento. É o arrependimento minimax: não depende de escala e não cria pesos sobre os pesos. A única escolha de desenho é a lista de métricas, declarada aqui.
- **Restrições:**
  - C1: `unsafe_applied` = 0 em todas as execuções dos cronogramas da região;
  - C2: no S8, cronograma 25/75 (URLLC medida 151,49 contra 76,45 Mb/s).
- **Seleção**, no padrão de `cardl/marl/select.py`:
  1. elegíveis = C1 e C2;
  2. menor R;
  3. empate (diferença < 0,01): maior ρ;
  4. novo empate: menor distância L1 aos pesos padrão;
  5. sem elegível: os pesos padrão ficam, e o fato é relatado.
- **Saída:** `experiments/calibration/weights/weights_selection.json` com a regra, os sha256 das entradas (análise da campanha 10, catálogo, `reasoning.py` e dados do pré-registro 07), todas as regiões e a escolha. Leva `publication_eligible: false` até o pré-registro 13.
- **Robustez relatada:**
  - ρ da região escolhida;
  - a menor diferença de utilidade entre a vencedora e a segunda colocada em todos os conflitos da calibração, com os pesos escolhidos. Hoje, no S8, é 0,0125.

#### C.5.6 Entrega dos pesos

- Hoje o `RDLxApp` cria `Reasoning(self.memory, config={})` (`src/rdl_xapp.py`), e os pesos padrão estão no código.
- Proposta: `RDL_WEIGHTS_FILE` aponta para o `weights_selection.json`, e o sha256 dele vai para o log de decisão. A política A1 continua sobrepondo `w_sla` e `w_energy` (seção 8, C18.1–C18.2).

#### C.5.7 Limites honestos da Parte B

- **Identificabilidade:** com 8 cenários de ns-3 e o S8, várias regiões produzem os mesmos cronogramas em todos os cenários e são indistinguíveis pelos dados. A afirmação possível é sobre **decisões**, não sobre "pesos verdadeiros".
- **Malha aberta:** as regiões valem para propostas fixas do catálogo. Na malha fechada (docs/08), o mapa muda com o estado, e a calibração em malha aberta é só o ponto de partida.
- **Sobreajuste:** a defesa é a avaliação em cenários que não entraram na calibração (S1–S7 e S8b), e não só em sementes novas. Em malha aberta, a decisão não depende da semente, e sementes novas testam só a variância do ns-3.

### C.6 O que reaproveitar da Fase 2

| Componente da Fase 2 | Uso aqui | Observação |
| :-- | :-- | :-- |
| `cardl/marl/calibration.py` (`CapCurve`, `load_curve`, verificação do sha256, interpolação só entre níveis que restringem) | modelo de efeito por fatia (4.2), portado para `src/core/effect_model.py` | a curva original já está no F1 (`experiments/calibration/slice_cap_curve_v5.json`, mesmo sha256) |
| validação fora da amostra da curva (`p2_calibracao_validacao_fora_amostra.csv`) | evidência de que o modelo de efeito acerta no ponto de 25 % | só a 100 MHz e 300 Mb/s |
| `cardl/marl/select.py` (sementes disjuntas; elegibilidade por restrição; desempate lexicográfico; sem elegível, mantém a reserva; JSON com sha256) | protocolo da seleção (5.5) | mesma estrutura de arquivo |
| restrição do CMDP (`cost_limit` = 0,05, `cardl/marl/mappo.py`) | ideia da guarda de SLA (4.4) e da restrição C2 | sem Lagrange: a busca é exaustiva |
| **Não reaproveitar:** a política MAPPO e o ambiente (`cardl/marl/env.py`) | — | o ambiente é estilizado. A energia dele é a soma dos tetos, e a observação tem lacuna entre treino e implantação (`p2_lacuna_observacao.csv`): no NORI, a demanda cai no valor neutro porque `DRB.UEThpDl` sai 0. Usá-lo como substituto do ns-3 traria essas limitações para a calibração |

### C.7 Etapas

| Etapa | Entrega | Gate |
| :-- | :-- | :-- |
| W0 | campanha 10 concluída e analisada; merge de `eevs-aditivo-padrao` decidido | — |
| W1 | Parte A: campos `scope`, `slice_sst` e `ratio_kind`; `effect_model.py`; escores novos; guarda; motivo `SLA_PROTECTION`; perfil de backend; baselines `B3S` e `B3C` no driver nativo e no NORI | testes de unidade; S8 com os KPM gravados do pré-registro 07, reprocessados offline, dá 25/75 |
| W2 | `decision_regions.py`; mapa de regiões; tabela H14.0 | ponto fixo atingido; B3S = B3 em todos os cenários do ns-3 |
| W3 | rodadas de calibração (seção 5.4) | orçamento respeitado; todas as execuções `SUCCESS` ou relatadas |
| W4 | `weights_selection.json` | regra aplicada sem intervenção manual |
| W5 | pré-registro 13 commitado antes da avaliação | seção 9 |
| W6 | avaliação e artigos (números só pelos scripts) | — |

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

Formato dos pré-registros 08–10. É fechado e commitado depois de W4 e antes da avaliação.

#### C.1 Objetivo

Avaliar, fora dos dados de calibração:

- (a) o modelo de efeito por fatia com a guarda de SLA (`B3S`, pesos padrão);
- (b) o modelo de efeito com os pesos calibrados (`B3C`);

contra o RDL-N1 atual (`B3`), na RAN simulada (ns-3) e com E2 real (NORI).

#### C.2 Estado do código

- O commit deste pré-registro, o mesmo da avaliação.
- O `weights_selection.json` (sha256 citado aqui) e a curva `slice_cap_curve_v5.json` (sha256 `d7c2f54e…8282d`).
- Agregação do EEVS declarada.

#### C.3 Desenho

- **Verificação determinística (H14.0, antes do registro, sem ns-3):** cronogramas de B3, B3S e B3C em todos os cenários do catálogo e do S8b, anexados como tabela, como no pré-registro 09 §2.
- **ns-3, cenários de calibração** (S9, S10, S11, S12, S13, S15, G1 e G2): **só** os cenários em que o cronograma do B3C difere do B3. Onde são iguais, os braços são idênticos por construção e isso é relatado.
  - Baselines B3 e B3C.
  - Sementes **14001–14005**, nunca rodadas, as mesmas nos dois baselines.
- **ns-3, cenários fora da calibração** (S1 a S7; S0 como controle sem conflito): mesma regra.
  - Baselines B3 e B3C.
  - Sementes 14001–14005.
- **NORI:**
  - S8 com B2, B3, B3S e B3C nas sementes **5101–5110**;
  - S8b (catálogo novo: xSlice com teto eMBB de 35 % e prioridade 90, contra eMBB com 55 % e prioridade 60; mesma condição do S8, 100 MHz e 300 Mb/s) com B2, B3, B3S e B3C nas sementes **5201–5210**.
  - São 10 sementes em cada, porque o S8 mostrou desvio-padrão < 0,01 Mb/s entre sementes (pré-registro 07). O que as sementes testam no NORI é a cadeia e a reprodutibilidade.
- **Duração:** estimada depois de H14.0, porque depende de quantos cenários divergem. As durações dos cenários S9–G2 vêm do pré-registro 10.
- **Comandos** (em primeiro plano, no painel Terminal):

  ```bash
  bash scripts/run_native_campaign.sh --scenarios "<cenários com B3C ≠ B3, da tabela H14.0>" \
    --baselines "B3 B3C" --seeds 14001-14005 --jobs 2
  bash scripts/run_nori_campaign.sh --scenarios "S8" --baselines "B2 B3 B3S B3C" --seeds "$(seq -s ' ' 5101 5110)"
  bash scripts/run_nori_campaign.sh --scenarios "S8b" --baselines "B2 B3 B3S B3C" --seeds "$(seq -s ' ' 5201 5210)"
  ```

#### C.4 Hipóteses e critérios

| Hipótese | Onde | Critério |
| :-- | :-- | :-- |
| H14.0 (determinística) | todos | os cronogramas do B3, do B3S e do B3C são os da tabela anexada, em todas as sementes. B3S = B3 em todos os cenários do ns-3 |
| H14.1 | S8, NORI | B3S e B3C aplicam 25/75 em 10/10 sementes. A vazão da URLLC depois do Control fica a ±1 % de 151,49 Mb/s, e a total a ±1 % de 246,73 Mb/s (B0/B2 do pré-registro 07) |
| H14.2 (modelo de efeito fora da calibração) | S8b, NORI | em cada baseline, a vazão medida por fatia depois do Control fica a ±5 % da prevista pela curva para as cotas aplicadas (35/65: eMBB 132,75 e URLLC 151,49; 55/45: 151,49 e 151,49 Mb/s), em ≥ 9/10 sementes. A escolha de cada braço é a da H14.0. Com os pesos padrão, o B3S deve escolher 35/65 (seção 4.6) |
| H14.3 (segurança) | ns-3 e NORI | `unsafe_applied` = 0 em todas as execuções do B3S e do B3C; nenhum Control fora de 0–100 no NORI |
| H14.4 (replicação) | cenários de calibração com B3C ≠ B3 | o sinal da diferença pareada B3C − B3 em `thp_conflict` e em `delay_conflict_ms`, medido na calibração, repete-se em ≥ 4/5 sementes novas, em cada cenário |
| H14.5 (não inferioridade fora da calibração) | S1–S7 com B3C ≠ B3 | em cada cenário: média pareada de `thp_conflict` do B3C ≥ 0,95 × a do B3, e de `delay_conflict_ms` ≤ 1,10 × a do B3 (margens do pré-registro 09, H10.3) |

- **Descritivo:**
  - vazão por fatia e total no NORI, com diferenças pareadas B3S − B2 e B3C − B2 (no S8b, quanto custa escolher pela prioridade);
  - no ns-3, `thp_pre`, `thp_conflict`, `thp_post`, `delay_conflict_ms`, ações e oscilações, com IC 95 %;
  - decisões nos pontos A1 `DAY`, `NIGHT` e "SLA em risco" (cronograma, sem ns-3).
- **Regra de adoção** (fixada aqui):
  - a Parte A vira padrão se H14.0–H14.3 forem confirmadas;
  - os pesos calibrados viram padrão se H14.0–H14.5 forem confirmadas;
  - caso contrário, ficam como opção, e o resultado negativo vai para os artigos com o mesmo destaque.

#### C.5 Regras de relato

- Iguais às do pré-registro 10: `--retry-failed` uma vez; retomada depois de interrupção; execuções incompletas refeitas desde o início.
- Nenhuma execução de avaliação volta para a calibração. Um novo `weights_selection.json` exige um novo pré-registro com sementes novas.
- Nada fixado aqui é alterado depois de ver os dados.

### Apêndice A: cálculo da margem do S8 sob as políticas do rApp

Executado em 2026-11-12 com o `.venv` dos artigos, importando `src/` do F1 sem alterá-lo:

```python
import sys
sys.path.insert(0, "<raiz do XApp-RDL-F1>")
from src.core.reasoning import Reasoning
from src.conflict_types import XAppAction

class Mem:
    def get_similar_resolutions(self, c): return []

xs = XAppAction(xapp_id="xslice", node_id="gnb_0", parameter="PRB_QUOTA", value=25, priority=90, action_id="x")
eb = XAppAction(xapp_id="embb_throughput", node_id="gnb_0", parameter="PRB_QUOTA", value=80, priority=60, action_id="e")
for name, w in {"padrao": {}, "DAY": {"w_sla": .60, "w_energy": .10}, "NIGHT": {"w_sla": .35, "w_energy": .45},
                "NIGHT alta": {"w_sla": .35, "w_energy": .55}, "SLA em risco": {"w_sla": .75, "w_energy": .10}}.items():
    r = Reasoning(Mem()); r.apply_policy(w)
    u = {a.xapp_id: sum(getattr(r, f"w_{k}") * v for k, v in r._calculate_action_scores(a).items()) for a in (xs, eb)}
    print(name, round(u["xslice"] - u["embb_throughput"], 4))
```

Saída: −0,0125; −0,0108; +0,0925; +0,1292; +0,0042. Para o artigo, este cálculo deve entrar em `artigos/scripts/insights_complemento.py`, para que o número saia do script.

### Fontes

- Código F1: `src/core/reasoning.py`, `src/rdl_xapp.py` (`_apply_a1_policy`), `src/conflict_types.py`, `src/core/proposal_registry.py`, `src/closed_loop/hrdl_slice_loop.py`, `src/e2/v3/codec.py`, `rapps/resource_optimizer_gr.py`, `scripts/certification/run_conflict_experiment.py`, `simulations/ns3/rdl-nr-common.h`, `simulations/ns3/conflicts/catalog.json`, `src/infrastructure/memory_module.py`.
- Código F2: `cardl/marl/calibration.py`, `cardl/marl/select.py`, `cardl/marl/mappo.py`, `cardl/calibration/slice_cap_curve_v5.json`.
- Dados: `artigos/dados/insights/p1_tvs_s8_decomposicao.csv`, `p1_tvs_s8_limiares.csv`, `p1_tvs_s8_sensibilidade.csv`, `p1_g5_s8_recalculado.csv`, `p2_calibracao_validacao_fora_amostra.csv` e `p2_lacuna_observacao.csv`; `docs/preregistros/07_campanha_g5_s8.md` (tabela de resultados); `docs/06` §5.4.
- Cálculos deste desenho: margens sob A1 (Apêndice A); fração do simplex (Monte Carlo com 2·10⁶ pontos); previsões do S8b pela curva v5 (`CapCurve.ratio`: 0,8763 em 35 %; 1,0 em 45 % e 55 %).
