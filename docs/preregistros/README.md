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
| 11 | [Malha fechada S0–S15, G1 e G2](11_campanha_malha_fechada_s0_s15.md) | 17 cenários nativos × B0/B3/N12/N12G × sementes 17001–17005 (340) e S8 no NORI × B0/B3/N12 (15), H12.1–H12.6: segurança, efeito na RAN, RDL-N2 em operação, ablação do grafo, trava no tempo da RAN | registrado em 2026-12-14; em execução |
| 12 | reservado | campanha de energia ([10 §A.11](../10_testbed_greenran_energia_fatiamento.md)) | não registrado |
| 13 | [Ablação do conhecimento da RDL-N1](13_ablacao_conhecimento_rdl_n1.md) | B3 × B3C (sem regras entre células), sementes 18001–18005: 70 execuções em malha aberta e 40 em malha fechada, H14.1–H14.4 | registrado em 2026-12-15; roda depois da campanha 11 |
| 14 | [Campanha B0–B3 da RDL-N1 no nori3](14_campanha_b0_b3_nori3.md) | S1–S5, S7 e S6E (2 a 12 xApps) × B0/B1/B2/B3 × sementes 9901–9905 com o RIC real, H15.1–H15.4: segurança, rastreabilidade, integridade e custo; desempenho com critério fixado; exceção à regra N1+N2 no B3 | registrado em 2026-12-19; roda antes das campanhas em espera |
| 14a | [Adendo ao 14: bancada antiga × nova](14a_adendo_bancada_antiga_nova.md) | cobertura das duas bancadas NORI e concordância da cota de PRB escolhida pelo B3 em S1–S5 e S7 (sementes 9501–9505 × 9901–9905); descritivo, sem comparação de desempenho | registrado em 2026-12-19, antes da campanha 14 |
