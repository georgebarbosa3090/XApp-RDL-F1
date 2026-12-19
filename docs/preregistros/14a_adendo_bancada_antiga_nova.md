# Pré-registro 14a — adendo ao 14: bancada antiga × bancada nova

Registrado em 2026-12-19, **antes** da primeira execução da campanha do pré-registro 14, sem alterar o que ele fixa. Acrescenta duas análises descritivas, que usam execuções já existentes e as da campanha 14. Nenhuma simulação nova é feita para elas.

## 1. As duas bancadas

| | Bancada antiga | Bancada nova (nori3) |
| :-- | :-- | :-- |
| Simulador | ns-3.42, 5G-LENA v3.3 | ns-3.48, 5G-LENA do NORI v3.00 (versões no manifesto de cada execução) |
| Nó E2 | NORI anterior, com o patch do ACK (`0001-rc-control-ack.patch`) | NORI v3.00 |
| Cenário de RAN | o mesmo para S0–S8: um gNB, duas fatias (`nori-rc-slicing-flowmon.cc`); o nome do cenário só muda as propostas do catálogo | um cenário de RAN por S, com várias células |
| Parâmetros atuáveis | só `PRB_QUOTA` | `PRB_QUOTA`, `TX_POWER`, `SCHEDULER_WEIGHT`, `HANDOVER`, `A3_OFFSET` e `CELL_STATE` |
| Propostas | fixas, do catálogo | das xApps, que leem o KPM a cada janela |
| Non-RT RIC | não há | rApps RO e GO com políticas A1 |
| RIC | Release I (G5) e Release J (campanha de 02/12, com o SDL) | RIC real da campanha nori3, duas filas isoladas |
| Braços | S8: B0–B3; S0–S7: só B3 | B0–B3 no pré-registro 14 |

As diferenças são simultâneas. Por isso **nenhuma diferença de vazão ou de atraso entre as bancadas será atribuída a uma causa**, e os números absolutos não são postos lado a lado como comparação.

## 2. Análise A — cobertura

Uma tabela, como a da seção 1, preenchida a partir dos manifestos das execuções usadas no artigo, diz o que cada bancada cobre. Ela responde às limitações declaradas da bancada antiga (um gNB, duas fatias, um parâmetro atuável, patch do ACK).

## 3. Análise B — o B3 escolhe a mesma cota de PRB?

- **Execuções da bancada antiga:** B3 em S1–S5 e S7, sementes 9501–9505 (campanha da Release J, 02/12). As levas 1001–1005 e 2001–2005 (novembro, Release I) ficam de fora, para usar uma leva só, a mais recente. O S6 da bancada antiga não tem par: no nori3 ele foi substituído pelo S6E.
- **Execuções da bancada nova:** B3 do pré-registro 14 nos mesmos cenários, sementes 9901–9905.
- **Unidade:** conflito de `PRB_QUOTA` entre as mesmas xApps que disputam a cota no catálogo da bancada antiga.
- **Classificação por cenário:**
  - *concorda:* na maioria desses conflitos da bancada nova, vence a mesma xApp que vence na bancada antiga;
  - *diverge:* vence outra xApp na maioria; o relato diz o que a bancada nova tinha de diferente na janela (políticas A1 em vigor, propostas de outras xApps, estado do KPM);
  - *sem sobreposição:* a bancada nova não teve conflito de `PRB_QUOTA` entre essas xApps.
- **Relato:** contagens por cenário, sem teste estatístico. É uma análise de reprodutibilidade da decisão, não de desempenho.

## 4. Validade das execuções antigas

Os defeitos corrigidos em 2026-12-15 (mistura de mensagens entre as duas filas na mesma porta e a regra de SLA do rApp RO) só existem com duas filas e com as rApps. Antes de usar uma execução antiga, confere-se no manifesto e no registro que ela rodou numa fila só e sem rApps. A que não passar nessa conferência fica de fora, e isso é relatado.

## 5. Resultado

A ser anexado depois da campanha 14.
