# 06 — Metodologia e resultados

Este documento reúne: [Parte A — Demonstração: S8 com a RDL no SDL real](#parte-a--demonstração-s8-com-a-rdl-no-sdl-real).

> Texto resumido em 2026-12-15; a versão completa está no histórico do git (commit `9b153425`).

## 1. Pergunta avaliada

Quando várias xApps propõem controles conflitantes, a decisão da RDL-N1 leva a um desempenho de rede melhor ou mais seguro que alternativas simples (sem coordenação, FIFO, prioridade estática)?

Esta campanha avalia a **decisão** em malha aberta: as propostas são decididas por cada baseline e as ações resultantes são aplicadas na RAN simulada. Não há E2 nem realimentação de KPM; o closed loop é objeto da pilha NORI (gates G1–G4).

## 2. Desenho

| Elemento | Escolha |
| :-- | :-- |
| Simulador | ns-3.48 (`d2add90`) + 5G-LENA v5.1 (`cedcead`), perfil otimizado |
| Cenários | S0–S7 ([taxonomia](03_cenarios_e_conflitos.md)); S0 é controle sem conflito |
| Propostas | definidas por cenário em [`catalog.json`](../simulations/ns3/conflicts/catalog.json): mesma carga de conflito para todos os baselines e sementes |
| Baselines | B0 sem coordenação; B1 FIFO por janela e alvo; B2 prioridade estática por janela e alvo; B3 RDL-N1 |
| Janela de decisão | 200 ms; em B1–B3 a ação decidida é aplicada no fechamento da janela; em B0, na chegada |
| Atuação | PRB pela máscara de RBGs do escalonador; potência via `NrGnbPhy::SetTxPower`; handover X2 escalonado em 10 ms por UE |
| Sementes | 1001–1005, pareadas (mesma semente em todos os baselines de um cenário) |
| Medição | vazão e atraso por célula a cada 100 ms nos `UdpServer` dos UEs (`rdl_kpi_timeseries.csv`); ações aplicadas (`rdl_actuation_log.csv`) |

### 2.1 Como o B3 usa a RDL-N1 real

O driver ([`run_conflict_experiment.py`](../scripts/certification/run_conflict_experiment.py)) instancia a `RDLxApp` e chama `_process_action_group` para as propostas de cada janela, como a xApp faria em operação. Duas adaptações, ambas registradas no `decision_log.json`:

- o relógio do Refinement (histerese) é substituído pelo relógio simulado;
- o despacho E2 é capturado em vez de enviado; a ação capturada vira linha do cronograma e é registrada como confirmada (na simulação, a atuação é garantida).

### 2.2 Métricas

| Métrica | Definição |
| :-- | :-- |
| Vazão antes / no conflito / depois | média da vazão agregada (soma das células) nas janelas antes, durante e depois do intervalo de conflito do catálogo |
| Atraso no conflito | atraso médio fim a fim ponderado por pacote durante o conflito |
| Ações aplicadas, handovers | ações com status `APPLIED` no log de atuação |
| Ações inseguras aplicadas | `TX_POWER` fora de [−10, 43] dBm ou `PRB_QUOTA` fora de [0, 100] que chegaram à RAN |
| Oscilações | trocas de valor num mesmo alvo (gNB, parâmetro) |

Agregação por cenário × baseline: média, desvio-padrão e IC 95% (t de Student) quando n ≥ 2. Fluxos internos do EPC (GTP-C, porta 2123) não entram, porque a medição é feita nos servidores de aplicação dos UEs.

## 3. Proveniência

Cada execução tem manifesto, logs, saídas brutas e hashes em `experiments/runs/nr_<S>_<B>_seed<N>/` (formato em [04 §3](04_instalacao_e_operacao.md#3-executar-um-cenário-com-proveniência)). A análise ([`analyze_conflict_runs.py`](../scripts/certification/analyze_conflict_runs.py)) só usa execuções elegíveis no certificador e lista as ignoradas com o motivo.

Mudanças de método durante a campanha:

- **2026-11-08:** handovers escalonados em 10 ms por UE, e S2, S4 e S5 com `--disableSrs=true`, porque o 5G-LENA v5.1 abortava em handover em massa. As execuções anteriores desses três foram refeitas; as falhas estão em `experiments/runs_failed/`.
- **Semente 1001:** S0, S1, S3 e S7 (só B0 e B3) são anteriores a essa mudança, que não afeta cenários sem handover, mas o `scenario_sha256` difere. No S7, isso ocorre dentro do mesmo conjunto pareado.
- **2026-11-13 (achado 68):** o manifesto passa a gravar o commit completo e as mudanças não commitadas (regra informativa R15). As execuções anteriores não registram se a árvore estava suja.
- **Regressão de decisão:** `tests/integration/test_schedule_replay.py` refaz o cronograma de cada execução nativa e confere o sha256 do manifesto (achado 69).

## 4. Resultados da pilha nativa (malha aberta, sem E2)

**Campanha concluída em 2026-11-08:** S0–S7 × B0–B3 × sementes 1001–1005, 160 execuções nativas (ns-3.48 + 5G-LENA v5.1), todas com `run_status: SUCCESS` e hashes conferidos. Relatório completo, com a tabela por execução: [`reports/conflicts/conflict_analysis_20261108T103510Z.md`](../reports/conflicts/conflict_analysis_20261108T103510Z.md). Certificado: [`reports/certification/certificate_20261108T103515Z.md`](../reports/certification/certificate_20261108T103515Z.md) (G0 CERTIFIED; G1–G6 não certificados, porque a avaliação é em malha aberta).

**Como ler.** Cada linha resume 5 execuções, uma por semente (1001–1005). B0 é a falta de coordenação: cada proposta é aplicada na chegada. B3 é a RDL-N1. B1 (FIFO) e B2 (prioridade estática) são as coordenações simples. Linhas como "B1 = B2 = B3" juntam baselines que geraram exatamente as mesmas ações (§4.1).

**Tabela 4a — Vazão e atraso durante o conflito.** A subcoluna "margem" é a do intervalo de confiança de 95 % (t de Student). Com 95 % de confiança, a média verdadeira está entre a média menos a margem e a média mais a margem. Uma margem grande indica um resultado que muda muito de uma semente para outra.

<table>
<thead>
<tr><th rowspan="2">Cenário</th><th rowspan="2">Baseline</th><th colspan="2">Vazão no conflito (Mbps; maior é melhor)</th><th colspan="2">Atraso no conflito (ms; menor é melhor)</th></tr>
<tr><th>média</th><th>margem</th><th>média</th><th>margem</th></tr>
</thead>
<tbody>
<tr><td>S0</td><td>B0</td><td align="right">2,63</td><td align="right">0,47</td><td align="right">34,50</td><td align="right">12,26</td></tr>
<tr><td>S0</td><td>B1 = B2 = B3</td><td align="right">2,68</td><td align="right">0,49</td><td align="right">29,45</td><td align="right">10,93</td></tr>
<tr><td>S1</td><td>B0</td><td align="right">118,04</td><td align="right">0,02</td><td align="right">17,05</td><td align="right">0,00</td></tr>
<tr><td>S1</td><td>B1 = B2 = B3</td><td align="right"><b>278,97</b></td><td align="right">0,02</td><td align="right"><b>9,14</b></td><td align="right">0,00</td></tr>
<tr><td>S2</td><td>B0</td><td align="right">197,49</td><td align="right">0,06</td><td align="right">7,42</td><td align="right">0,84</td></tr>
<tr><td>S2</td><td>B1 = B2</td><td align="right">197,56</td><td align="right">0,09</td><td align="right">7,48</td><td align="right">0,90</td></tr>
<tr><td>S2</td><td>B3</td><td align="right">193,24</td><td align="right"><b>14,89</b></td><td align="right">26,16</td><td align="right"><b>23,40</b></td></tr>
<tr><td>S3</td><td>B0</td><td align="right">12,20</td><td align="right">0,09</td><td align="right">14,13</td><td align="right">12,72</td></tr>
<tr><td>S3</td><td>B1 = B2 = B3</td><td align="right">11,86</td><td align="right">0,96</td><td align="right">27,86</td><td align="right"><b>44,55</b></td></tr>
<tr><td>S4</td><td>B0</td><td align="right">23,87</td><td align="right">0,19</td><td align="right">152,90</td><td align="right">0,79</td></tr>
<tr><td>S4</td><td>B1 = B2</td><td align="right">23,75</td><td align="right">0,25</td><td align="right">150,23</td><td align="right">1,02</td></tr>
<tr><td>S4</td><td>B3</td><td align="right">23,75</td><td align="right">0,25</td><td align="right">150,23</td><td align="right">1,02</td></tr>
<tr><td>S5</td><td>B0</td><td align="right">9,02</td><td align="right">0,09</td><td align="right">31,09</td><td align="right">6,69</td></tr>
<tr><td>S5</td><td>B1 = B2 = B3</td><td align="right">9,01</td><td align="right">0,11</td><td align="right">30,68</td><td align="right">6,89</td></tr>
<tr><td>S6</td><td>B0</td><td align="right">18,97</td><td align="right">1,74</td><td align="right">94,38</td><td align="right">12,82</td></tr>
<tr><td>S6</td><td>B1</td><td align="right">20,65</td><td align="right">2,14</td><td align="right">63,10</td><td align="right">14,90</td></tr>
<tr><td>S6</td><td>B2</td><td align="right">20,74</td><td align="right">1,87</td><td align="right">67,69</td><td align="right">18,49</td></tr>
<tr><td>S6</td><td>B3</td><td align="right">21,19</td><td align="right">1,41</td><td align="right"><b>51,33</b></td><td align="right">6,67</td></tr>
<tr><td>S7</td><td>B0</td><td align="right">5,54</td><td align="right">0,01</td><td align="right">10,54</td><td align="right">0,35</td></tr>
<tr><td>S7</td><td>B1 = B2</td><td align="right">5,49</td><td align="right">0,01</td><td align="right">13,24</td><td align="right">0,77</td></tr>
<tr><td>S7</td><td>B3</td><td align="right">5,48</td><td align="right">0,01</td><td align="right">13,55</td><td align="right">0,73</td></tr>
</tbody>
</table>

Em negrito: os ganhos que a §4.2 discute (S1 e S6) e as margens que tornam o resultado inconclusivo (S2 e S3).

**Tabela 4b — O que cada baseline fez.** Fora do S2, cada contagem deu o mesmo valor nas cinco sementes, por isso não tem margem. No S2, B0, B1 e B2 fazem o handover em 4 das 5 sementes (todas menos a 1004), daí as médias 5,8 ações e 0,8 handover.

<table>
<thead>
<tr><th rowspan="2">Cenário</th><th rowspan="2">Baseline</th><th rowspan="2">Ações aplicadas</th><th rowspan="2">Handovers</th><th colspan="2">Problemas (menor é melhor)</th></tr>
<tr><th>ações inseguras aplicadas</th><th>oscilações</th></tr>
</thead>
<tbody>
<tr><td>S0</td><td>B0</td><td align="right">2</td><td align="right">0</td><td align="right">0</td><td align="right">0</td></tr>
<tr><td>S0</td><td>B1 = B2 = B3</td><td align="right">2</td><td align="right">0</td><td align="right">0</td><td align="right">0</td></tr>
<tr><td>S1</td><td>B0</td><td align="right">10</td><td align="right">0</td><td align="right">0</td><td align="right">9</td></tr>
<tr><td>S1</td><td>B1 = B2 = B3</td><td align="right">5</td><td align="right">0</td><td align="right">0</td><td align="right"><b>0</b></td></tr>
<tr><td>S2</td><td>B0</td><td align="right">5,8</td><td align="right">0,8</td><td align="right">0</td><td align="right">0</td></tr>
<tr><td>S2</td><td>B1 = B2</td><td align="right">5,8</td><td align="right">0,8</td><td align="right">0</td><td align="right">0</td></tr>
<tr><td>S2</td><td>B3</td><td align="right">5</td><td align="right"><b>0</b></td><td align="right">0</td><td align="right">0</td></tr>
<tr><td>S3</td><td>B0</td><td align="right">10</td><td align="right">0</td><td align="right">0</td><td align="right">9</td></tr>
<tr><td>S3</td><td>B1 = B2 = B3</td><td align="right">5</td><td align="right">0</td><td align="right">0</td><td align="right"><b>0</b></td></tr>
<tr><td>S4</td><td>B0</td><td align="right">11</td><td align="right">1</td><td align="right">0</td><td align="right">0</td></tr>
<tr><td>S4</td><td>B1 = B2</td><td align="right">11</td><td align="right">1</td><td align="right">0</td><td align="right">0</td></tr>
<tr><td>S4</td><td>B3</td><td align="right">10</td><td align="right">1</td><td align="right">0</td><td align="right">0</td></tr>
<tr><td>S5</td><td>B0</td><td align="right">8</td><td align="right">8</td><td align="right">0</td><td align="right">0</td></tr>
<tr><td>S5</td><td>B1 = B2 = B3</td><td align="right">8</td><td align="right">8</td><td align="right">0</td><td align="right">0</td></tr>
<tr><td>S6</td><td>B0</td><td align="right">80</td><td align="right">0</td><td align="right">0</td><td align="right">57</td></tr>
<tr><td>S6</td><td>B1</td><td align="right">55</td><td align="right">0</td><td align="right">0</td><td align="right">9</td></tr>
<tr><td>S6</td><td>B2</td><td align="right">55</td><td align="right">0</td><td align="right">0</td><td align="right">9</td></tr>
<tr><td>S6</td><td>B3</td><td align="right">25</td><td align="right">0</td><td align="right">0</td><td align="right"><b>0</b></td></tr>
<tr><td>S7</td><td>B0</td><td align="right">15</td><td align="right">0</td><td align="right">10</td><td align="right">0</td></tr>
<tr><td>S7</td><td>B1 = B2</td><td align="right">15</td><td align="right">0</td><td align="right">10</td><td align="right">0</td></tr>
<tr><td>S7</td><td>B3</td><td align="right">5</td><td align="right">0</td><td align="right"><b>0</b></td><td align="right">0</td></tr>
</tbody>
</table>

### 4.1 Baselines com o mesmo cronograma

Linhas marcadas "B1 = B2 = B3" ou "B1 = B2" não são coincidência de medição: esses baselines produziram cronogramas de ações byte a byte iguais (mesmo `action_schedule_sha256` no manifesto), e com a mesma semente a simulação é a mesma.

| Cenário | Grupos com cronograma idêntico |
| :-- | :-- |
| S0, S1, S3, S5 | B0 · B1 = B2 = B3 |
| S2, S4, S7 | B0 · B1 = B2 · B3 |
| S6 | B0 · B1 · B2 · B3 (todos diferentes) |

Consequência: em S0, S1, S3 e S5 a campanha não distingue a RDL-N1 de FIFO ou prioridade estática; o que se mede ali é o efeito de coordenar versus não coordenar. A comparação específica da RDL-N1 só existe em S2, S4, S6 e S7.

### 4.2 Leitura

- **S1 (conflito direto de PRB):** coordenar elimina as 9 oscilações e eleva a vazão no conflito de 118 para 279 Mbps, com o atraso caindo de 17,1 para 9,1 ms. O ganho é de qualquer coordenação (B1–B3 decidem igual), não específico da RDL-N1. Sem coordenação, a xApp de energia escreve por último e a cota fica em 30 % na maior parte do tempo.
- **S6 (tempestade de conflitos):** a RDL-N1 aplica 25 ações (contra 55 do B1/B2 e 80 do B0) e zera as oscilações (9 no B1/B2, 57 no B0). O atraso no conflito é o menor: 51,3 ms, com IC 95 % de 44,7 a 58,0 ms. Esse intervalo se sobrepõe aos do B1 e do B2, mas a diferença pareada por semente fica toda abaixo de zero contra os três: B3 − B0 = −43,1 ms (IC de −54,1 a −32,1), B3 − B1 = −11,8 ms (de −23,1 a −0,5) e B3 − B2 = −16,4 ms (de −28,9 a −3,9), com o B3 melhor nas 5 sementes. A vazão não difere de forma distinguível entre os quatro.
- **S7 (injeção de falha):** só a RDL-N1 impede que as 10 ações inseguras (potência de 60 dBm, cota de 150 %) cheguem à RAN; B1 e B2 escolhem por janela e alvo, mas não validam valores. A vazão é igual; o atraso é menor no B0 (10,5 ms contra 13,2–13,6 ms), efeito de redução de interferência e não da arbitragem (achado 3 da seção 6).
- **S2 (handover × QoS):** a RDL-N1 evita o handover (0 contra 0,8 em média), mas o atraso no conflito fica maior e mais variável (26,2 ms, com IC 95 % de 2,8 a 49,6 ms, contra cerca de 7,5 ms) e a vazão mais variável. Resultado desfavorável à RDL-N1 neste cenário, a investigar.
- **S4 e S5 (conflitos entre células):** a RDL-N1 remove uma ação no S4 sem efeito nos KPIs, e o handover ocorre igual; no S5 os quatro baselines aplicam os mesmos 8 handovers. Coerente com a limitação do achado 2 da seção 6 (a percepção não relaciona ações em células diferentes).
- **S0 (sem conflito):** sem diferença distinguível entre baselines, como esperado.

Sobreposição de IC não é um teste de hipótese pareado; com n = 5 os resultados indicam comportamento e não sustentam afirmações estatísticas fortes.

### 4.3 Relatório completo

O relatório [`relatorio_campanha_20261108T110655Z.md`](../reports/conflicts/relatorio_campanha_20261108T110655Z.md), gerado por [`generate_campaign_report.py`](../scripts/certification/generate_campaign_report.py), traz as hipóteses H0–H7 com critérios e vereditos (seis suportadas; H2 e H3 inconclusivas), uma tabela por semente com todas as métricas, as diferenças pareadas B3 − Bx, as conclusões, os comandos de execução no terminal WSL/Ubuntu e o comando ns-3 de cada execução.

### 4.4 Campanhas pré-registradas posteriores (pilha nativa, malha aberta)

Os resultados completos, com as tabelas geradas pelos scripts, ficam nos pré-registros. Resumo:

| Pré-registro | Desenho | Resultado |
| :-- | :-- | :-- |
| [08](preregistros/08_conflitos_entre_celulas_s4_s5.md) | regras entre células; S4/S5 × B0–B3 × sementes 1006–1010 | H9.1 confirmada (10/10); H9.2 refutada no S5/B3 (handovers sem UEs); H9.3 refutada (vazão do S4 menor no B3); no S4 a semente não varia o resultado (achado 54) |
| [08](preregistros/09_eevs_aditivo.md) | EEVS aditivo (B3A) contra a média (B3) em S2, S13 e S15; sementes 12001–12005 | H10.1–H10.3 confirmadas; o B3A evacua a célula em falha no S13; o aditivo virou o padrão (achado 66) |
| [09](preregistros/10_campanha_s9_s15_g1_g2.md) | S9–S13, S15, G1, G2 × B0–B3 × sementes 11001–11005 (S14 excluído antes da campanha) | H11.1–H11.5 confirmadas (5/5); penalidade de atraso no S9 e no S10 (o S15 reproduz o S9 semente a semente); ressalvas de replicação e de natureza das hipóteses no §6 do pré-registro |

**Ablação das regras entre células (pré-registro 13, parte A, 2026-12-23).** B3 contra B3C (o B3 sem as regras entre células), sementes 18001 a 18005, 70 de 70 execuções válidas. Médias na janela de conflito:

| Cenário | Vazão B3 / B3C (Mb/s) | Sementes com B3 maior | Atraso B3 / B3C (ms) | Sementes com B3 maior | Hipótese |
| :-- | --: | :-: | --: | :-: | :-- |
| G2 | 1,8 / 0,2 | 5 de 5 | 4,8 / 16,3 | 0 de 5 | H14.2: atende |
| S13 | 28,0 / 23,2 | 5 de 5 | 5,9 / 10,4 | 0 de 5 | H14.2: atende |
| S5 | 9,8 / 9,1 | 5 de 5 | 8,7 / 31,8 | 0 de 5 | H14.2: atende |
| S11 | 19,8 / 19,7 | 3 de 5 | 15,6 / 21,4 | 0 de 5 | H14.2: não atende (exige 4) |
| S9 | 0,6 / 0,5 | 5 de 5 | 19,7 / 6,6 | 5 de 5 | H14.3: atende |
| S10 | 32,1 / 31,2 | 5 de 5 | 27,3 / 9,5 | 5 de 5 | H14.3: atende |
| S4 | 21,9 / 23,8 | 0 de 5 | 150,4 / 150,8 | 2 de 5 | sem hipótese |

Descrição: para vazão, maior é melhor; para atraso, menor é melhor. As regras ajudam quando impedem desligar uma célula necessária ou desfazer um handover. Elas custam atraso em S9 e S10 e vazão no S4. Não consideram a capacidade da célula que protegem, mas a causa do custo não foi isolada. É malha aberta, sem E2: não se soma à §5.10. Detalhes: [pré-registro 13, §9](preregistros/13_ablacao_conhecimento_rdl_n1.md).

### 4.5 Conhecer a célula vizinha melhora ou piora a rede?

**Ajuda em alguns cenários e custa em outros.** Foram comparadas a RDL-N1 com as regras entre células (B3) e sem elas (B3C), em 70 execuções no ns-3, em malha aberta ([pré-registro 13](preregistros/13_ablacao_conhecimento_rdl_n1.md), parte A).

**Resultado.** Cada cenário tem a sua própria escala: a barra serve para comparar com e sem a regra dentro dele.

![Vazão e atraso com e sem a regra](figures/04_grafo_conhecimento/ablacao_resultados.png)

"Melhorou" e "piorou" exigem o mesmo sentido nas cinco sementes; "varia" é quando elas não concordam.

**Conflitos.** Os sete cenários são quatro situações. Em todas, uma xApp leva usuários da célula 0 para a célula 1, e o pedido de outra xApp atrapalha.

![Os dois pedidos, a decisão sem a regra e com a regra](figures/04_grafo_conhecimento/ablacao_conflitos_por_situacao.png)

- **Onde só houve ganho (G2, S13 e S5):** a regra evitou que as duas células saíssem do ar ou que os usuários ficassem indo e voltando.
- **Onde houve custo (S9, S10 e S4):** a célula 0 continuava ligada. A regra protegeu a célula 1 sem olhar a capacidade dela.
- **Por que 9 de 10:** sem a regra, a trava de 1 s ainda recusa um dos pedidos.

**Conhecimento usado.** Cada linha é uma regra. Em cinza, a que achou o conflito mas não mudou a decisão.

![O que a RDL sabe, a regra, a decisão e onde agiu](figures/04_grafo_conhecimento/ablacao_conhecimento_usado.png)

**O que decidiu foi saber o destino dos usuários, não a lista de células vizinhas.** As decisões do B3 foram refeitas sem a lista. Nos sete cenários, ficaram iguais. No catálogo inteiro, só o S15 mudou, por segurança: a lista faz a RDL recusar um handover para uma célula que não existe.

Limites:

- É malha aberta, com propostas fixas e sem E2. A pergunta com o RIC real está na §4.6.
- No S4, as cinco execuções do B3 são iguais e valem por uma; no S5, só três são distintas.
- O atraso conta só pacotes entregues.
- A causa do custo não foi isolada. A divisão em situações descreve o que se viu nestes sete cenários.

Os grafos vêm do registro de decisões de cada execução; a malha aberta não grava o `kg.json`. Para refazer: [`figuras_ablacao_conhecimento.py`](../scripts/figuras_ablacao_conhecimento.py).

### 4.6 E com o RIC real?

**O critério de não piorar a rede não foi atendido, por causa de um cenário em que as regras não agiram.** São 30 execuções no RIC real, com xApps em execução ([pré-registro 13](preregistros/13_ablacao_conhecimento_rdl_n1.md), parte B).

**Resultado.** Médias de 15 a 25 s, a janela de conflito do catálogo:

![Vazão e atraso com e sem a regra, no RIC real](figures/04_grafo_conhecimento/ablacao_ric_real_resultados.png)

O limite era perder até 5 % de vazão e aumentar até 10 % o atraso. O S11 passou do limite no atraso (+10,7 %), e a H14.4 está **refutada**.

**S11: a diferença não vem das regras.** Nenhuma regra agiu e nenhum pedido foi recusado, nos dois braços. A rede já era diferente antes de a RDL decidir diferente:

![Quando a rede e a decisão passam a diferir, por semente](figures/04_grafo_conhecimento/ablacao_ric_real_divergencia_s11.png)

**Repetimos o S11 sem mudar nada** ([pré-registro 20](preregistros/20_repeticao_s11_ric_real.md#resultados-2026-12-24)): só a RDL-N1, duas vezes por semente, 10 execuções.

![Atraso do S11 por semente, com e sem as regras e nas duas repetições](figures/04_grafo_conhecimento/pr20_atraso_repeticao.png)

- A rede mudou entre as duas repetições em 3 das 5 sementes.
- A variação foi de 5,7 % do atraso, em média. **Ela não chega aos 10 % e não explica os 10,7 %**, pelo critério fixado antes.
- Visto depois dos dados: em 4 das 5 sementes, a repetição 2, com as regras, gerou uma rede idêntica à da execução sem as regras. Nelas, as regras não mudam a rede.
- A causa continua aberta (achado 114 de [07](07_certificacao_e_achados.md)). A H14.4 segue refutada.

![Pedidos, conflitos e decisões do S11 nas dez repetições](figures/04_grafo_conhecimento/pr20_conflitos_s11.png)

Para refazer: [`figuras_pr20.py`](../scripts/figuras_pr20.py).

**G2: aqui houve conflito, e a regra evitou uma queda.** Média das três sementes com conflito, de cinco:

![Os dois pedidos, as decisões e a vazão depois do conflito](figures/04_grafo_conhecimento/ablacao_ric_real_conflito_g2.png)

- Sem a regra, a vazão média de 5,4 a 10 s foi de 1,0 Mb/s, contra 1,8. A rede se recuperou sozinha em cerca de 2,5 s.
- A queda acontece antes da janela medida, e por isso não aparece no gráfico de resultados. É uma observação feita depois, e não uma hipótese confirmada.
- O custo: a célula A não foi desligada, e não houve economia de energia.

**S13: nada a medir.** As xApps não entraram em conflito entre células, e as execuções com e sem a regra são idênticas.

**Conhecimento usado.** Contado no grafo que cada execução deixou no SDL:

![O que a RDL sabe, a regra, a decisão e onde agiu, no RIC real](figures/04_grafo_conhecimento/ablacao_ric_real_conhecimento_usado.png)

Os números não se somam aos da §4.5: a rede e as xApps são outras. Para refazer: [`figuras_ablacao_ric_real.py`](../scripts/figuras_ablacao_ric_real.py).

### 4.7 As duas correções da RDL-N1 funcionam?

**Não o bastante para virar padrão.** São 135 execuções no RIC real, com a prioridade fixa (B2), a RDL-N1 em uso (B3) e a RDL-N1 com as duas correções (B3TR) ([pré-registro 18](preregistros/18_correcoes_rdl_n1.md#resultados-2026-12-24)).

**Resultado.** "Pior" e "melhor" seguem as margens fixadas antes da campanha:

![Satisfação e reversões dos três braços nos oito cenários](figures/04_grafo_conhecimento/pr18_resultados.png)

- **Trava de 1 s:** soltar o retorno recupera o serviço no S1, nas três sementes em que a trava agia. No S6, as reversões dobraram.
- **Termo de vazão:** o S8 não mudou, e o S8B ganhou duas reversões por execução.
- **Segurança:** nenhum comando inseguro com as correções.

**Conflito do S8: a medida apontava o teto certo, e outro peso decidiu.** O teto baixo dava mais vazão total em todas as disputas. O termo de SLA favorece o teto alto, e a política A1 da rApp de energia aumenta o peso dele:

![O conflito do S8, o que entra na nota e quanto cada termo pesa](figures/04_grafo_conhecimento/pr18_conflito_s8.png)

A conta com os pesos de fábrica foi feita depois, disputa por disputa. Ela indica uma causa, mas não mostra o que aconteceria numa execução.

**Conhecimento usado.** O que cada correção acrescenta à decisão, e quantas vezes agiu:

![O que a RDL sabe, a regra, a decisão e onde agiu, no pré-registro 18](figures/04_grafo_conhecimento/pr18_conhecimento_usado.png)

Para refazer: [`figuras_pr18.py`](../scripts/figuras_pr18.py).

### 4.8 Medir o que cada controle move muda a decisão?

**Não.** A medida por fatia e por usuário mostra efeitos que a média da célula esconde, mas a RDL-N1 decide igual ([pré-registro 21](preregistros/21_dependencias_medidas_b3l.md#resultados-2026-12-24)). São 175 execuções que já existiam, sem simulação nova.

**O que cada controle move:**

![Grafo dos controles e dos indicadores que eles movem, comparado com a tabela fixa](figures/04_grafo_conhecimento/pr21_dependencias.png)

**O efeito da cota depende da carga.** Por isso a vazão não passou no critério, que exige o mesmo sentido em 80 % dos casos:

![Mudança na vazão de cada fatia quando o teto da eMBB sobe, em quatro cargas](figures/04_grafo_conhecimento/pr21_cota_por_carga.png)

**Conflitos e decisões.** Refizemos as decisões de 70 execuções com as duas tabelas:

![Conflitos detectados com cada tabela e decisões iguais](figures/04_grafo_conhecimento/pr21_decisoes.png)

- A tabela serve para detectar o conflito, e não para dar nota aos pedidos. Trocá-la muda a contagem, e não o vencedor.
- **Não há campanha do B3L:** a rede teria os mesmos comandos do B3.
- Faltam dados do peso do escalonador e da margem A3: nenhum controle deles está isolado.

Para refazer: [`medir_dependencias.py`](../scripts/closed_loop/medir_dependencias.py), [`refazer_b3l.py`](../scripts/closed_loop/refazer_b3l.py) e [`figuras_pr21.py`](../scripts/figuras_pr21.py).

### 4.9 Medir o atendimento de cada fatia corrige o S8?

**Sim, e sem piorar nenhuma das cinco cargas testadas.** São 75 execuções no RIC real, com a prioridade fixa (B2), a RDL-N1 em uso (B3) e a RDL-N1 com o termo de SLA da cota medido por fatia (B3F) ([pré-registro 22](preregistros/22_termo_sla_medido.md#resultados-2026-12-24)). Por decisão do autor, o termo medido é o padrão da RDL-N1 desde 2026-12-24. Nesta seção e nas anteriores, "RDL-N1 em uso" é o B3, a versão em uso quando as campanhas rodaram.

![Satisfação e reversões dos três braços nas cinco cargas](figures/04_grafo_conhecimento/pr22_resultados.png)

- **Contra a RDL-N1 em uso:** melhor nas cinco. Na S8E, o ganho vem de duas das cinco sementes; na S8D, de três.
- **Contra a prioridade fixa:** empata em três, ganha na S8C e perde na S8E.
- **Segurança:** nenhum comando inseguro.

**Quem ganha e quem paga.** O ganho é da URLLC. Na S8E e na S8D, a eMBB cai e a vazão total também:

![Demanda atendida de cada fatia, da RDL-N1 em uso para a RDL-N1 com o termo medido](figures/04_grafo_conhecimento/pr22_fatias.png)

**O conflito, e quando a medida não basta.** Na S8E, a diferença medida entre os tetos era pequena, e os outros termos seguraram o teto alto:

![O mesmo conflito no S8, onde a medida decide, e na S8E, onde ela perde para os outros termos](figures/04_grafo_conhecimento/pr22_conflito.png)

**Conhecimento usado.** O que a RDL sabe em cada disputa, e quantas vezes isso agiu:

![O que a RDL sabe, a regra, a decisão e quantas vezes, no pré-registro 22](figures/04_grafo_conhecimento/pr22_conhecimento_usado.png)

Para refazer: [`comparar_pr22.py`](../scripts/closed_loop/comparar_pr22.py) e [`figuras_pr22.py`](../scripts/figuras_pr22.py).

## 5. Resultados com E2 real (bancada NORI)

Em ordem cronológica. Comandos em [04](04_instalacao_e_operacao.md) e [05](05_observabilidade_e_campanhas.md); pré-registros em [preregistros/](preregistros/README.md).

### 5.1 Primeira execução E2: E2 Setup real (2026-11-08)

[`nori_rc_demo_seed1`](../experiments/runs/nori_rc_demo_seed1/execution_manifest.json), 10 s, contra o E2Term da Release I: o NORI enviou o E2 Setup Request e recebeu a resposta, e o E2Mgr registrou o nó com três funções RAN (4 CCC, 200 KPM, 300 E2SM-RC v3.01). Sem xApp, não houve subscrição nem Control. Certificador: G0 `CERTIFIED`.

### 5.2 Fase 2: subscrição e Indications KPM reais (2026-11-08)

| Execução | Configuração | Mensagens E2AP | Cadeia identificada | tshark | Indications PCAP ↔ xApp |
| :-- | :-- | --: | :-- | :-: | :-- |
| [`nori_kpm_flowmon_seed1`](../experiments/runs/nori_kpm_flowmon_seed1/execution_manifest.json) | 60 s; SubMgr consultado na porta errada (8080) | 2 | E2 Setup | concorda | sem subscrição |
| [`nori_kpm_flowmon_seed1_r2`](../experiments/runs/nori_kpm_flowmon_seed1_r2/execution_manifest.json) | 60 s; `E2Periodicity` padrão (10 ms) | 11 958 | Setup, Subscription, KPM_t0 | concorda nas 11 958 | 11 954 / 11 954 casadas |
| [`nori_kpm_flowmon_seed1_p1s`](../experiments/runs/nori_kpm_flowmon_seed1_p1s/execution_manifest.json) | 40 s; `E2Periodicity=1` | 84 | Setup, Subscription, KPM_t0 | concorda nas 84 | 80 / 80 casadas |

O E2Term encaminhou cada Indication à xApp com os mesmos bytes vistos no fio. **G1 `CERTIFIED`** com `_r2` e `_p1s`.

### 5.3 Fase 3: RIC Control E2SM-RC com ACK (2026-11-08)

**Achado que motivou o patch.** O NORI `8a30867` aplica o RIC Control da função 300, mas nunca responde com ACK. O chart aplica o [`0001-rc-control-ack.patch`](../deploy/helm/nori-ns3/files/patches/0001-rc-control-ack.patch), que confirma só depois de decodificar ao menos uma cota. **A bancada que certifica G3 é, portanto, um NORI modificado.**

[`nori_rc_control_seed1`](../experiments/runs/nori_rc_control_seed1/execution_manifest.json) (40 s, cotas fixas): cadeia completa no PCAP (E2 Setup, Subscription, KPM_t0, Control, ACK em 1,9 ms, KPM_t1), com o tshark de acordo nas 86 mensagens. **G3 `CERTIFIED`**; G4 não, porque o Control era fixo (`FIXED_PROBE`), sem decisão do RDL-N1.

- O tshark 4.2 não disseca o E2SM-RC v3: a confirmação independente cobre o E2AP do Control e do ACK.
- A vazão não mudou: a 100 Mb/s por UE, a célula não satura.

### 5.4 Fase 4: decisão do RDL-N1 sobre o KPM_t0 e efeito na RAN (desenhos v1–v5, 2026-11-08)

**Desenho.** O KPM_t0 vira estado; sob congestionamento, duas políticas de referência propõem tetos para a eMBB (40, prioridade 90; 80, prioridade 60), e o conflito vai ao pipeline real da RDL ([`hrdl_slice_loop.py`](../src/closed_loop/hrdl_slice_loop.py)). O efeito é medido na série do FlowMonitor por fatia ([`slice_effect.py`](../scripts/certification/slice_effect.py)): uma fatia com teto abaixo da sua parte deve perder vazão, e as demais, não. O certificador só aceita G4 com veredito `CONSISTENT`.

| Desenho | Resultado |
| :-- | :-- |
| v1 ([`nori_hrdl_loop_seed1`](../experiments/runs/nori_hrdl_loop_seed1/execution_manifest.json)) | cadeia completa, decisão 40/60, ACK em 14,8 ms; nenhuma fatia perdeu vazão: `INCONSISTENT`, G4 `NOT_CERTIFIED`. A expectativa tomou a parte da vazão como parte dos PRBs |
| v2 ([pré-registro](preregistros/01_fase4_v2.md)) | calibração com 30 % nas duas fatias inválida; avaliações não rodadas |
| v3 ([pré-registro](preregistros/02_fase4_v3.md)) | calibrações 30/70 e 70/30 inválidas; hipótese da soma 100 % refutada; avaliações não rodadas |
| v4 ([pré-registro](preregistros/03_fase4_v4.md)) | curva inválida pela janela pré-registrada. A análise exploratória mostrou que **a cota funciona e é linear** (~3,8 Mb/s por ponto percentual de PRB), mas o efeito só começa ~12 s simulados depois do Control |
| v5 ([pré-registro](preregistros/04_fase4_v5.md)) | janela ancorada na aplicação do Control: nas três avaliações, decisão 80/20 e URLLC de 151,49 para 76,44–76,45 Mb/s (erro de 1,3 %). `CONSISTENT`, e o **G4 foi certificado** |

As políticas e a regra não foram reajustadas depois de ver os resultados. Limitações do sensor KPM nessa fase: `RRU.PrbUsedDl` do nó passa dos PRBs disponíveis, e `DRB.UEThpDl` saía sempre 0 (achados 30 e 31).

### 5.5 Campanha NORI S0–S8 × 1001–1005 (2026-11-09)

45 execuções, todas concluídas ([resumo](../reports/nori/resumo_campanha_nori_20261109T015402Z.md); certificado `reports/certification/certificate_20261109T015457Z.md`).

| Cenário | Execuções | Cadeia completa | Efeito `CONSISTENT` | Observação |
| :-: | --: | --: | --: | :-- |
| S0, S1, S2, S6, S8 | 5 cada | 5 | 4 | semente 1005: ver achado 42 |
| S3, S4, S5 | 5 cada | 0 | 0 | sem nada atuável, portanto sem Control (`NOT_TESTABLE`) |
| S7 | 5 | 5 | 0 | regra de previsão no teto de 30 %: ver achado 41 |

O tshark concordou com o dissecador nas 45. Nas 30 com Control, a decisão foi do RDL-N1 sobre o KPM_t0, o ACK foi correlacionado e a eMBB não perdeu vazão. Certificador: G0, G1, G3 e G4 (23 cadeias) `CERTIFIED`; G5 `NOT_CERTIFIED`, com 5 sementes de 30.

Vazão da URLLC antes e depois do Control:

| Teto URLLC | Sementes 1001–1004 (antes → depois, Mb/s) | Previsão v5 | Semente 1005 (antes → depois, Mb/s) | Depois/antes |
| --: | :-- | --: | :-- | --: |
| 15 % (S6) | 151,49 → 56,25 | 56,95 | 75,74 → 28,10 | 0,371 |
| 20 % (S0, S2, S8) | 151,49 → 76,44 | 75,50 | 75,74 → 38,14 | 0,505 |
| 25 % (S1) | 151,49 → 95,24 | 95,22 | 75,74 → 47,52 | 0,628 |
| 30 % (S7) | 151,49 → 113,98 | 91,45 | 75,74 → 56,87 | 0,752 |

Achados exploratórios ([07 §4](07_certificacao_e_achados.md)): a regra v5 erra a previsão no teto de 30 % (41); com a semente 1005, a vazão de base cai pela metade e a curva em Mb/s absolutos deixa de valer, mas a razão depois/antes é a mesma (42); em 6 das 45 execuções, a xApp perdeu o primeiro par de Indications (43). A correção virou o [pré-registro v6](preregistros/05_fase4_v6.md), com sementes novas.

### 5.6 Avaliação do desenho v6 (sementes 2001–2005, 2026-11-09)

As 30 avaliações pré-registradas em [docs/preregistros, v6](preregistros/05_fase4_v6.md) saíram `CONSISTENT` pela regra v6 (previsão relativa à vazão antes do Control), com erro de no máximo 0,03 %. Pela regra v5, 25 saíram `CONSISTENT` e os cinco S7 saíram `INCONSISTENT`.

| Hipótese | Resultado |
| :-- | :-- |
| H6.1 (cadeia E2 completa, decisão do RDL-N1 sobre o KPM_t0, ACK, tshark) | cumprida nas 30 |
| H6.2 (≥ 27 de 30 `CONSISTENT` pela v6) | cumprida: 30 de 30 |
| H6.3 (os cinco S7, teto de 30 %, `CONSISTENT`) | cumprida |
| H6.4 (invariância à vazão de base) | não testada: as cinco sementes deram 151,49 Mb/s |

Resumo em [`resumo_campanha_nori_20261109T043933Z.md`](../reports/nori/resumo_campanha_nori_20261109T043933Z.md). Com a v6 adotada no certificador, sem efeito retroativo, o G4 passou a 53 cadeias (`certificate_20261109T045007Z`).

### 5.7 Avaliação do desenho v7: banda de 50 MHz (sementes 4001–4005, 2026-11-09)

O [pré-registro v7](preregistros/06_fase4_v7.md) testou a H6.4 reduzindo a banda para 50 MHz (URLLC com vazão de base de 40 Mb/s). As 30 avaliações saíram `INCONSISTENT` pela regra v6, todas com cadeia E2 completa: **H6.4 refutada para mudança de banda.** Pela análise exploratória, o teto age em PRBs absolutos da portadora. Por exemplo, URLLC a 20 % de 50 MHz → 37,46 Mb/s, igual a 10 % de 100 MHz. A regra v6 continua válida na banda da calibração (100 MHz), onde foi confirmada.

### 5.8 Campanha do G5: S8 × B0–B3 × 30 sementes (2026-11-09)

O [pré-registro da campanha do G5](preregistros/07_campanha_g5_s8.md) rodou o S8 com os quatro baselines e E2 real nas sementes 5001–5033. Três pares foram perdidos e repostos, declarados antes das execuções de reposição: um pela corrida no disparo da decisão do B0 (5012), dois pela perda de registro do E2Term no RIC (5028 e 5029). **G5 `CERTIFIED`, com 30 pares.** Todas as execuções válidas saíram `CONSISTENT` pela regra v6, com as cotas previstas: B0 com dois Controls e 25/75 final, B1 80/20, B2 25/75, B3 80/20. Na vazão total, o RDL-N1 e o FIFO dão 227,93 Mb/s, e o B0 e o B2 dão 246,73 Mb/s, sem hipótese de superioridade pré-registrada. Resumo em [`reports/nori/resumo_campanha_nori_20261109T130646Z.md`](../reports/nori/resumo_campanha_nori_20261109T130646Z.md); certificado `certificate_20261109T130613Z`: G0, G1 (249), G3 (230), G4 (84) e G5 `CERTIFIED`, G6 `NOT_CERTIFIED`.

### 5.9 Campanha S0–S8 com o SDL real (2026-12-02)

Primeira campanha com a RDL guardando o estado no DBaaS do RIC, na Release J: 45 execuções `nori_S{0..8}_B3_seed950{1..5}` e 10 `nori_S8_B3_xapps_seed96{01..10}` (xApps em pods). O certificador aprovou G0, G1, G3 e G4 (30 cadeias) nas 55 ([certificado](../reports/certification/certificate_20261202T194028Z.md)). A demonstração passo a passo está em [06, Parte A](06_metodologia_e_resultados.md#parte-a--demonstração-s8-com-a-rdl-no-sdl-real), e o que ela mostrou sobre o alcance do NORI em S0–S15, em [09](09_bancada_nori.md).

### 5.10 RDL-N1 contra B0, B1 e B2 no RIC real (2026-12-18 a 2026-12-20)

Campanha do [pré-registro 17](preregistros/17_rdl_n1_b0_b3_ric_real.md): 8 cenários × 4 braços × 5 sementes, 160 execuções válidas no NORI v3.00, em malha fechada.

- **Segurança (S7):** nenhum comando inseguro chegou à RAN com a RDL-N1; com cada uma das outras regras, 25.
- **Célula saturada (S8):** a RDL-N1 atende pior que a prioridade fixa: 0,355 contra 0,482.
- **Estabilidade (S6):** a RDL-N1 não reduziu as reversões, e a satisfação foi pior (0,667 contra 0,718).
- **Outros:** pior no S1, por pouco; melhor no S3, por causa de uma semente; igual em S0, S2 e S5.
- **Registro:** as 979 propostas à RDL-N1 têm destino e motivo.

**O que foi confirmado e o que foi refutado.** A campanha rodou no cluster "casa", no commit `b1e99a1b`, sementes 18301 a 18305.

| Hipótese ou medida | Resultado | Números | Causa registrada |
| :-- | :-- | :-- | :-- |
| H17.1: a RDL-N1 impede comandos inseguros (S7) | **confirmada** | 0 comandos inseguros, contra 25 em cada braço simples | Safety Guard (26 recusas) e quarentena por A1 (19) |
| H17.2: a RDL-N1 atende pior com a célula saturada (S8) | **confirmada, contra a RDL-N1** | −0,126 de satisfação; URLLC com 79,8 Mb/s, contra 143,0 | o termo de vazão do TVS favorece o teto alto |
| H17.3: a RDL-N1 causa menos reversões (S6) | **refutada** | 42 reversões, contra 32; o sentido muda com a semente | a xApp recusada pede de novo: 688 propostas, contra 248 |
| Satisfação no S6 (exploratória) | pior | −0,051, com perda nas cinco sementes | a mesma; a causa não foi isolada |
| Satisfação no S1 (exploratória) | pior, frágil | −0,022; o IC de 95 % inclui zero | a trava de 1 s segura a volta da potência, em duas sementes |
| Satisfação no S3 (exploratória) | melhor, frágil | +0,033 contra B0; o IC de 95 % inclui zero | uma semente; não é vantagem demonstrada |
| S0, S2 e S5 | iguais | dentro da margem de 0,02 | quase sem disputa |
| Registro | completo | 979 de 979 propostas com destino e motivo | — |

Descrição: resultado de cada hipótese e das medidas sem hipótese. Diferenças são do B3 contra o B2, salvo indicação.

**Como ler junto com as outras campanhas:**

- **Tempo de decisão: 2,3 ms** (mediana do B3, só com as janelas que têm proposta). Um valor de 0,5 ms citado antes incluía janelas sem proposta e não deve ser usado.
- **S1 a S3 da bancada local não se somam a estes.** Rodaram em outro commit (`b33c1922`), sem as correções dos achados 107 e 108.
- **O S6E, com 6 a 12 xApps, perde urgência.** O S6 já mostra muitos conflitos, e repetir a mesma regra em escala maior tende a repetir a perda.

**Ordem das próximas campanhas, por importância** (definida em 2026-12-23):

| Ordem | Campanha | Pergunta | Situação |
| --: | :-- | :-- | :-- |
| 1 | [Pré-registro 13](preregistros/13_ablacao_conhecimento_rdl_n1.md), parte A: B3 contra B3C, 70 execuções no ns-3 | conhecer a vizinhança melhora a rede, e a que custo em atraso? (H14.2 e H14.3) | concluída em 2026-12-23: ganho de vazão em 3 dos 4 cenários previstos e custo em atraso nos outros 2 (§4.4) |
| 2 | [Pré-registro 18](preregistros/18_correcoes_rdl_n1.md): correção do termo de vazão e da trava de 1 s, 135 execuções no RIC real | as causas das perdas no S8 e no S1 são essas? (H18.1 a H18.3) | concluída em 2026-12-24: o S1 melhora sem a trava, o S8 não muda, e as reversões sobem no S6 e no S8B; o B3 continua em uso (§4.7) |
| 3 | Pré-registro 13, parte B: malha fechada no RIC real, 30 execuções em G2, S13 e S11 | com xApps em execução, as regras entre células não pioram a rede? (H14.4) | concluída em 2026-12-23: H14.4 refutada pelo atraso no S11, onde nenhuma regra agiu; no G2, a regra evitou uma queda curta (§4.6) |
| 4 | B3L: dependências entre parâmetro e KPI aprendidas dos registros | medir por fatia e por usuário, com o sentido do efeito, revela dependências que a média da célula esconde? | concluída em 2026-12-24, sem simulação ([pré-registro 21](preregistros/21_dependencias_medidas_b3l.md)): revela, mas nenhuma decisão muda; sem campanha (§4.8) |
| 5 | [Pré-registro 22](preregistros/22_termo_sla_medido.md): termo de SLA da cota medido por fatia, 75 execuções no RIC real | medir o atendimento de cada fatia corrige a perda no S8, sem piorar outra carga? (H22.1 a H22.4) | concluída em 2026-12-24: corrige, e nenhuma das cinco cargas piora; na S8E ainda perde da prioridade fixa; o termo medido virou padrão em 2026-12-24 (§4.9) |
| 6 | S6E, com 6 a 12 xApps | a perda sob muitos conflitos cresce com a escala? | sem urgência |
| 7 | Coleta N12X, treino e variações da RDL-N2 | Fase 2 | depois das anteriores |

Descrição: ordem de execução. O [pré-registro 20](preregistros/20_repeticao_s11_ric_real.md), com 10 execuções que medem quanto o S11 varia com a mesma semente, foi concluído em 2026-12-24, depois do 18 (§4.6). O resultado publicado do pré-registro 17 não muda com nenhuma delas.

O ganho demonstrado é de segurança e de registro, e não de desempenho da rede. Causas, limites e evidência: [relatório técnico](../reports/avaliacao/relatorio_tecnico_rdl_n1_pr17_20261223.md).

## 6. Malha fechada

Desde 2026-11-18, os cenários também rodam em malha fechada: as propostas vêm das xApps em execução, que leem o KPM do ns-3 a cada janela, e não do catálogo. O desenho está em [08](08_malha_fechada.md). A campanha confirmatória, com S0–S15, G1 e G2 e os braços B0, B3, N12 e N12G, é a do [pré-registro 11](preregistros/11_campanha_malha_fechada_s0_s15.md), interrompida em 2026-12-15 por dois defeitos ([achados 87 e 88](07_certificacao_e_achados.md)). Execuções anteriores às correções não entram como resultado; só entram aqui as da campanha corrigida, com pré-registro próprio.

## 7. Achados sobre a RDL-N1

1. **Veto por associação (corrigido).** No S7, uma proposta insegura fazia a validação rejeitar também a ação legítima do mesmo conflito. Correção: Safety Guard por proposta, antes da arbitragem.
2. **Conflitos entre células não eram detectados (corrigido em 2026-11-10, achado 52).** As regras de `src/core/inter_cell.py` foram avaliadas no pré-registro 08 (§4.4). Os números da campanha de 2026-11-08 são anteriores à correção.
3. **Efeitos de rede que não vêm da arbitragem.** No S7, a melhora de atraso após uma restrição de PRB vem da redução de interferência. Antes de atribuir um efeito à decisão, compare com um controle.

## 8. Ameaças à validade

- Malha aberta: a decisão não reage ao estado da RAN durante o experimento.
- As propostas do catálogo são estilizadas (valores e períodos fixos), não produzidas por xApps reais reagindo à rede.
- Cinco sementes por célula do desenho; para o gate G5 a política exige 30 sementes e E2 real.
- **Pseudorreplicação (achado 70 de `docs/07`).** Em vários cenários a semente não muda topologia nem tráfego: S4 (achado 54), S12 (o mesmo resultado nas cinco sementes da campanha 10), S8 na bancada (desvio-padrão entre sementes abaixo de 0,01 Mb/s no G5) e as contagens de S11 e S15. Nesses casos, "5/5" e "30 pares" contam repetições idênticas de um mesmo caso, não réplicas independentes. O critério "≥ 4 de 5" é heurístico: num teste de sinais com p = 0,5, 4 ou 5 acertos em 5 ocorrem ao acaso com probabilidade 6/32. Os próximos pré-registros devem definir a unidade de replicação e usar posições e tráfego dependentes da semente.
- **Hipóteses verdadeiras por construção.** Em malha aberta, uma hipótese sobre contagem de ações aplicadas (por exemplo, H11.3 e H11.4) decorre do cronograma fixo e das regras da RDL-N1: é verificação funcional, não medida de efeito na RAN.
- **Baselines pouco discriminativos.** B1 e B2 deram resultados idênticos em todos os cenários da campanha 10, e no S12 e no G1 B1 = B2 = B3 nas métricas de rádio. Um ganho "sobre a RDL-N1" nesses cenários também é ganho sobre FIFO e prioridade estática.
- **Viés de desenho.** O mesmo autor escreve o catálogo de cenários, as hipóteses, os baselines e a xApp; a reprodução independente (G6) não foi feita.
- Os pesos de TVS/EEVS são fixos e não foram calibrados por experimento.
- `SCHEDULER_WEIGHT` não tem atuação na RAN simulada.
- SRS desativado nos cenários com handover altera a estimação de canal de uplink (o tráfego avaliado é downlink).

---

## Parte A — Demonstração: S8 com a RDL no SDL real

Execução de 2026-12-02 do S8 pelo Near-RT RIC real, com o gNB do NORI, as xApps proponentes em pods e a RDL na `kpm-probe` gravando no DBaaS do RIC. Validou o SDL obrigatório (PR #8).

**Resultado:** cadeia E2 completa, decisão da RDL-N1 num conflito direto, RIC Control com ACK correlacionado em 3,1 ms, 25 chaves novas da RDL no DBaaS e G0, G1 e G3 certificados. **G4 não foi certificado** em nenhuma das duas execuções (§A.4).

### A.1 O que a demonstração prova

| Afirmação | Evidência (`nori_S8_B3_seed9402`) |
| :-- | :-- |
| O gNB simulado faz E2 Setup e Subscription com o RIC real | PCAP: `e2_setup=#002`, `subscription=#013` |
| A RDL decide a partir do KPM real e o Control sai por E2SM-RC | `kpm_t0=#082` → `control_request=#095`, `decision_source=H_RDL` |
| A confirmação do NORI chega correlacionada à xApp | `control_ack=#096`, mesmo RICrequestID e RANfunctionID |
| A RDL usa o SDL do RIC, sem reserva local | chaves `{iqos-xapp-rdl},*` no `statefulset-ricplt-dbaas-server-0`: 1 → 26 |
| A execução tem proveniência verificável | manifesto, hashes, patches do lock, tshark de acordo em 1028 mensagens |

### A.2 Bancada

| Item | Versão nesta execução |
| :-- | :-- |
| Repositório | `35d3cd1` no branch [`bancada/sdl`](https://github.com/georgebarbosa3090/XApp-RDL-F1/tree/bancada/sdl): `feat/k8s-kubeadm` (`fda19c38`) + SDL obrigatório (PR #8) + detecção cumulativa dos patches do NORI (PR #10) |
| `src/` da xApp | `0452738` (`xapp_src_commit` do manifesto) |
| Cluster | Kubernetes v1.36.7 via kubeadm no WSL2 (Ubuntu 24.04), nó único 10.250.0.10 ([04, Parte C](04_instalacao_e_operacao.md#parte-c--bancada-em-k3s-ou-em-kubernetes-kubeadm-duas-modalidades-de-cluster)) |
| Near-RT RIC | O-RAN SC Release J; DBaaS 0.6.4; RtMgr 0.9.6 com o patch de rotas de ACK ([01 §B.6](01_componentes_e_fluxos.md)) |
| RAN | NORI `8a30867` + patches 0001–0004 do lock, ns-3 3.42 (`ab4cce0`), 5G-LENA `78b7179`, E2AP v03.01, E2SM-KPM v03.00, E2SM-RC v03.01; imagem `ubuntu:22.04`, g++ 11.4 |
| xApps registradas no AppMgr | 13: `kpm-probe` (RDL-N1+N2) e 12 proponentes ou de apoio (`xapp-beamformer`, `-cco`, `-embb-throughput`, `-energysaver`, `-isac-radar`, `-load-balancer`, `-mro`, `-qslice`, `-ranslicer`, `-ts-adqp`, `-ts-original`, `-ue-scheduler`) |
| SDL | `ricsdl` 3.1.3 na `kpm-probe`, `DBAAS_SERVICE_HOST=service-ricplt-dbaas-tcp.ricplt`, namespace `iqos-xapp-rdl` |

### A.3 Como reproduzir

Na raiz do repositório, com a bancada implantada ([04 §C.4](04_instalacao_e_operacao.md)):

```bash
bash scripts/demo_s8_validacao_sdl.sh 9402 2>&1 | tee /tmp/s8_validacao.log
```

O script ([`demo_s8_validacao_sdl.sh`](../scripts/demo_s8_validacao_sdl.sh)) repara a ordem da bancada, roda o S8, dissecta o PCAP e certifica. Não reinstala charts. Com a bancada em ordem, leva cerca de 5 min.

### A.4 As duas execuções

| | 9402 | 9403 |
| :-- | :-- | :-- |
| `rc.afterIndications` | 4 | 12 |
| Control aplicado em | 2,28 s | 6,21 s |
| Cotas do 1.º Control | 90/10 | 55/45 |
| Vencedora | `ranslicer_greenran` (90) | `ranslicer_greenran` (55) |
| ACK | 3,1 ms | 1,2 ms |
| Série cobre as janelas | não | sim |
| v5 / v6 | `NOT_TESTABLE` / `NOT_TESTABLE` | `INCONSISTENT` / `NOT_TESTABLE` |
| G0, G1, G3 | certificados | certificados |
| G4 | não certificado | não certificado |
- **9402:** o Control saiu cedo demais, e a janela "antes" não tinha série para comparar.
- **9403:** com a decisão na 12.ª Indication (`rc.afterIndications=12`), a série cobriu as janelas, mas 55/45 e depois 40/60 não alteraram a vazão (151,49 Mb/s antes e depois nas duas fatias).

Para o G4, o primeiro Control precisa ter série antes dele e um teto dentro dos níveis calibrados da v6 (10–30 %).

### A.5 Limites

- Duas execuções, um baseline (B3): demonstra a cadeia e o SDL; não é resultado estatístico.
- No modo `xapps` há um Control por par de Indications (até 20 por execução), e a janela "depois" pode incluir os seguintes.
- A simulação atrasou 111,6 s (9402) e 137,9 s (9403) em 40 s simulados. Com o patch 0004, isso não desloca a aplicação do Control.
- Imagem `ubuntu:22.04` em vez da 20.04 do lock (R7 `WARN`, achado 80): não comparar com as execuções certificadas sem nova calibração.
- Antes da 9402, o NORI ficou em reinício contínuo por um defeito na detecção de patches já aplicados, corrigido no PR #10 (achado 86).

### A.6 Evidência versionada

`experiments/{runs,e2_dissection,xapp_logs}/nori_S8_B3_seed940{2,3}/`; certificados [`20261202T152539Z`](../reports/certification/certificate_20261202T152539Z.md) e [`20261202T154821Z`](../reports/certification/certificate_20261202T154821Z.md); saídas completas em [`s8_validacao_20261202.log`](assets/demo_s8_validacao_sdl/s8_validacao_20261202.log) e [`s8_validacao_9403_20261202.log`](assets/demo_s8_validacao_sdl/s8_validacao_9403_20261202.log).
