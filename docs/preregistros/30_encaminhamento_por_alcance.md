# 30. Levar ao MAPPO os conflitos de grande alcance muda o atendimento?

Registrado em 2026-12-27, antes de qualquer execução do N12A no RIC real.

**Por que esta campanha.** A RDL hierárquica (N12) entrega ao MAPPO os conflitos complexos ou repetidos. Ela não olha quantos usuários e células o conflito atinge. O N12A acrescenta esse critério.

**Origem.** O braço e os limiares foram escritos em 2026-12-17 e nunca rodaram. O autor pediu a campanha em 2026-12-27.

## O critério

| Item | Valor |
| :-- | :-- |
| Vai à RDL-N2 | o que o N12 já leva, e o conflito que atinge 2 ou mais células ou 25% ou mais dos UEs |
| Nunca faz | tirar um conflito da RDL-N2 |
| De onde vem o alcance | do KPM da janela: quem cada célula atende e que vizinhas cada UE recebe a até 6 dB (`src/core/network_state.py`) |

O alcance segue o parâmetro pedido. Potência e estado de célula atingem também os UEs das vizinhas que recebem a célula; cota de PRB atinge só os UEs dela; handover atinge o UE, a origem e o destino.

## O que já se sabia antes de registrar

**Quase todo conflito já vai à RDL-N2.** Na campanha do pré-registro 23 foram 3.282 de 3.335. O N12A só pode agir nos 53 restantes.

**Recontagem.** `scripts/closed_loop/refazer_n12a.py` refez as 20 execuções de referência daquela campanha com o N12 e com o N12A, sem simular (`reports/avaliacao/recontagem_n12a_pr23ref_20261227.json`):

| xApps | Execuções que contam | Com outra decisão | Janelas com proposta | Janelas que mudam |
| --: | --: | --: | --: | --: |
| 6 | 5 | 0 | 421 | 0 |
| 8 | 5 | 1 | 394 | 1 |
| 10 | 4 | 4 | 323 | 4 |
| 12 | 5 | 3 | 574 | 3 |

Descrição: uma execução com 10 xApps não repetiu o registro e não conta. Só decisões foram comparadas; nenhuma satisfação foi calculada.

- **Muda sempre a primeira janela, em 0,2 s, e nenhuma outra.** São disputas de cota de PRB: ainda não há histórico no grafo, e o N12 as deixa na RDL-N1. Dali em diante elas já são repetidas, e o N12 também as leva à RDL-N2.
- **A expectativa é não ver diferença.** Uma cota escolhida na primeira janela pode ser trocada logo depois. A recontagem é exata só até a primeira diferença, e só a malha fechada diz se ela se propaga.

## Desenho

| Item | Valor |
| :-- | :-- |
| Caminho | NORI v3.00 pela imagem pronta, com Near-RT RIC, xApps e rApps reais; executor `scripts/run_nori3.sh`, em duas filas |
| Braços | `N12` e `N12A`, no mesmo commit |
| Cenários | `S6Ex08`, `S6Ex10` e `S6Ex12`; com 6 xApps nada muda, e isso já é a resposta ali |
| Sementes | 30001 a 30005, nunca usadas; 30000 só na validação |
| Execuções | 30, mais 2 de validação |
| Políticas | as da campanha do pré-registro 23 (ramo `campanha/pr23-treinada` da Fase 2), com a família A decidida pelo modelo |
| Ordem | os dois braços de uma semente na mesma fila; o N12 primeiro na fila 1, e o N12A primeiro na fila 2 |

## Hipóteses e critério

As medidas e os vereditos são os do [pré-registro 19](19_s6e_escala_b2_b3.md): satisfação, com margem de 0,02, e reversões, com margem de 1. A diferença é N12A menos N12, por semente.

| | Hipótese | Confirmada se |
| :-: | :-- | :-- |
| H30.1 | o alcance não muda o atendimento, uma resposta por degrau | veredito "igual" na satisfação |
| H30.2 | nenhum comando inseguro chega à RAN | zero na captura E2, nos dois braços |

Se a H30.1 for confirmada nos três degraus, o N12A não é adotado: ele custaria mais código sem ganho medido. Se for refutada, o relato diz para que lado e em que degrau.

## Limites conhecidos antes de rodar

- **Os limiares não se ajustam pelo resultado.** Foram fixados em 2026-12-17.
- **O teste diz pouco sobre o critério em si.** No S6E os conflitos se repetem tanto que o alcance quase nunca decide. Um cenário com conflitos raros e largos seria outro teste.
- **Poucas sementes.** Cinco bastam para os vereditos por margem, e não para um teste estatístico.

## Regras de execução

1. Validação primeiro, com a semente 30000 nas duas filas; ela não entra na comparação.
2. Execução inválida é guardada e repetida uma vez. Cinco falhas param a campanha.
3. A conferência reprova a execução do N12A sem o critério de alcance ligado, e a do N12 com ele.
4. A análise é `scripts/closed_loop/comparar_pr30.py`, só depois da última execução.

## Nota de 2026-12-31: versão da Beamformer

Escrita antes da primeira execução. O plano e os critérios não mudam.

- Esta campanha usa a Beamformer que ajusta a **potência**, como nas campanhas S6E anteriores e na coleta que treinou a RDL-N2.
- O ramo `feat/beamformer-feixes` traz outra versão, que ajusta os feixes. No S6E ela não faria pedidos, porque a antena da gNB tem um só elemento. Ela fica para os próximos cenários S6.
- **Limitação conhecida:** a versão usada aqui lê a falta de medida como sinal ruim até cerca de 1,2 s e pede aumento de potência sem precisar (achado 126 daquele ramo). Isso vale para todos os braços. Os resultados precisam citar essa limitação.
