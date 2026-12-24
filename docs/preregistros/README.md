# Pré-registros

Cada pré-registro foi escrito e commitado **antes** das execuções que avalia. Ele fixa:

- as hipóteses;
- a calibração;
- os critérios de aceite;
- as regras de relato.

O resultado é anexado depois, sem alterar o que foi fixado. A ordem é cronológica. Os resultados resumidos estão em [06 §5](../06_metodologia_e_resultados.md#5-resultados-com-e2-real-bancada-nori).

| # | Pré-registro | O que testa | Resultado |
| :-: | :-- | :-- | :-- |
| 01 | [Fase 4, desenho v2](01_fase4_v2.md) | efeito causal da decisão H-RDL na RAN, com calibração de teto de 30 % | calibração inválida; avaliações não rodadas |
| 02 | [Fase 4, desenho v3](02_fase4_v3.md) | calibração por cotas complementares (soma 100 %), H4.0–H4.3 | H4.0 refutada; calibração inválida |
| 03 | [Fase 4, desenho v4](03_fase4_v4.md) | curva teto → vazão (10–30 %) e previsão deixa-um-fora | curva inválida pela janela; achado do atraso de aplicação do Control |
| 04 | [Fase 4, desenho v5](04_fase4_v5.md) | janela ancorada no instante de aplicação do Control, três avaliações | três `CONSISTENT`; G4 certificado, com ressalvas |
| 05 | [Fase 4, desenho v6](05_fase4_v6.md) | efeito relativo à vazão sem restrição (achados 41 e 42), H6.1–H6.4, sementes 2001–2005 | 30/30 `CONSISTENT`; regra adotada no G4 |
| 06 | [Fase 4, desenho v7](06_fase4_v7.md) | teste da H6.4: outra vazão de base (50 MHz), sementes 4001–4005 | 30/30 `INCONSISTENT`; H6.4 refutada para mudança de banda (teto em PRBs absolutos) |
| 07 | [Campanha do G5](07_campanha_g5_s8.md) | S8 × B0–B3 × sementes 5001–5030 com E2 real, H8.1–H8.3 | G5 certificado (30 pares); desvios e reposições declarados |
| 08 | [Conflitos entre células: S4 e S5](08_conflitos_entre_celulas_s4_s5.md) | decisão `INTER_CELL` do B3 na RAN simulada, S4/S5 × B0–B3 × sementes 1006–1010, H9.1–H9.3 | H9.1 confirmada (10/10); H9.2 refutada no S5/B3 (handovers sem UEs); H9.3 refutada (vazão do S4 menor no B3); S5: ping-pong suprimido melhorou vazão e atraso |
| 09 | [EEVS aditivo](09_eevs_aditivo.md) | B3A × B3 em S2, S13 e S15, sementes 12001–12005, H10.1–H10.3 | H10.1 confirmada (30/30); H10.2 confirmada (S13: 5/5, vazão +8 a +10 %); H10.3 confirmada (S2 e S15: vazão +6 %, atraso −63 %); troca do padrão proposta; aplicada depois da campanha 10 (achado 66 de `docs/07`) |
| 10 | [Campanha S9–S15, G1 e G2](10_campanha_s9_s15_g1_g2.md) | 9 cenários × B0–B3 × sementes 11001–11005 (180 execuções), H11.1–H11.5 | S14 excluído antes da campanha (desvio registrado); 160 execuções; H11.1–H11.5 confirmadas (5/5 sementes); H11.3 e H11.4 são verificações funcionais do cronograma em malha aberta, e no S12 as sementes não variam o resultado (achado 70 de `docs/07`) |
| 11 | [Malha fechada S0–S15, G1 e G2](11_campanha_malha_fechada_s0_s15.md) | 17 cenários nativos × B0/B3/N12/N12G × sementes 17001–17005 (340) e S8 no NORI × B0/B3/N12 (15), H12.1–H12.6: segurança, efeito na RAN, RDL-N2 em operação, ablação do grafo, trava no tempo da RAN | registrado em 2026-12-14; interrompida em 2026-12-15 (achados 87 e 88), hipóteses não avaliadas |
| 12 | reservado | campanha de energia ([10 §A.11](../10_testbed_greenran_energia_fatiamento.md)) | não registrado |
| 13 | [Ablação do conhecimento da RDL-N1](13_ablacao_conhecimento_rdl_n1.md) | B3 × B3C (sem regras entre células), sementes 18001–18005: 70 execuções em malha aberta e 40 em malha fechada, H14.1–H14.4 | registrado em 2026-12-15; emenda 1 (2026-12-18): parte A roda sem esperar outra campanha, parte B espera a malha fechada corrigida; emenda 2 (2026-12-23): parte B no RIC real, em G2, S13 e S11 (30 execuções), sem o S15; parte A concluída (2026-12-23), 70 de 70 válidas: H14.1 confirmada; H14.2 em 3 de 4 cenários (não no S11); H14.3 confirmada (atraso cerca de 3 vezes maior em S9 e S10); parte B concluída (2026-12-23), 30 de 30 válidas: H14.4 refutada pelo atraso no S11 (+10,7 %, limite de 10 %), onde nenhuma regra agiu e a simulação não se repete com a mesma semente (§10) |
| 14 | [S8 e o modelo retreinado da família A](14_s8_mappo_familia_a.md) | B3 × N12 com o modelo retreinado da RDL-N2, S8 no NORI v3.00, sementes 17801–17805 (10 execuções) | empate: o modelo novo decidiu 35 disputas no RIC real com as mesmas escolhas da RDL-N1; os dois mantiveram um teto pior para a rede |
| 15 | [S8 com três braços](15_s8_tres_bracos.md) | B3 × N12R (regra fixa) × N12 (modelo com KPM por fatia), três cargas do S8 no NORI v3.00, sementes 17901–17905 (45 execuções), mais 15 da S8D (emenda 1) | critério: propor a regra fixa no lugar do modelo; a regra superou a RDL-N1 em três cargas e o modelo em duas; na S8D o modelo teve a melhor média, sem o mesmo sinal nas cinco sementes; regra adotada pelo autor em 2026-12-17 |
| 16 | [S8 e a regra com medidas](16_s8_regra_com_medidas.md) | N12R (regra em uso) × N12RM (a mesma, com as vazões já medidas em outros tetos), cinco cargas do S8 no NORI v3.00, sementes 18101–18105 (50 execuções) | critério: propor a regra com medidas, melhor na S8D e na S8E e sem carga pior; uma execução repetida por desvio; adotada pelo autor em 2026-12-17 |
| 17 | [RDL-N1 no RIC real, B0 a B3](17_rdl_n1_b0_b3_ric_real.md) | B0 × B1 × B2 × B3 em S0 a S3 e S5 a S8, no NORI v3.00, sementes 18301–18305 (160 execuções), H17.1–H17.3; para o artigo da RDL-N1 | concluído (2026-12-20), 160 de 160 válidas: H17.1 confirmada (segurança no S7), H17.2 confirmada (a RDL-N1 atende pior no S8), H17.3 refutada (S6); satisfação pior também no S6 e no S1 ([relatório](../../reports/avaliacao/relatorio_tecnico_rdl_n1_pr17_20261223.md)) |
| 18 | [Duas correções da RDL-N1](18_correcoes_rdl_n1.md) | B2 × B3 × B3TR (vazão medida por fatia e retorno antes de 1 s) em S8, S1, S7, S6, S3, S8C, S8D e S8B, no NORI v3.00, sementes 18401–18410 (135 execuções), H18.1–H18.3 | concluído (2026-12-24), 135 de 135 válidas: H18.1 refutada (o S8 não mudou), H18.2 confirmada (o S1 melhora nas 3 sementes em que a trava agiu), H18.3 refutada (mais reversões no S6 e no S8B); as duas correções ficam desligadas e o `B3` continua em uso |
| 20 | [Repetição do S11 no RIC real](20_repeticao_s11_ric_real.md) | o `B3` contra ele mesmo no S11, duas vezes por semente (18001–18005), no NORI v3.00 (10 execuções), H20.1–H20.3: quanto o cenário varia sem mudar nada, e se a mudança vem da ordem de chegada | registrado em 2026-12-24; não rodado; começa depois do 18 |
