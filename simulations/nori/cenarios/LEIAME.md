# Cenários da Network Layout Interface (NLI)

Cada arquivo JSON descreve uma rede e o tráfego dela. O componente `nori-nli` (patch 0003) lê o arquivo e monta a simulação no NORI. **Cenário novo é arquivo novo:** não precisa de patch nem de recompilar.

## De onde vêm os valores

- **S0 a S7:** são os parâmetros dos programas nativos do projeto (`simulations/ns3/scenario_rdl_*.cc`) com os ajustes usados quando a RDL decide a cada janela (`simulations/ns3/conflicts/catalog.json` e `closed_loop.json`). O campo `_origem` de cada arquivo diz o programa e os ajustes.
- **S11, S13 e G2:** são os argumentos do catálogo para o programa `scenario_rdl_multicell.cc` ([pré-registro 13, emenda 2](../../../docs/preregistros/13_ablacao_conhecimento_rdl_n1.md)).
- **S9, S10, S12, S14 e S15:** também são os argumentos do catálogo para o `scenario_rdl_multicell.cc`. Ainda não foram validados no RIC real. S9 e S15 usam satélite e exigem o patch 0009.
- **S6E:** escala do S6, só para o RIC. Usa a grade de gNBs do S6, as fatias e o tráfego do S2 e o canal, a mobilidade e o handover ajustável do S5. O campo `_xapps` traz a ordem de entrada das xApps e os degraus (2 a 12).
- **S6F:** o S6E com feixes, para a Beamformer: antena de 4 por 8 elementos e as seis xApps do S6 (`S6Fx06`). Exige o patch 0012; validado no RIC real em 2026-12-31 ([docs/03](../../../docs/03_cenarios_e_conflitos.md#s6f-o-s6-com-feixes)).
- **S6G:** o S6F com grade de 4 por 8 feixes fixos no lugar da largura ajustável (`S6Gx06`): a Beamformer escolhe o feixe de cada UE. Exige os patches 0012 e 0013; validado no RIC real em 2026-12-31 ([docs/03](../../../docs/03_cenarios_e_conflitos.md#s6g-o-s6-com-grade-de-feixes)).
- **S8:** vem do exemplo `nori-rc-slicing-demo` do próprio NORI, com 300 Mb/s por UE.
- **S8B, S8C e S8D:** o S8 com outras cargas, só para o RIC ([pré-registro 15](../../../docs/preregistros/15_s8_tres_bracos.md)). Usam as quatro xApps do S8, num degrau só (`S8Bx04`, `S8Cx04` e `S8Dx04`).

Os parâmetros são iguais aos da simulação nativa, mas o sorteio não: as posições aleatórias seguem a mesma regra e caem em pontos diferentes. No S1, o escalonador é o `NoriRdlSchedulerOfdma`, um proporcional justo com peso ajustável, equivalente ao nativo. Compare os dois ambientes por conjuntos de sementes, não execução a execução.

## Campos

| Campo | Significado | Padrão |
| :-- | :-- | :-- |
| `nome`, `descricao` | identificação | |
| `simTime` | duração simulada, em s | ver o programa |
| `janelaDecisao` | a cada tantos segundos a simulação para e espera a RDL; 0 não espera | 0 |
| `periodoKpi` | período da série de KPIs gravada em CSV, em s | ver o programa |
| `radio` | `frequenciaHz`, `larguraHz`, `numerologia`, `canal`, `condicao`, `modeloCanal`, `srs`, `antenaGnb` e `antenaUe` (linhas, colunas), `elementoIsotropico`, `potenciaDbm`, `coordenadas` (`metros` ou `geograficas`) | os do 5G-LENA |
| `radio.colunasAtivas` | colunas da antena da gNB ligadas no início; com ele, o RIC pode mudar a largura do feixe (`BEAM_COLUMNS`). Vai de 1 às colunas de `antenaGnb` e exige `antenaUe` [1, 1] (patch 0012) | sem feixe ajustável |
| `radio.gradeFeixes` | feixes da grade [na vertical, na horizontal], de 2 a 256 no total; com ele, o RIC escolhe o feixe de cada UE (`BEAM_INDEX`). Não combina com `colunasAtivas`, exige `antenaUe` [1, 1] e, com o patch 0015, `modeloCanal` ThreeGpp, o padrão (patch 0013) | sem grade |
| `radio.atualizacaoCanalMs` | a cada tantos ms, refaz o canal de cada par gNB e UE na posição atual. Necessário quando há feixe e UE que anda; o UE não pode andar mais de 1 m por período (patch 0014) | o canal fica com as direções do início |
| `escalonador`, `handover` | `tipo` (classe do ns-3) e `atributos` | os do 5G-LENA |
| `fatiamento` | divide os PRBs da célula entre as fatias dos UEs; exige o `NoriRdlSchedulerOfdma`. `true`: cada fatia pode usar até 100 %, e com a célula cheia a de menor SST leva tudo. `{"1": 80, "2": 20}`: teto inicial de cada SST, em %, até o primeiro controle | falso |
| `gnbs` | lista com `posicao` [x, y, z], em m, e `potenciaDbm` | |
| `ues` | grupos com `quantidade`, `posicao`, `perfis` e `mobilidade` | |
| `ues[].posicao` | `tipo` `lista` (`pontos`), `caixa` (`x`, `y`, `z`) ou `disco` (`centro`, `raio`, `z`); `relativaAoGnb` soma a posição do gNB | |
| `ues[].perfis` | `quantidade`, `sst` (fatia) e `trafego` (`bytes`, `intervaloUs`, `inicio`, `fim`); sem `quantidade`, os perfis se alternam entre os UEs | |
| `ues[].mobilidade` | `fracao` dos UEs que anda, `velocidade` em m/s e limites `x` | parados |
| `radio.coordenadas` | `geograficas`: posições em [latitude, longitude, altitude em m] e centro do disco em [latitude, longitude]; o raio segue em metros. Obrigatória nos canais `NTN-*` e só neles; exige UEs parados, em `lista` ou `disco` (patch 0009) | `metros` |
| `atributos` | qualquer atributo do ns-3, como `"ns3::Classe::Atributo": "valor"` | |

Campo desconhecido encerra a execução com erro. Campos iniciados por `_` são comentários.

Para conferir um arquivo sem simular, use `nori-nli --arquivo=<arquivo> --validar=true`. Instalação e execução: [docs/09](../../../docs/09_bancada_nori.md#como-instalar-a-bancada).
