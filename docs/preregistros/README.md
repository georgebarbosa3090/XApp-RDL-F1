# Pré-registros

Cada pré-registro foi escrito e commitado **antes** das execuções que avalia. Ele fixa:

- as hipóteses;
- a calibração;
- os critérios de aceite;
- as regras de relato.

O resultado é anexado depois, sem alterar o que foi fixado. A ordem é cronológica. Os resultados resumidos estão em [06 §5](../06_metodologia_e_resultados.md#5-resultados-com-e2-real-bancada-nori).

| # | Pré-registro | O que testa | Resultado |
| :-: | :-- | :-- | :-- |
| 01 a 11 | fora do repositório | fase 4 do E2, campanha do G5, malha aberta e malha nativa | propostas do catálogo ou sem o RIC real; retirados em 2026-12-23 ([06](../06_metodologia_e_resultados.md#dados-fora-do-repositório)) |
| 12 | reservado | campanha de energia ([10 §A.11](../10_testbed_greenran_energia_fatiamento.md)) | não registrado |
| 13 | [Ablação do conhecimento da RDL-N1](13_ablacao_conhecimento_rdl_n1.md) | B3 × B3C (sem regras entre células), sementes 18001–18005: 70 execuções em malha aberta e 40 em malha fechada, H14.1–H14.4 | registrado em 2026-12-15; emenda 1 (2026-12-18): parte A roda sem esperar outra campanha, parte B espera a malha fechada corrigida; emenda 2 (2026-12-23): parte B no RIC real, em G2, S13 e S11 (30 execuções), sem o S15; parte A concluída (2026-12-23), em malha aberta: resultado fora do repositório |
| 14 | [S8 e o modelo retreinado da família A](14_s8_mappo_familia_a.md) | B3 × N12 com o modelo retreinado da RDL-N2, S8 no NORI v3.00, sementes 17801–17805 (10 execuções) | empate: o modelo novo decidiu 35 disputas no RIC real com as mesmas escolhas da RDL-N1; os dois mantiveram um teto pior para a rede |
| 15 | [S8 com três braços](15_s8_tres_bracos.md) | B3 × N12R (regra fixa) × N12 (modelo com KPM por fatia), três cargas do S8 no NORI v3.00, sementes 17901–17905 (45 execuções), mais 15 da S8D (emenda 1) | critério: propor a regra fixa no lugar do modelo; a regra superou a RDL-N1 em três cargas e o modelo em duas; na S8D o modelo teve a melhor média, sem o mesmo sinal nas cinco sementes; regra adotada pelo autor em 2026-12-17 |
| 16 | [S8 e a regra com medidas](16_s8_regra_com_medidas.md) | N12R (regra em uso) × N12RM (a mesma, com as vazões já medidas em outros tetos), cinco cargas do S8 no NORI v3.00, sementes 18101–18105 (50 execuções) | critério: propor a regra com medidas, melhor na S8D e na S8E e sem carga pior; uma execução repetida por desvio; adotada pelo autor em 2026-12-17 |
| 17 | [RDL-N1 no RIC real, B0 a B3](17_rdl_n1_b0_b3_ric_real.md) | B0 × B1 × B2 × B3 em S0 a S3 e S5 a S8, no NORI v3.00, sementes 18301–18305 (160 execuções), H17.1–H17.3; para o artigo da RDL-N1 | concluído (2026-12-20), 160 de 160 válidas: H17.1 confirmada (segurança no S7), H17.2 confirmada (a RDL-N1 atende pior no S8), H17.3 refutada (S6); satisfação pior também no S6 e no S1 ([relatório](../../reports/avaliacao/relatorio_tecnico_rdl_n1_pr17_20261223.md)) |
| 18 | [Duas correções da RDL-N1](18_correcoes_rdl_n1.md) | B2 × B3 × B3TR (vazão medida por fatia e retorno antes de 1 s) em S8, S1, S7, S6, S3, S8C, S8D e S8B, no NORI v3.00, sementes 18401–18410 (135 execuções), H18.1–H18.3 | registrado em 2026-12-23; não rodado |
| 19 | [S6E com 6 a 12 xApps](19_s6e_escala_b2_b3.md) | B2 × B3 em S6Ex06, S6Ex08, S6Ex10 e S6Ex12, no NORI v3.00, em malha fechada, sementes 19101–19105 (40 execuções, metade no notebook e metade no servidor remoto), H19.1–H19.3 | 8 e 10 xApps concluídos em 2026-12-24 (H19.1 refutada nos dois); 6 e 12 a rodar no servidor remoto |
| 20 | [Dependências aprendidas (B3L)](20_dependencias_aprendidas_b3l.md) | análise de 180 execuções dos pré-registros 17 e 19, sem simulação nova: efeito de potência e cota de PRB por célula, fatia e usuário, H20.1 e H20.2 | analisado em 2026-12-25: o controle do método falhou; H20.1 e H20.2 sem resposta, sem campanha do B3L |
| 21 | [Margem do A3](21_margem_a3.md) | S5 e S6E no RIC real só com a xApp de teste `A3Probe`, sementes 21101 a 21105 e, se faltar, 21106 a 21110; H21.1 e H21.2 | bloco 1 concluído em 2026-12-25 (10 de 10 válidas); faltam descidas na borda, e o bloco 2 é necessário antes da análise |
