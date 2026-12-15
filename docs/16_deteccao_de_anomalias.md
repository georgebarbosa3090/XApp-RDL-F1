# 16 — Detecção de anomalias no projeto

**Estado:** 2026-11-24. Reúne o que o projeto faz para detectar anomalias, com machine learning ou por regra, e como cada detecção se liga às xApps e à RDL. Os números vêm do treino de 2026-11-22 (docs/12 §10.18) e da execução de validação `val_adqp` do S9.

A única xApp de detecção de anomalias com machine learning é o **AD original do O-RAN SC** (`ric-app-ad`). Ela não age sozinha na rede: alimenta o Traffic Steering. Além dela, há duas detecções por regra, sem ML:

| Detecção | Técnica | Onde | O que faz com o achado |
| :-- | :-- | :-- | :-- |
| AD original (`ric-app-ad`) | Isolation Forest (ML) + análise de causa por regra | processo auxiliar do driver do TS (`scripts/closed_loop/ad_qp_server.py`) | manda as anomalias ao Traffic Steering (RMR 30003) |
| AD emulado | regra (três modos) | driver do TS (`scripts/closed_loop/ts_driver.py`) | o mesmo, no lugar do AD original (controle pareado) |
| Conflito implícito | regra com tolerância e persistência | RDL, nível 3 da governança (`src/core/implicit_conflict.py`) | conflito `IMPLICIT` para a governança (quarentena e teto de prioridade) |

**Descrição:** uma linha por detecção. Só a primeira usa um modelo treinado; as outras duas são regras fixas.

## 1. AD original (`ric-app-ad`): Isolation Forest

**Técnica.** Isolation Forest, um modelo não supervisionado que isola amostras raras com árvores aleatórias. Vem do scikit-learn 1.3.2, num ambiente separado com Python 3.11 e as versões da época dos originais (pandas 1.5.3, statsmodels 0.14.0).

**Treino** (`scripts/closed_loop/treinar_ad_qp.py`), com o próprio código original (`ric-app-ad`, commit `350a975`), nas 15 execuções de aquecimento do ns-3 (`aq_adqp`: S2, S4 e S5 × N12 × sementes 16801–16805; treino com 16801–16804, validação com 16805):

- **Pré-processamento** (`processing.py` do original):
  - descarta as colunas de vizinhas, de geolocalização, de rótulo e de alvo;
  - descarta as colunas constantes e as com correlação acima de 0,98;
  - multiplica a vazão por 1024 e normaliza com o `Normalizer`.
- **Busca de hiperparâmetros:** `RandomizedSearchCV` com 50 sorteios de `contamination`, `n_estimators` e `max_samples`, escolhendo pelo F1 macro na validação. O original não fixa a semente da busca; o script de treino fixa o gerador do numpy em 16800, sem mudar o código original.
- **Rótulo de validação:** o ns-3 não tem rótulo de anomalia. Vale a regra D3 (vazão média do UE em 1 s abaixo de 50 % da oferecida), só para a busca escolher o modelo.

| Item | Valor |
| :-- | :-- |
| Linhas de treino | 62.630 |
| Linhas de validação | 15.741 |
| Variáveis mantidas pelo pré-processamento | `du-id`, uso de PRB, vazão, posição x e y, RSRP, RSRQ e SINR da célula servidora |
| Modelo escolhido | contaminação 0,27, 700 árvores, `max_samples` 0,005 |
| F1 macro na validação | 0,569 |
| Linhas anômalas pela regra D3 | 12,4 % |
| Linhas marcadas como anômalas pelo modelo | 20,7 % |

**Descrição:** valores do `manifest.json` do treino (`experiments/training/ad_qp/`). O modelo marca mais linhas do que a regra D3, e é com ele, sem ajuste, que o TS roda.

**Análise de causa** (`ad_model.CAUSE` do original, sem ML). Para cada UE marcado, compara a amostra com o máximo do próprio UE nos últimos 20 s:

- **Vazão:** degradada se cair abaixo de 30 % desse máximo (limiar de 70);
- **RSRP:** degradado se cair mais de 15 dB;
- **RSRQ:** degradado se cair mais de 10 dB.

Quando vazão e rádio caem juntos, o caso vira classe 2. O original só manda ao TS a classe 1, então quedas explicadas pelo rádio não viram pedido de handover.

## 2. Como o AD se liga às outras xApps

O AD só conversa com o **Traffic Steering original** (`ric-app-ts`, em C++) e com o **QP original** (`ric-app-qp`). Ele não se liga à EnergySaver, à qSlice nem às outras xApps próprias.

1. **KPM:** o KPM do ns-3 chega ao processo auxiliar (`ad_qp_server.py`), que faz o papel do InfluxDB e roda o AD.
2. **AD → TS:** o AD manda as anomalias ao TS pela mensagem RMR 30003, e o TS confirma com a 30004.
3. **TS → QP:** o TS pede previsões ao QP para esses UEs (30000), e o QP responde com a vazão prevista em cada célula (30002).
   - **QP sem modelo:** o QP usa VAR por célula, mas não tem modelo aqui. O uplink é constante nos cenários, e o próprio teste de estacionariedade do QP rejeita a série. Sem modelo, ele repete o último valor.
   - **Ordem dos valores:** o QP responde `[UL, DL]` e o TS lê o primeiro valor como descida; o adaptador entrega `[DL, UL]` (código de ligação declarado, docs/12 §10.18).
4. **Decisão do TS:** o TS decide o handover pelo limiar da política A1 20008. Na malha fechada, o pedido do TS vira uma proposta de `HANDOVER` para a RDL, com prioridade 80.
5. **Arbitragem:** a RDL arbitra a proposta com as das outras xApps, como no S5 (TS × Load Balancer × MRO). O que passar segue pela cadeia E2 até o ns-3.

Na validação curta do S9 (`val_adqp_S9_N12_completo_seed16999`), o AD marcou 18 anomalias, o QP respondeu 136 previsões e saíram 15 handovers. Na campanha `cl_s9s15` (105 execuções), o TS recebeu 4.896 anomalias do AD e fez 3.765 pedidos de handover (painel consolidado, docs/12 §10.21).

**Proveniência.** O cabeçalho do log de cada execução registra o modo do AD e do QP, o sha256 do `manifest.json` do treino e o do modelo do AD (`driver_provenance`).

### 2.1 AD emulado (controle pareado)

O driver do TS (`ts_driver.py`) mantém um AD por regra, usado como controle pareado (`anomaly_mode` no `closed_loop.json`):

- `oferta`: vazão média do UE em `anomaly_window_s` abaixo de `anomaly_frac` × a taxa oferecida;
- `absoluto`: vazão abaixo de um limiar fixo;
- `relativo`: queda contra a média móvel exponencial da vazão do próprio UE.

O modo `ad_original` liga o AD treinado; desde 2026-11-22 é o padrão.

## 3. Detecção por regra dentro da RDL: conflito implícito

A detecção de conflito implícito (`src/core/implicit_conflict.py`, nível 3 da governança, [doc 10 §4](10_governanca_hierarquica_xapps.md)) procura uma anomalia de outro tipo: o KPM contradiz a ação que a RDL confirmou. Cobre dois casos:

- uma célula "desligada" (`CELL_STATE = 0`) que ainda tem tráfego;
- uma fatia que usa mais PRB do que a cota (`PRB_QUOTA`) permite, quando o KPM traz a fatia.

Isso indica alguém agindo por fora da RDL, como a xApp maliciosa (Rogue) dos cenários de teste. A detecção é por regra, com tolerância e persistência: começa 2 s depois do ACK e exige a violação em 3 relatórios seguidos. O achado vira um conflito `IMPLICIT`, tratado pela governança: quarentena e teto de prioridade pela rApp de governança na A1 20000. `TX_POWER`, `SCHEDULER_WEIGHT` e `HANDOVER` não são checados, porque o KPM não traz uma expectativa verificável para eles.

## 4. Limites

- O AD é avaliado com um rótulo derivado (regra D3), não com rótulo de anomalia real; o F1 de 0,569 mede a concordância com essa regra.
- O QP original não tem modelo nestes cenários (só descida), e a previsão por célula vira o tráfego da célula, não a vazão que o UE teria lá: com o QP original, o TS tende a mover o UE para a célula mais carregada (docs/12 §10.18).
- Nenhuma detecção usa ML dentro da RDL; o MAPPO da RDL-N2 decide conflitos, não detecta anomalias.

## 5. O que pode melhorar, e o papel do MAPPO (2026-11-24)

**Efeito medido na campanha `cl_s9s15`** (eventos de handover extraídos com `experiments/closed_loop/extrair_transicoes.py` da Fase 2, sobre as 105 execuções):

| Braço | Handovers do TS | Perda de conexão em até 3 s | Satisfação do UE, mediana antes → depois | Satisfação piorou |
| :-- | :-- | :-- | :-- | :-- |
| N12 e B3 | 396 | 50 (13 %) | 0,80 → 0,99 | 33 de 391 |
| B0 | 739 | 123 (17 %) | 0,80 → 0,99 | 86 de 733 |

**Descrição:** cada linha soma as 35 execuções do braço (N12 e B3 deram os mesmos handovers). Satisfação = vazão do UE no segundo antes e no segundo depois do handover sobre a taxa oferecida. Dos 1.531 handovers do TS com RSRP medido nas duas células, 1.089 (71 %) foram para uma célula com RSRP pior que a de origem, e 208 desses perderam a conexão.

**Leitura.** Para a maioria dos UEs marcados, o handover ajuda (a mediana da satisfação vai de 0,80 a 0,99), mas uma parte relevante perde a conexão. O gargalo maior não é o AD: é o QP sem modelo, que prevê o tráfego da célula e não a vazão do UE nela, e leva o TS a escolher células com sinal pior (docs/12 §10.18).

**Melhorias que mantêm os originais sem alteração** (só dados e treino; aplicadas em 2026-11-25, docs/12 §10.24):
1. **Tráfego de subida no aquecimento:** com uplink não constante, o teste de estacionariedade do QP aceita a série e o VAR por célula passa a ter modelo.
2. **Rótulo real de anomalia:** usar os eventos agendados do `fault_injector` (S13) e degradações controladas no ns-3 como verdade de campo, no lugar da regra D3; o F1 passa a medir detecção, e não concordância com uma regra.
3. **Aquecimento nos cenários onde o TS age:** incluir S9, S11, S13 e S15, além de S2, S4 e S5.

**Melhorias que exigem uma xApp derivada** (declarada como derivada, nunca como original): variáveis das vizinhas (RSRP e RSRQ, hoje descartados pelo pré-processamento), atraso, janelas temporais por UE.

**O MAPPO no lugar do AD: não.** Detecção de anomalia é classificação (o AD separa UE normal de UE degradado); o MAPPO com restrição resolve decisões sequenciais com recompensa e custo. Trocar o Isolation Forest por um agente de RL mudaria o problema e deixaria de ser o AD original.

**O MAPPO usando o AD: sim, na RDL-N2.**
- **Observação:** a marca do AD e o tipo de degradação (vazão, RSRP, RSRQ) do UE do handover podem entrar na observação das famílias com `HANDOVER` (C, D e M; docs/17 §8 da Fase 2). A política aprende a segurar o handover que o AD pediu quando o contexto indica risco, por exemplo destino com RSRP pior.
- **Dados:** a rodada de exploração (`N12X`) mede o que acontece quando um handover do TS é segurado, que é o contrafactual que falta hoje.
- **Limite:** a RDL-N2 só vê o handover do TS quando ele entra num conflito de alta complexidade. Um handover sem conflito vai direto pela RDL-N1 (Safety Guard e Refinement) e o MAPPO não o revisa. Fazer a RDL-N2 revisar toda ação de handover mudaria o papel da RDL, de árbitro de conflitos para revisor de ações; fica como decisão do autor.

## 6. QP por UE: melhoria sugerida pelo autor (2026-11-24)

**Justificativa: discrepâncias entre a documentação, as releases e o código oficiais.**

| # | Ponto | O que a documentação oficial diz | O que o código faz | Discrepância |
| --: | :-- | :-- | :-- | :-- |
| 1 | O que o QP prevê | Overview do QP: "a prediction for both downlink and uplink throughput", por UE e por célula ([overview][qp-doc]). Guia do TS: o QP "outputs Throughput predictions on the Serving and any Neighbor cells" para o UE pedido ([guia do TS][ts-doc]) | VAR sobre os bytes PDCP da célula inteira (`CellReports`, `pdcpBytesUl`/`pdcpBytesDl`), o mesmo valor para qualquer UE (`main.py`, `prediction.py`, `qp_config.ini`) | a previsão é da célula, não do UE |
| 2 | Ordem dos dois valores | Guia do TS: cada célula traz "two elements: DL Throughput and UL Throughput predictions"; o TS lê o primeiro como descida (`PredictionHandler`) | `thptparam = [thptUL, thptDL]` (`database.py:123`): o QP responde `[UL, DL]` | contrato invertido entre as duas xApps do mesmo caso de uso; sem o adaptador, o TS compara a subida |
| 3 | Entradas por UE | A variante `ric-app-qp-aimlfw` recebe, por célula, RSRP, RSRQ e SINR do UE, além da carga ([overview][qp-aimlfw]) | o QP base não usa nenhuma medida de rádio do UE | a direção existe numa variante, sem modelo publicado |
| 4 | Decisão do TS | Guia do TS: handover quando a descida da servidora está 5 % abaixo da de alguma vizinha (A1 20008); a primeira célula da mensagem é a servidora | igual (`ts_xapp.cpp`); o QP põe a servidora primeiro (`cells()`: `srvc + nbc`) | sem discrepância; o erro vem dos pontos 1 e 2 |
| 5 | Maturidade do modelo | Notas de versão do QP, 0.0.4 (2021-07-07): "Add actual protoype ML prediction code" | VAR por célula, treinado sob demanda na primeira previsão | a própria release chama o modelo de protótipo |

**Descrição:** cada linha compara a documentação pública do O-RAN SC com o código dos clones usados aqui. Nenhuma página oficial lida registra os pontos 1 e 2 como limitação conhecida; as páginas do wiki com o desenho da Release B não puderam ser lidas.

**Releases e commits usados.**

| xApp | Commit usado | `git describe` | Imagem publicada (`container-tag.yaml` e `releases/`) | Última entrada das notas de versão | Discrepância |
| :-- | :-- | :-- | :-- | :-- | :-- |
| QP (`ric-app-qp`) | `9c6dfa7` (2026-05-14) | `0.0.5-9-g9c6dfa7` | 0.0.5 (ref `30a9743`) | 0.0.6 (2022-12-15: Python 3.11 e RMR 4.9.0) | as notas anunciam a 0.0.6, mas nenhuma imagem 0.0.6 foi publicada |
| AD (`ric-app-ad`) | `350a975` | `1.0.0-12-g350a975` | 1.0.0 | 1.0.2 (2023-12-12) | as notas vão até a 1.0.2, a imagem publicada é a 1.0.0 |
| TS (`ric-app-ts`) | `beb44e0` (2026-09-30) | sem tag alcançável | 1.2.5 (ref `c847380`) | — | o commit usado é posterior à imagem 1.2.5 |

**Descrição:** versões lidas nos próprios repositórios (`git describe`, `container-tag.yaml`, `releases/*.yaml`, `docs/release-notes.rst`). O projeto usa o código dos commits indicados, não as imagens publicadas; as diferenças entre notas e imagens não mudam a lógica de decisão usada aqui, mas precisam constar no relato.

**Conclusão:** como os pontos 1 e 2 não aparecem na documentação nem nas notas de versão oficiais, a correção do ponto 2 (adaptador `[UL, DL]` → `[DL, UL]`, docs/12 §10.18) e o QP por UE abaixo são **melhorias sugeridas pelo autor**, não comportamento do original.

[qp-doc]: https://docs.o-ran-sc.org/projects/o-ran-sc-ric-app-qp/en/latest/overview.html
[qp-aimlfw]: https://docs.o-ran-sc.org/projects/o-ran-sc-ric-app-qp-aimlfw/en/latest/overview.html
[ts-doc]: https://docs.o-ran-sc.org/projects/o-ran-sc-ric-app-ts/en/latest/user-guide.html

**Melhoria** (`scripts/closed_loop/qp_ue.py`): regressão da vazão de descida que o UE teria em cada célula, com o RSRP e o RSRQ do UE naquela célula, a carga e o número de UEs dela e a taxa oferecida ao UE (`HistGradientBoostingRegressor` com restrições monotônicas). O treino usa o UE na célula servidora e os handovers do aquecimento (destino no instante da decisão, vazão no segundo seguinte). A saída tem o formato do QP original, já na ordem `[DL, UL]` que o TS lê, e passa pelo mesmo caminho (RMR 30002). O TS e o AD continuam os originais, sem alteração. Modo `qp_mode: ue` no `closed_loop.json` (padrão desde 2026-11-24); `qp_mode: original` continua para comparação pareada. A proveniência vai no cabeçalho do log (`driver_provenance.qp_ue`).

**Treino** (aquecimento `aq_adqp`, validação na semente 16805): 63.625 amostras de treino e 15.932 de validação na célula servidora (erro médio 0,63 Mb/s, R² 0,85); 85 handovers de treino e 13 de validação (erro médio 1,78 Mb/s).

**Avaliação contra os handovers do `cl_s9s15`** (o que o QP por UE teria decidido em cada handover que o TS pediu, com o limiar de 5 % da A1 20008):

| Handovers do TS | Quantos | Perda em até 3 s | RSRP destino − origem (mediana) | Satisfação piorou |
| :-- | :-- | :-- | :-- | :-- |
| o QP por UE pediria | 184 | 17 (9,2 %) | +8,6 dB | 8 de 184 (4,3 %) |
| o QP por UE seguraria | 1.347 | 206 (15,3 %) | −14,0 dB | 144 de 1.331 (10,8 %) |

**Descrição:** cada handover do TS nas 105 execuções, classificado pela previsão do QP por UE no instante da decisão. Uma primeira versão, só com as amostras da servidora e sem restrições, extrapolava para RSRP muito baixo e pediria justamente os piores handovers (37 % de perda, destino 29 dB abaixo); por isso entraram as restrições monotônicas e as amostras de handover.

**Limites.** A avaliação é por observação: o que teria acontecido com os handovers segurados não foi medido, e a satisfação deles também subiu na mediana (de 0,80 para 1,00). A prova é a comparação pareada em malha fechada (TS com `qp_mode: original` × `ue`). Há só 98 handovers no aquecimento; o próximo aquecimento (S9, S11, S13 e S15 incluídos) aumenta essa base.

## 7. Previsão com margem e previsão na RDL-N2 (2026-11-26)

Melhorias sugeridas pelo autor, das alternativas do relatório "TS, AD e QP". O TS e o AD continuam os originais.

**Alternativa 1: limite inferior conformal.** `qp_ue.py calibrar` mede, em execuções fora do treino, o resíduo normalizado pela oferta, r = (vazão medida − prevista) / oferta, do UE na célula de destino no segundo depois de cada handover aplicado. Com menos de 50 handovers, usa o UE na servidora. O limite inferior é previsão + q · oferta, com q o quantil conformal de nível α (split conformal unilateral: o k-ésimo menor resíduo, k = ⌊α (n + 1)⌋). Sob troca de exemplos, a vazão fica acima do limite em pelo menos 1 − α dos casos. No modo `qp_margem: conformal` do driver do TS (exige `qp_mode: ue` e modelo calibrado), o adaptador entrega ao TS, nas vizinhas, o limite inferior; na servidora, a previsão pontual. O TS original segue comparando vizinha contra servidora + 5 % (A1 20008) e só pede o handover quando até o limite de baixo da vizinha supera a servidora. A calibração fica no manifesto do modelo (`conformal`) e na proveniência do log.

**Teste com dados gravados** (v1 e v3 da comparação justa do §6; calibração nos handovers do `cl_s9s15` da semente 16914, n = 219; avaliação nos 312 handovers do TS da semente 16915, nenhum com perda):

| Modelo e α | q (fração da oferta) | Cobertura no destino (16915) | Pediria sem margem | Pediria com margem | Barrados pela margem |
| :-- | --: | --: | :-- | :-- | :-- |
| v1, α = 0,1 | −0,145 | 85,6 % | 50 (+0,32) | 0 | 50 (+0,32) |
| v1, α = 0,2 | −0,115 | 76,0 % | 50 (+0,32) | 20 (+0,63) | 30 (+0,12) |
| v3, α = 0,1 | −0,145 | 90,4 % | 27 (+0,18) | 0 | 27 (+0,18) |
| v3, α = 0,2 | −0,115 | 80,8 % | 27 (+0,18) | 6 (+0,40) | 21 (+0,12) |

**Descrição:** cada linha é um modelo calibrado; entre parênteses, o ganho médio de satisfação do UE (vazão no segundo depois do handover menos a do segundo antes, sobre a oferta). Os handovers que o TS pediria mesmo com a margem são os de maior ganho; os barrados ganham menos que a média dos segurados (+0,15 na v1). Fonte: `avaliar_qp_conformal.py` sobre os modelos de `qp_ue.py calibrar`.

**Limites.** Com α = 0,2, os 20 handovers que passam na v1 são todos do S15, de UEs com RSRP perto de −180 dBm na origem (praticamente sem sinal): a margem quase desliga o TS nos outros cenários. A cobertura da v1 na semente seguinte (76 %) ficou abaixo dos 80 % prometidos: a garantia vale sob troca de exemplos, e as sementes diferem. Sem perdas de conexão nos dados, o efeito sobre a perda não foi medido. A decisão sai da execução pareada em malha fechada.

**Alternativa 2: a previsão do QP vai à RDL-N2.** Cada proposta de handover do TS leva o campo `qp` (`qp_ue.qp_context`): vazão prevista na origem e no destino, limite inferior no destino (se houver) e oferta do UE, em Mb/s, para qualquer `qp_mode`. Ele entra no `context_features` da ação (`run_conflict_experiment.py`), como a marca do AD, e a Fase 2 o põe na observação das famílias (`qp_flags`: presente, ganho previsto, ganho pelo limite inferior e incerteza, em fração da oferta). Para execuções gravadas antes do campo, `qp_ue.py anotar` recalcula a previsão com o mesmo KPM da janela da proposta, e `extrair_transicoes.py --anotacoes-qp` (Fase 2) a junta às propostas sem `qp`. Na semente 16915 do `cl_s9s15`, as 502 propostas de handover do TS receberam a previsão, e os 52 conflitos da família D (handover × potência) passaram a tê-la na observação. Políticas treinadas antes continuam com a observação antiga (`OBS_DIM_SEM_QP`).

**Execução pareada.** `orchestrator.py --arg-xapp PAPEL.CHAVE=VALOR` (ou `RDL_ARG_XAPP` no `run_closed_loop_pilot.sh`) sobrepõe argumentos do driver nesta execução e fica no cabeçalho do log (`xapp_args_override`). Braços previstos: `traffic_steering.qp_mode=original`, `qp_mode=ue` com a v1 e com a v3, e `qp_margem=conformal`.

**Próximos passos** (relatório "TS, AD e QP"): depois da rodada `aq_ex`, um modelo de efeito único do handover para o QP do TS e para o simulador da RDL-N2, treinado com correção causal pelas propensões do `N12X` (alternativas 3 e 4); no laço lento, o rApp de governança calibra o limiar da A1 20008 pelos resultados medidos (alternativa 5).
