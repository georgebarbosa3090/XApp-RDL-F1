# Testes curtos do pré-registro 34

Repetições sem o RIC, de poucos segundos, citadas no [pré-registro 34](../../../docs/preregistros/34_s6_simulador_corrigido.md). Feitas em 2026-12-31 com o simulador original.

| Pasta | Execução de origem | O que mudou | Resultado |
| :-- | :-- | :-- | :-- |
| `s6_4s/{1,2,3,fixo}` | `pr27_S6_B3F_seed27008`, até 4,2 s | nada; em `fixo`, endereços de memória fixos (`setarch -R`) | as quatro iguais, byte a byte |
| `s2_memoria/{base1,base2}` | `pr26_S2_B2_seed26009`, até 1,2 s | nada | iguais |
| `s2_memoria/perturba` | a mesma | memória preenchida (`MALLOC_PERTURB_=165`) | igual às duas |
| `s2_memoria/endereco` | a mesma | memória alocada em outro lugar (`MALLOC_MMAP_THRESHOLD_=512`) | igual às duas |
| `s2_com_medidas` | a mesma, até 2,7 s | consultas de medida do E2 a cada 0,2 s (`--medidas=0.2`) | igual à execução ao vivo |

Descrição: a comparação é feita em `rdl_kpi_por_ue.csv`.
