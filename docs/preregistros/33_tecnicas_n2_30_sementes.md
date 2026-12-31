# 33. Técnicas da RDL-N2 em 30 sementes novas

Registrado em 2026-12-31, antes da primeira execução.

**Por que esta campanha.** Nas 43 execuções com sorteio de ações, a árvore curta decidiu melhor que a RDL-N1 na família B e o XGBoost decidiu melhor que a árvore na família E. O segundo ganho depende de três sementes, que têm quase todos os conflitos dessa família. Falta medir as técnicas em execuções que nenhuma delas viu.

**Origem.** Pedido do autor em 2026-12-31: agendar a quantidade de sementes calculada em [docs/08 §8.2 da Fase 2](https://github.com/georgebarbosa3090/XApp-RDL-F2/blob/feat/confirmacao-tecnicas/docs/08_levantamento_tecnicas_e_mappo.md).

**Família B e família E.** São os dois tipos de conflito que o S6E produz em quantidade. A definição de cada família está na [Fase 2](https://github.com/georgebarbosa3090/XApp-RDL-F2/blob/main/docs/07_ambiente_ampliado_rdl_n2.md).

## Desenho

| Item | Valor |
| :-- | :-- |
| Caminho | NORI v3.00, E2Term, RMR, xApps em pods, rApps pelo A1; executor `scripts/run_nori3.sh` |
| Propostas | malha fechada: vêm das xApps em execução, que leem o KPM a cada janela |
| Rede | S6E: 4 células, 30 UEs, 30 s, janela de 0,2 s |
| Regra | `N12X`: a RDL-N2 sorteia uma ação admissível com ε = 0,5 e grava a probabilidade |
| Execuções | 30, cada uma com uma semente própria |
| Sementes | 33001–33006 com 12 xApps, 33007–33014 com 10, 33015–33022 com 8, 33023–33030 com 6 |
| Reserva | 33031–33036 |
| Validação antes | 12 xApps, sementes 33991 e 33992, fora do teste |
| Código | Fase 1 a partir de `4411a538`, Fase 2 em `a9498f50`: os da última parte da coleta de treino |
| Roteiro | `scripts/campanha_pr33.sh` |
| Onde | servidor remoto, em duas filas isoladas; cabe numa fila só com `FILAS=1` |
| Duração | estimada em 11 a 18 h com duas filas |

- **Por que o código da coleta, e não o atual:** as técnicas aprenderam com decisões feitas por ele. As correções dos achados 117 e 118 vieram depois e mudam quais propostas disputam. Com elas, a diferença medida misturaria semente nova com código novo.
- **Por que uma semente por execução:** com três sementes repetidas em vários degraus, não dava para separar a técnica do acaso da semente.
- **Por que menos execuções com 12 xApps:** a proporção é a das 11 execuções usadas na conta das sementes (3, 3, 3 e 2).

## Hipóteses e critério

O [critério da Fase 2](https://github.com/georgebarbosa3090/XApp-RDL-F2/blob/18df7130961c3470a6ba1cf27c2e59908fbc9a07/experiments/tecnicas_n2/criterio_confirmacao.md) foi publicado antes, no commit `18df7130`, com o programa da análise. As técnicas aprendem só com as 43 execuções antigas.

| | Hipótese | Confirmada se |
| :-: | :-- | :-- |
| H33.1 | na família E, o XGBoost decide melhor que a árvore curta | veredito "melhor", com intervalo de 97,5% |
| H33.2 | na família B, a árvore curta decide melhor que a RDL-N1 | veredito "melhor", com intervalo de 97,5% |

- **Análise única,** com `confirmar_tecnicas.py`, depois da última execução. Até lá não se calcula recompensa nem ganho; o registro da campanha só conta decisões.
- **Nada muda na RDL por este resultado.** Levar uma técnica para a malha fechada exige outro pré-registro.
- **Não é comparação de regras:** a `N12X` sorteia ações. A satisfação destas execuções não entra em tabela com `B2`, `B3F` ou `N12`.

## Validade

- Vale a execução com `valida: true` em `ric/conferencia.json`. O critério não olha o resultado.
- A execução inválida vai para `experiments/runs_failed` e é repetida uma vez, com a mesma semente. Se falhar de novo, entra a próxima semente da reserva, no mesmo cenário. As trocas são relatadas.
- Cinco falhas param a campanha.

## Limites conhecidos

- **Defeito do simulador na reconexão.** O 5G-LENA v5.1 pode dar a um UE que se reconecta a identidade de outro que chegou por handover, e parte dos UEs para de receber dados. Isso foi visto no S6 em 3 execuções das campanhas 27 e 32. Ele não depende da técnica, mas pode aumentar a variação. A execução atingida continua valendo e é contada no relato.
- **Decisões isoladas.** O teste mede cada decisão 1 s depois, e não o efeito de trocar a regra durante a execução inteira.
- **Mesma rede do treino,** com outras sementes. O resultado não vale para outra rede.

## Nota de 2026-12-31: versão da Beamformer

Escrita antes da primeira execução. O plano e os critérios não mudam.

- Esta campanha usa a Beamformer que ajusta a **potência**, como nas campanhas S6E anteriores e na coleta que treinou a RDL-N2.
- O ramo `feat/beamformer-feixes` traz outra versão, que ajusta os feixes. No S6E ela não faria pedidos, porque a antena da gNB tem um só elemento. Ela fica para os próximos cenários S6.
- **Limitação conhecida:** a versão usada aqui lê a falta de medida como sinal ruim até cerca de 1,2 s e pede aumento de potência sem precisar (achado 126 daquele ramo). Isso vale para todos os braços. Os resultados precisam citar essa limitação.
