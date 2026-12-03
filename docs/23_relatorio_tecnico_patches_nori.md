# 23 — Relatório técnico dos patches do NORI (ns-3.42 + 5G-LENA + e2sim)

> Documento vivo. Registra, patch a patch, **o problema, a justificativa, o método, as decisões (inclusive o que foi
> descartado) e os resultados medidos**, para servir de base a pesquisas futuras e ao desenvolvimento de xApps (Near-RT
> RIC), rApps (Non-RT RIC) e funções O-CU/O-DU simuladas. Nenhum número aqui é sintético: cada valor vem de uma
> execução identificada (`experiments/runs/<execução>`), decodificada do PCAP da interface E2.

Base: NORI `8a30867` (ns-3.42, 5G-LENA, e2sim). Os patches ficam em
[`deploy/helm/nori-ns3/files/patches`](../deploy/helm/nori-ns3/files/patches) e o sha256 de cada um está em
[`reproducibility/versions.lock`](../reproducibility/versions.lock) (`nori_patches`). O entrypoint do chart aplica os
patches em ordem, com detecção cumulativa; um patch fora do lock reprova a regra R6 da certificação.

| Patch | Assunto | Estado |
|---|---|---|
| 0001 `rc-control-ack` | RICcontrolAcknowledge para o Control E2SM-RC de cotas de PRB | aplicado |
| 0002 `rdl-controles-e2` | handover, A3, peso do escalonador (RC) e estado/potência da célula (CCC), com ACK ou Failure | aplicado |
| 0003 `rdl-cenarios-multicelula` | exemplo `nori-rdl-multicell` (um nó E2 por gNB) | aplicado |
| 0004 `rdl-control-no-tempo-simulado` | trabalho da thread do E2 executado no tempo simulado (achado 73) | aplicado |
| 0005 `rdl-medidas-kpm` | medidas do KPM para as xApps em malha fechada (este documento, §5) | em validação |

---

## 5. Patch 0005 — medidas do KPM para as xApps em malha fechada

### 5.1 Problema

A avaliação do [doc 22](22_avaliacao_nori_s0_s15_oran.md) §2.1 mostrou que o relatório KPM do NORI não sustentava as
xApps em malha fechada:

- o atraso por UE não era reportado;
- o RSRP e o RSRQ, por célula e da servidora, também não;
- a fila por UE (`DRB.BufferSize.Qos`) saía fixa em 0;
- o número de PRBs da portadora estava fixo em 139, sem relação com a BWP;
- não havia medida de potência para as xApps e o rApp de energia.

### 5.2 Linha de base: primeira versão do 0005 (execução `nori_S8_B3_p5_seed9701`)

Configuração da execução:

- **Simulação:** S8 em malha fechada (`RC_MODE=xapps`), `nori-rc-slicing-flowmon`, 40 s simulados, 2 UEs, 1 gNB;
- **Tráfego:** `--trafficRate=300Mb/s` por UE;
- **Indications:** 960 Indications no PCAP (480 de nó e 480 por UE), todas decodificadas pelo codec E2SM-KPM do
  projeto (`src/e2/v3/codec`), sem falha.

Nesta primeira versão:

- o RSRP vinha do trace `NrUePhy::ReportUeMeasurements`;
- o atraso vinha da média de `RxPDU` do `NrBearerStatsCalculator`;
- a fila era estimada pela diferença de volume entre o PDCP do gNB e o RLC do UE.

| Medida | UE 1 (mín / mediana / máx) | UE 2 (mín / mediana / máx) | Leitura |
|---|---|---|---|
| `RF.serving.RSRP` (dBm) | −250,27 / −246,91 / −88,89 | −286,60 / −282,75 / −101,69 | **impossível** (§5.3.1) |
| `RF.serving.RSSINR` (dB, SINR L3) | 0,00 / 51,68 / 51,68 | 0,00 / 37,05 / 37,05 | plausível (UE perto do gNB) |
| `DRB.RlcSduDelayDl` (0,1 ms) | 15,63 / 15,63 / 15,64 | 15,63 / 15,63 / 15,64 | **constante**, só MAC+ar (§5.3.2) |
| `DRB.BufferSize.Qos` (bytes) | 0 / 3,7·10⁸ / 7,6·10⁸ | 0 / 3,9·10⁸ / 7,8·10⁸ | **impossível** com buffer de 10 KB (§5.3.3) |
| `DRB.UEThpDl` (kbit/s) | 0 / 14 207,92 / 77 506,94 | 0 / 14 207,92 / 77 506,94 | ~14 Mb/s servidos contra 300 Mb/s oferecidos |
| `RRU.PrbUsedDl` por UE | 0 / 228 / 228 | 0 / 228 / 228 | célula saturada |

No nó, as medidas foram estas:

- `RRU.PrbAvailDl` = 266 em todas as 480 amostras. O valor fixo antigo (139) subestimava a portadora em 48 %.
- `RRU.PrbUsedDl` teve mediana de 266 e `RRU.PrbTotDl` (%) teve mediana de 100.
- `PEE.AvgPower` ficou entre 520,00 e 520,05 W.
- `DRB.MeanActiveUeDl` = 2 e `RRC.ConnMean` = 2.

O PEE confere com o modelo EARTH implementado, P = N_TRX·(P0 + Δp·P_tx·carga), com N_TRX = 4, P0 = 130 W e Δp = 4,7.
O exemplo `nori-rc-slicing-flowmon` não define `TxPower`, então o gNB fica no padrão do 5G-LENA, 4 dBm (≈ 2,5 mW).
Com carga 1, P = 4 × (130 + 4,7 × 0,0025) = 520,047 W, exatamente o máximo medido. Com P_tx de 4 dBm, a carga quase
não move a potência: para estudos de energia, o cenário precisa de uma potência de macro/micro célula realista (por
exemplo, 40 a 46 dBm; §5.7).

### 5.3 Diagnóstico (lido no código do 5G-LENA, `contrib/nr/model`)

#### 5.3.1 RSRP de −247 dBm

O mapa de RSRP que o `NrUePhy` entrega no trace `ReportUeMeasurements` sai da PSD do PSS de controle. Essa PSD não
passa pelo modelo de propagação do canal, portanto não reflete o canal real. O ruído térmico por elemento de recurso
fica em −174 + 10·log10(30 kHz) ≈ −129 dBm. Um RSRP de −247 dBm estaria, portanto, cerca de 118 dB abaixo do ruído, o
que não é compatível com o SINR de 51,7 dB medido no mesmo UE. Os poucos valores próximos de −89 dBm (máximo) mostram
que o trace às vezes acerta a ordem de grandeza, mas não de forma confiável. O RSRQ do mesmo trace é sempre 0: o código
traz o comentário "LEAVE IT 0 FOR THE MOMENT".

**Decisão:** abandonar o trace e calcular o RSRP e o RSRQ pela definição do 3GPP TS 38.215, com o modelo de propagação
do próprio canal (`SpectrumChannel::GetPropagationLossModel()->CalcRxPower`):

- RSRP da célula *c* (dBm por RE) = P_tx,c − 10·log10(12·N_RB,c) − L(c, UE), em que L é a perda do modelo 3GPP do
  canal (perda de percurso, sombreamento e LOS/NLOS), sem o ganho de feixe e o desvanecimento rápido;
- RSSI = Σ_c P_RE,c · 12 · N_RB, somado sobre as células do mesmo canal (carga plena), mais o ruído
  k·T·Δf·12·N_RB·NF_UE;
- RSRQ = N_RB · RSRP_servidora / RSSI (dB).

**Descartados:**

- *Corrigir o PHY do UE no 5G-LENA.* Os patches do projeto se aplicam apenas a `contrib/nori`; mexer em `contrib/nr`
  exigiria outro mecanismo de patch e afastaria o simulador da versão publicada.
- *Usar a SINR L3 para derivar o RSRP.* A SINR já inclui interferência, então não permite separar o RSRP de cada célula.

**Limitação assumida:** o RSRP calculado não inclui o ganho de beamforming nem o desvanecimento rápido. Ele equivale a
um RSRP filtrado em L3, que é justamente o que as xApps de handover e de mobilidade consomem.

#### 5.3.2 Atraso constante de 1,56 ms

No RLC UM do 5G-LENA, o carimbo de tempo (`NrRlcTag`) é colocado ao montar a PDU para o MAC (linha 415 de
`nr-rlc-um.cc`), e não na chegada do SDU (`DoTransmitPdcpPdu`). Por isso, o atraso do trace `RxPDU` mede só MAC, HARQ
e ar, deixando de fora a espera na fila de transmissão, que é a parte que muda com a carga e com as cotas de PRB. Daí
o valor praticamente fixo (15,63 a 15,64 × 0,1 ms) durante toda a execução, com a célula saturada.

#### 5.3.3 "Backlog" de centenas de MB

O RLC UM tem `MaxTxBufferSize` = 10 KB (padrão, linha 24 de `nr-rlc-um.cc`). Com 300 Mb/s oferecidos e cerca de
14 Mb/s servidos, quase todo SDU que chega com o buffer cheio é descartado (`TxDrop`, linhas 136–147). A estimativa
"volume enviado pelo PDCP − volume recebido pelo RLC do UE" soma esses descartes como se fossem fila, e por isso
cresce sem limite (7,6·10⁸ bytes ao fim). A fila real nunca passa de 10 KB por DRB.

#### 5.3.4 Vazão do KPM 12 vezes menor que a do FlowMonitor

O `DRB.UEThpDl` da linha de base teve mediana de 14,2 Mb/s, enquanto o FlowMonitor da mesma simulação mede
151,49 Mb/s por UE: 300 Mb/s oferecidos, 50,85 % de perda e 2,94 ms de atraso fim a fim. Esses números saem da
execução `nori_S8_B3_p5b_seed9702`, cuja simulação rodou até o fim (§5.5).

A causa está no patch 0002. Ali, a vazão por UE é o volume do PDCP desde o último relatório por UE, dividido pela
periodicidade nominal (1 s). A referência ("último relatório") é única por UE, mas há uma subscrição por xApp. Na
S8, os 480 relatórios de nó em 40 s com periodicidade de 1 s indicam 12 subscrições ativas. Cada relatório cobre, portanto, cerca de
1/12 s de volume, e a divisão por 1 s dá uma vazão cerca de 12 vezes menor: 151,49 / 12 ≈ 12,6 Mb/s, compatível
com a mediana de 14,2 Mb/s.

**Correção (0005):** dividir pela duração real da janela. Relatórios de outras subscrições no mesmo instante
simulado repetem a última vazão calculada, para não reportar 0. A mesma regra vale para o atraso e o descarte.

**Implicação para trabalhos anteriores:** decisões de xApps que usaram `DRB.UEThpDl` absoluto do NORI com várias
xApps assinando viram uma vazão subestimada na proporção do número de subscrições. Decisões baseadas em razões
entre fatias ou entre UEs não foram afetadas, porque o fator é o mesmo para todos.

**Observação lateral (5G-LENA):** com `m_enablePdcpDiscarding` ligado, o RLC UM dispara `TxDrop` por atraso de cabeça
de fila, mas o pacote continua sendo armazenado (linhas 103–131). O trace, nesse caso, não corresponde a um descarte
de fato. Esse modo não é usado nas execuções do projeto, mas qualquer contagem de perdas que o ative precisa levar isso
em conta.

### 5.4 Método adotado na segunda versão do 0005

A fila de transmissão do RLC de cada DRB do gNB é reconstruída pelos traces, sem mexer em `contrib/nr`:

| Evento | Trace | Efeito na fila *Q* |
|---|---|---|
| SDU entra no RLC | `TxPDU` do `NrPdcp` do DRB | Q += tamanho |
| SDU descartado (buffer cheio) | `TxDrop` do `NrRlc` | Q −= tamanho |
| PDU sai para o MAC | `TxPDU` do `NrRlc` | Q −= (tamanho − 2 bytes de cabeçalho estimados), com Q limitado a [0, MaxTxBufferSize] |

A cada evento, a área ∫Q dt é acumulada. Em cada janela de relatório (entre dois relatórios por UE), as medidas são:

- **`DRB.BufferSize.Qos`:** Q no instante do relatório (bytes), por UE. No nó, é a soma dos UEs.
- **`DRB.RlcSduDelayDl`** (unidade de 0,1 ms do TS 28.552): espera na fila mais o atraso da PDU, em que
  - a espera na fila sai da lei de Little, W_q = ΔÁrea / ΔBytes servidos;
  - o atraso da PDU (MAC, HARQ e ar) é a média de `RxPDU` na janela.
- **`DRB.RlcPacketDropRateDl` (%):** SDUs descartados ÷ SDUs que chegaram na janela.

**Detalhes de implementação:**

- Os traces de cada DRB são ligados na primeira vez em que ele aparece no relatório.
- O objeto do RLC é mantido vivo, para que o endereço usado como chave não seja reaproveitado.
- Quando um DRB some (handover), a fila dele é zerada.

**Erro da estimativa:** o cabeçalho do RLC UM tem 2 bytes mais os indicadores de comprimento, e a fila é limitada a
cada transmissão; o erro fica abaixo de 0,2 % para PDUs de 1 KB. Em RLC AM (sem limite de buffer), retransmissões e
PDUs de status entram como saída, e a fila fica subestimada; as execuções do projeto usam UM.

### 5.5 Resultados da segunda versão

*(Preenchido após a revalidação, a partir das execuções `nori_S8_B3_p5b_seed9702` e seguintes.)*

### 5.6 Falha de E2 Setup durante a validação: plataforma, não patch

Nas execuções 9702, 9703 e 9704 o NORI enviou o E2 Setup Request e não recebeu resposta: a cadeia ficou vazia e
houve 0 Indications, embora a simulação tenha rodado até o fim. Como o tamanho do E2 Setup crescia a cada versão do
0005 (1757, 1774 e 1799 bytes), a hipótese inicial era que a descrição da função KPM, com nomes novos de medida,
estivesse estourando algum limite do RIC. As verificações foram estas:

1. **Mensagem bem formada.** Os E2 Setup Requests da 9701 (boa) e da 9703 (sem resposta) decodificam sem erro com o
   codec ASN.1 do projeto.
2. **Caminho no E2Term (código público, `ric-plt-e2`, `sctpThread.cpp`).** O E2Term converte o E2 Setup inteiro
   para XER, num buffer que cresce conforme a necessidade, e o envia ao E2Mgr por RMR, com mensagem do tamanho do
   XML mais 256 bytes. Toda falha nesse caminho gera log de erro, e não houve nenhum. O E2Mgr aceita mensagens RMR de
   até 65 536 bytes (`maxMsgSize`), muito acima dos poucos KB desse XML.
3. **Teste discriminante.** A 9704 foi recompilada sem os dois nomes novos, com um E2 Setup idêntico ao da 9701
   (1757 bytes), e também ficou sem resposta. Isso descarta o patch 0005 como causa.
4. **Causa.** O E2Mgr estava sem instância de E2T registrada (`/v1/e2t/list` vazio, "an empty E2T address
   received"). O keep-alive 1101 do E2Mgr para o E2Term também falhava por falta de rota ("could not find an
   endpoint based on msg type"). É o **achado 49** de novo: o RtMgr monta a rota do keep-alive a partir da lista de
   E2T do próprio E2Mgr, e, se essa lista se perde, o E2Mgr deixa de aceitar o E2 Setup, sem nenhum log no E2Term.

5. **Segunda causa, depois do reinício do E2Term (9705).** Com o E2T de novo na lista, a 9705 também ficou sem
   resposta. O log do E2Term mostra a conexão do NORI e, logo depois, `RMR_ERR_NOENDPT` ao enviar o E2 Setup ao
   E2Mgr (tipo 12001). O RMR de um E2Term recém-reiniciado só passa a ter rota para o E2Mgr quando o RtMgr distribui
   a tabela nova: na 9705 isso levou 32 s depois da conexão do NORI. O E2 Setup que chega nesse intervalo é perdido
   sem resposta, e o e2sim não o reenvia. Além disso, `/v1/e2t/list` lista o E2T pelo IP fixo do serviço, então a
   entrada aparece mesmo antes de o RMR estar pronto: o passo 2b sozinho dá falso positivo.

**Correção na bancada.** O `scripts/bancada_ordem.sh` ganhou dois passos:

- **2b:** confere `/v1/e2t/list` no E2Mgr. O `reparar` reinicia o E2Term quando a lista está vazia ou quando o
  E2Term subiu antes do RtMgr, porque ao subir ele envia o E2_TERM_INIT e se registra de novo; depois espera o
  registro (até 3 min).
- **3b:** confere que o RMR do E2Term está pronto. O log precisa ter "stop sending E2_TERM_INIT" e, depois disso,
  nem "GOT No messages from any xApp" nem `RMR_ERR_NOENDPT` com 12001. O `reparar` espera até 3 min por isso antes
  de liberar o NORI.

A verificação de ordem antiga aprovava a bancada nos dois estados, e por isso a falha passou despercebida. Com 2b e
3b, a 9706 teve a cadeia completa (E2 Setup, subscrição, Indications, RIC Control e ACK).

**Lição para quem desenvolve xApps no O-RAN SC:**

- Não basta checar se os pods do RIC estão prontos.
- É preciso conferir o estado lógico do RIC: o registro do E2T no E2Mgr, as rotas 12001 (E2 Setup) e 1101
  (keep-alive) nas tabelas do RtMgr e se o RMR do E2Term já recebeu essas rotas.
- Uma xApp que não recebe Indications pode estar diante de um RIC que nunca aceitou o nó E2, e nenhum componente
  avisa isso em log de erro.

### 5.7 Pontos em aberto e ideias para pesquisas futuras

- **PEE.AvgPower:** o modelo EARTH (P = N_TRX·(P0 + Δp·P_tx·carga) ativo; 4,3 W em sono) já pondera a potência de
  RF pela carga. Com o `TxPower` padrão do 5G-LENA (4 dBm), o termo de carga vale no máximo 0,05 W, e o PEE só
  distingue ativo de sono. Para estudos de energia (S2, GreenRAN, rApp de energia), os cenários precisam fixar um
  `TxPower` realista. Isso muda também o RSRP absoluto, mas não o RSRQ nem o SINR em cenários limitados por
  interferência.
- **Escolha da potência de TX:** o exemplo também posiciona os UEs a 20 m e a 40 m de um gNB a 10 m de altura,
  canal UMi-LOS a 3,5 GHz, 100 MHz e numerologia 1 (30 kHz, 266 PRBs úteis). Pelo modelo UMi-LOS do TR 38.901,
  PL = 32,4 + 21·log10(d₃D) + 20·log10(f_GHz), o RSRP esperado sem ganho de feixe e sem sombreamento fica perto de
  −102 dBm (UE a 20 m) e de −108 dBm (UE a 40 m). O SINR L3 reportado (51,7 e 37,0 dB) inclui o ganho dos arranjos
  de antena, que o RSRP calculado não inclui (§5.3.1). Essa diferença deve ser levada em conta ao comparar limiares
  de handover em RSRP e em SINR.
- O RSRP calculado é determinístico para a geometria. Para estudos de handover baseados em medidas ruidosas, convém
  acrescentar o filtro L3 (TS 38.331, coeficiente k) sobre um RSRP com desvanecimento rápido, quando o 5G-LENA o expuser.
- `DRB.RlcPacketDropRateDl` é a medida mais sensível para a xApp de fatiamento: com 300 Mb/s oferecidos, a fração de
  descarte expõe diretamente quanto cada fatia perde, o que a vazão sozinha não mostra.
