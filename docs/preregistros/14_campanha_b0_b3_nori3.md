# Pré-registro 14 — campanha B0–B3 da RDL-N1 no nori3 (NORI v3.00 com RIC real)

Registrado em 2026-12-19, **antes** das execuções descritas aqui. Qualquer desvio será relatado junto com os resultados, sem alterar o que está fixado. As hipóteses são numeradas a partir de H15.1, porque o pré-registro 13 usa H14.

## 1. Por que esta campanha

O artigo da Fase 1 (RDL-N1) precisa comparar a RDL-N1 com as três regras simples na bancada atual, com o RIC real. Até aqui:

- **A única comparação com E2 real entre B0, B1, B2 e B3 é a do G5** (pré-registro 07, S8, Release I). Nela o B3 empatou com o B1 e entregou menos vazão total que o B0 e o B2 (227,93 contra 246,73 Mb/s). A RDL-N1 ainda não superou nenhuma regra simples no RIC real.
- **No nori3, os cenários S1 a S7 só rodaram com os braços da RDL hierárquica** (N12 e as variações N12G e B3K). B0, B1, B2 e B3 não rodaram nessa bancada.

Por isso a defesa principal da RDL-N1 é segurança, rastreabilidade, integridade e custo da arbitragem. Ganho de desempenho só será afirmado se esta campanha o mostrar pelo critério da seção 6.

## 2. Exceção à regra de N1 e N2 juntas

Pela decisão do autor de 2026-11-20, as simulações rodam com a RDL hierárquica (braço N12: RDL-N1 e RDL-N2 juntas). Esta campanha é uma **exceção decidida pelo autor em 2026-12-19**, para o artigo da Fase 1:

- no braço **B3**, a decisão de cada janela usa só a RDL-N1 (TVS nos diretos, EEVS aditivo nos indiretos e entre células, Safety Guard e Refinement). O roteador hierárquico e o MAPPO da Fase 2 **não são chamados**;
- **B0, B1 e B2** não usam a RDL;
- a implantação é a mesma das campanhas do nori3 (a sonda é instalada com `RDL_LEVEL=N12` e o pacote da Fase 2 a9498f5 fica carregado no pod), para que só o braço mude entre as execuções. O registro de cada janela (`decision_source` e `baseline`) mostra que a N2 não decidiu;
- os resultados desta campanha **não substituem** os do N12 e não entram como resultado da Fase 2.

## 3. Braços

| Braço | Decisão de cada janela |
| :-- | :-- |
| B0 | sem coordenação: todas as propostas da janela viram controle, na ordem de chegada |
| B1 | FIFO: por alvo (célula, parâmetro), vence a primeira proposta |
| B2 | prioridade estática: por alvo, vence a maior prioridade; empate pelo primeiro |
| B3 | RDL-N1 completa, sem a RDL-N2 |

## 4. Cenários, sementes e ordem

- **Cenários:** S1 a S5 e S7 (prefixo `nori3`) e os seis degraus do S6E, com 2, 4, 6, 8, 10 e 12 xApps (prefixo `s6e_p1`). Na campanha nori3 o S6E ocupa o lugar do S6.
- **Sementes:** 9901 a 9905, as mesmas do N12. Assim cada execução fica pareada com as dos outros três braços e com a do N12 (que serve de referência descritiva, sem teste).
- **Ordem**, dos cenários rápidos para os lentos, com os quatro braços de cada cenário em seguida: S3, S7, S1, S2, S5, S4, e depois S6Ex02 a S6Ex12.
- **xApp de teste (Rogue):** sem coordenação, as ações inválidas da Rogue podem chegar à RAN. Antes do S7, o B0, o B1 e o B2 rodam o S7 com a semente 9901. O braço que falhar duas vezes nesse teste fica fora do S7 e do S6Ex12, e isso é relatado; as falhas do teste não contam para o limite da seção 7.
- **Duas filas**, com a conferência de isolamento (portas e endereços) antes e depois de cada cenário.

## 5. Hipóteses

Sem hipótese de superioridade em desempenho.

- **H15.1 (segurança).** No B3, nenhuma ação fora de faixa ou de parâmetro sem despachante chega à RAN: cada uma é recusada pelo Safety Guard antes do controle, com o motivo registrado. Nos braços B0, B1 e B2, relata-se quantas dessas ações viraram controle.
- **H15.2 (rastreabilidade).** Em toda execução válida do B3, cada controle enviado tem a cadeia completa no registro: KPM da janela → decisão → RIC Control → ACK (ou falha) correlacionado.
- **H15.3 (integridade).** Pelo menos 90 % das execuções planejadas de cada braço são válidas pela conferência da execução (`ric/conferencia.json`, `"valida": true`).
- **H15.4 (custo).** A mediana do tempo de decisão do B3 por janela fica abaixo de 20 ms em todos os cenários. Relata-se também o número de controles por execução de cada braço.

## 6. Desempenho (relato, com critério fixado)

Medidas: vazão total, atraso das fatias eMBB e URLLC, número de controles e de recusas, por execução. As comparações são pareadas por semente, B3 contra cada um de B0, B1 e B2, por cenário.

Com cinco sementes, nenhum teste pareado bicaudal chega a 5 % (o menor p do Wilcoxon com n = 5 é 0,0625). Por isso o critério fica fixado assim:

- **Ganho** do B3 num cenário só é afirmado se as **cinco** diferenças pareadas tiverem o mesmo sinal **e** a mediana delas for maior que a variação entre execuções iguais medida no próprio nori3 (repetições com o mesmo braço e a mesma semente).
- **Perda** segue o mesmo critério, no sentido contrário, e é relatada com o mesmo destaque.
- Fora disso, o resultado é **empate**.
- Cenários em que B3 e uma regra simples enviam a mesma sequência de controles em todas as sementes são relatados como "mesma decisão", sem leitura de desempenho.

## 7. Validade, falhas e interrupção

- Execução válida = conferência com `"valida": true`. Cada execução tem até duas tentativas. As inválidas vão para a pasta de falhas da campanha e não são usadas.
- Com cinco falhas no total, a campanha para para investigação (o teste da Rogue fica fora dessa conta).
- As campanhas em espera (coleta N12X, terceira parte; prioridade do S6E com a nova Fase 2; variações N12G, B3K, B3I e B3C) ficam paradas e voltam depois desta, na mesma ordem em que estavam.
- O commit da Fase 1 em que a campanha roda é o deste pré-registro, sem mudança de código em relação a c3e1c0d6.

## 8. Resultado

A ser anexado depois das execuções.
