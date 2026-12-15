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
| 0005 `rdl-medidas-kpm` | medidas do KPM para as xApps em malha fechada (este documento, §5) | validado na área de desenvolvimento (9707, §5.5); S8 oficial depende do `helm upgrade` do chart |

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

<table>
<thead>
<tr><th rowspan="2">Medida</th><th colspan="3">UE 1</th><th colspan="3">UE 2</th><th rowspan="2">Leitura</th></tr>
<tr><th>mín.</th><th>mediana</th><th>máx.</th><th>mín.</th><th>mediana</th><th>máx.</th></tr>
</thead>
<tbody>
<tr><td><code>RF.serving.RSRP</code> (dBm)</td><td align="right">−250,27</td><td align="right">−246,91</td><td align="right">−88,89</td><td align="right">−286,60</td><td align="right">−282,75</td><td align="right">−101,69</td><td><b>impossível</b> (§5.3.1)</td></tr>
<tr><td><code>RF.serving.RSSINR</code> (dB, SINR L3)</td><td align="right">0,00</td><td align="right">51,68</td><td align="right">51,68</td><td align="right">0,00</td><td align="right">37,05</td><td align="right">37,05</td><td>plausível (UE perto do gNB)</td></tr>
<tr><td><code>DRB.RlcSduDelayDl</code> (0,1 ms)</td><td align="right">15,63</td><td align="right">15,63</td><td align="right">15,64</td><td align="right">15,63</td><td align="right">15,63</td><td align="right">15,64</td><td><b>constante</b>, só MAC+ar (§5.3.2)</td></tr>
<tr><td><code>DRB.BufferSize.Qos</code> (bytes)</td><td align="right">0</td><td align="right">3,7·10⁸</td><td align="right">7,6·10⁸</td><td align="right">0</td><td align="right">3,9·10⁸</td><td align="right">7,8·10⁸</td><td><b>impossível</b> com buffer de 10 KB (§5.3.3)</td></tr>
<tr><td><code>DRB.UEThpDl</code> (kbit/s)</td><td align="right">0</td><td align="right">14 207,92</td><td align="right">77 506,94</td><td align="right">0</td><td align="right">14 207,92</td><td align="right">77 506,94</td><td>~14 Mb/s servidos contra 300 Mb/s oferecidos</td></tr>
<tr><td><code>RRU.PrbUsedDl</code> por UE</td><td align="right">0</td><td align="right">228</td><td align="right">228</td><td align="right">0</td><td align="right">228</td><td align="right">228</td><td>célula saturada</td></tr>
</tbody>
</table>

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

Duas execuções da S8 em malha fechada pelo RIC real (Release J), com o mesmo exemplo da §5.2 (300 Mb/s oferecidos
por UE, 40 s simulados, E2Periodicity de 1 s):

- **`nori_S8_B3_p5f_seed9706`:** segunda versão do 0005, ainda com a vazão pelo PDCP.
- **`nori_S8_B3_p5g_seed9707`:** versão final, com a vazão entregue pelo RLC do UE (sha256 do patch
  `d754d9c988ec…` no `versions.lock`).

As estatísticas vêm de **todas** as Indications do PCAP E2, decodificadas pelo codec do projeto (958 em cada
execução, 0 falhas de decodificação), e não de amostras.

**Cadeia (9707):**

- E2 Setup (#002), Subscription (#012), KPM_t0 (#176), RIC Control decidido pela RDL-N1 (#177), ACK (#178) e
  KPM_t1 (#201);
- concordância do tshark 4.2.2 com o codec em 1052 mensagens;
- ACK correlacionado na xApp em 6,5 ms;
- 78 Indications recebidas pela xApp por RMR, todas casadas por sha256 com o PCAP.

Medianas por UE. Nas medidas de rádio, cada execução tem uma subcoluna por UE; nas demais, um valor por execução. Na 9701, o RSRP e o RSRQ deram um só valor para os dois UEs.

<table>
<thead>
<tr><th rowspan="2">Medida</th><th colspan="2">9701 (1ª versão)</th><th colspan="2">9706</th><th colspan="2">9707 (final)</th><th rowspan="2">Referência independente</th></tr>
<tr><th>UE1</th><th>UE2</th><th>UE1</th><th>UE2</th><th>UE1</th><th>UE2</th></tr>
</thead>
<tbody>
<tr><td><code>RF.serving.RSRP</code> (dBm)</td><td colspan="2" align="center">−247</td><td align="right">−100,47</td><td align="right">−111,03</td><td align="right">−102,95</td><td align="right">−107,55</td><td>UMi-LOS (TR 38.901) sem ganho de feixe: ≈ −102 (20 m) e −108 dBm (40 m)</td></tr>
<tr><td><code>RF.serving.RSRQ</code> (dB)</td><td colspan="2" align="center">0</td><td align="right">−10,81</td><td align="right">−11,00</td><td align="right">−10,82</td><td align="right">−10,88</td><td>carga plena: 10·log10(1/12) ≈ −10,79 dB</td></tr>
<tr><td><code>RF.serving.RSSINR</code> (L3, dB)</td><td align="right">51,7</td><td align="right">37,0</td><td align="right">49,36</td><td align="right">36,68</td><td align="right">44,64</td><td align="right">39,94</td><td>SINR do 5G-LENA, com ganho dos arranjos</td></tr>
<tr><td><code>DRB.BufferSize.Qos</code> (fila do RLC)</td><td colspan="2" align="center">centenas de MB</td><td colspan="2" align="center">9486 B (máx. 10 034)</td><td colspan="2" align="center">9486 B (máx. 9780)</td><td><code>MaxTxBufferSize</code> = 10 KB</td></tr>
<tr><td><code>DRB.RlcSduDelayDl</code> (×0,1 ms)</td><td colspan="2" align="center">15,6 (constante)</td><td colspan="2" align="center">19,4</td><td colspan="2" align="center">19,4 (1,94 ms)</td><td>espera na fila (Little) + atraso de ar</td></tr>
<tr><td><code>DRB.RlcPacketDropRateDl</code></td><td colspan="2" align="center">—</td><td colspan="2" align="center">50,85 %</td><td colspan="2" align="center">50,85 %</td><td>perda da FlowMonitor: 50,85 %</td></tr>
<tr><td><code>DRB.UEThpDl</code></td><td colspan="2" align="center">12× menor que a FlowMonitor</td><td colspan="2" align="center">308,8 Mb/s (carga oferecida)</td><td colspan="2" align="center"><b>152,0 Mb/s</b></td><td>FlowMonitor: <b>151,49 Mb/s</b> por fluxo</td></tr>
<tr><td><code>PEE.AvgPower</code> (nó)</td><td colspan="2" align="center">520 W</td><td colspan="2" align="center">520,05 W</td><td colspan="2" align="center">520,05 W</td><td>EARTH com TxPower de 4 dBm (§5.7)</td></tr>
</tbody>
</table>

**Leitura dos resultados:**

- **Vazão.** A 9706 mostrou que o volume do PDCP é a carga **oferecida**: metade dos pacotes é descartada na fila
  do RLC antes da transmissão. A versão final mede o volume **entregue** ao RLC do UE e coincide com a FlowMonitor
  (erro de 0,3 %). Para uma xApp de fatiamento, essa é a diferença entre ver a demanda e ver o serviço prestado.
- **Rádio.** O RSRP fica dentro de 1 dB do valor de referência do TR 38.901. O RSRQ segue a carga plena de um gNB
  com todos os PRBs ocupados (266 de 266 no nó), como esperado com 300 Mb/s oferecidos.
- **Fila, atraso e descarte.** São coerentes entre si: fila quase cheia (9,5 de 10 KB), espera de cerca de 1,9 ms
  e descarte igual à perda medida de forma independente pela FlowMonitor.
- **RSRP e SINR mudam entre as execuções 9706 e 9707,** embora a configuração de rádio seja a mesma. Medido, não
  investigado: a causa provável é a posição dos UEs ou o sombreamento, que dependem da semente.
- **PEE.** Continua sem sensibilidade à carga com o TxPower padrão; ver §5.7.

**Efeito do RIC Control nas duas execuções.** As regras v5 e v6 deram INCONSISTENT e NOT_TESTABLE: os tetos
decididos (SST1 ≤ 40 %, SST2 ≤ 60 %) não restringem com dois UEs saturados, e a vazão por fatia ficou em 151,49 Mb/s
antes e depois. Isso não está ligado ao 0005: é a calibração do cenário S8 (níveis que restringem: 10, 15, 20 e
30 %).

**Proveniência.** As duas execuções rodaram com o 0005 aplicado à área de desenvolvimento do NORI. A proveniência
registrada lista os patches do chart (0001–0004), então elas validam a técnica, mas não entram em campanha
certificada. A S8 oficial com o 0005 depende do `helm upgrade` do chart `nori-ns3`, que já leva o patch e o sha256.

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

## 6. Plataforma: laço Non-RT fechado (rApps, A1-PMS, A1 Mediator e RDL)

Não é patch do NORI, mas fecha a malha que o NORI alimenta. Registrado aqui porque condiciona qualquer xApp ou rApp
que dependa de política A1.

### 6.1 Sintoma

Em 3/12/2026 o laço Non-RT estava aberto:

- os rApps de governança e do GreenRAN estavam em CrashLoopBackOff (59 reinícios);
- o A1-PMS recebia 503 do A1 Mediator ao recriar a política `20008/ts-limiar`, a cada minuto.

A RDL decidia só com a configuração de base, sem as políticas de energia, SLA e governança.

### 6.2 Causa (achado 82 do docs/07)

1. O DBaaS (Redis do SDL do RIC) roda sem persistência (`appendonly no`, `save ""`). Os tipos de política A1 ficam
   nele.
2. A bancada reiniciou (WSL). O A1 Mediator voltou com `GET /A1-P/v2/policytypes` = `[]` e passou a responder
   "Policy Type Not Found" (HTTP 503) ao PUT do A1-PMS.
3. O A1-PMS sincroniza o RIC recriando as políticas que guarda. A falha marcou o `ric1` como UNAVAILABLE, com
   `policytype_ids` vazio.
4. Com o RIC indisponível, o A1-PMS respondeu 423 aos rApps. Os rApps tratavam qualquer resposta diferente de
   200/201 como fatal e saíam com código 1, e o Kubernetes os reiniciava sem fim.

### 6.3 Correção

- **Bancada** (`scripts/bancada_ordem.sh`, passo 6): verifica os 6 tipos A1 (20000 governança, 20001 intenção
  GreenRAN, 20002 modelo CARDL, 21000 RANSlicer-GreenRAN, 21001 EnergySaver-GreenRAN, 20008 TS), o `ric1`
  AVAILABLE e os rApps prontos. O `reparar` faz quatro coisas:
  - recria os tipos pelo E2Mgr, a partir da fonte única `src/interfaces/a1_rmr.py`;
  - reinicia o pod AD/QP, que registra o 20008 ao subir;
  - espera o A1-PMS sincronizar;
  - reinicia os rApps parados.
- **rApps** (`rapps/governance_rapp.py`, `rapps/resource_optimizer_gr.py`): em serviço, RIC indisponível (423),
  tipo ausente (503) e RDL fora do ar passam a ser transitórios. A política fica pendente e é republicada no ciclo
  seguinte. Com `--once`, o erro continua sendo devolvido (`tests/unit/test_rapps_resiliencia.py`).
- **Nome:** o rApp do GreenRAN passou a se chamar **Resource_Optimizer_GR**:
  - arquivo `rapps/resource_optimizer_gr.py`;
  - deployment `rapp-resource-optimizer-gr`;
  - serviço `Resource_Optimizer_GR` no A1-PMS.

  As instâncias (`greenran-*`) não mudaram, porque o mapa de donos dos campos A1 (`RDL_A1_FIELD_OWNERS`) usa o ID
  da instância.

### 6.4 Verificação de ponta a ponta (3/12/2026, commit `e04c4b18`)

| Elo | Evidência |
| :-- | :-- |
| rApp → A1-PMS | Resource_Optimizer_GR publica 20001/`greenran-rdl`, 21000/`greenran-ranslicer` e 21001/`greenran-energysaver` com HTTP 201; a governança publica 20000/`rdl-governance` com HTTP 200 |
| A1-PMS → A1 Mediator | `ric1` AVAILABLE, `policytype_ids` = 20000, 20001, 20002, 20008, 21000, 21001; 5 políticas (`ts-limiar`, `rdl-governance`, `greenran-rdl`, `greenran-energysaver`, `greenran-ranslicer`) |
| A1 Mediator → RDL | eventos `a1_policy` na kpm-probe com `status: OK` e `applied: true`; a política efetiva muda `energy_weight`, `sla_weight` e `allow_neighbor_sleep` |

Ao trocar o serviço antigo pelo novo, a RDL registrou `DELETED` para `greenran-rdl` e, 4 s depois, a mesma instância
de novo. É o comportamento esperado: remover todas as políticas restaura a configuração de base, e a nova
publicação a substitui.

### 6.5 O que levar para o testbed

- O DBaaS sem persistência é uma escolha do chart do RIC. Desde 3/12 o `deploy_ric.sh` dá persistência ao DBaaS
  por padrão (§6.6); no testbed, o mesmo script sobe o mesmo DBaaS. Sem isso, qualquer reinício do Redis abre o laço
  Non-RT, sem aviso nos rApps.
- Um rApp de produção deve tratar 423 e 503 como transitórios e expor seu estado (política pendente ou publicada)
  ao SMO, em vez de sair.
- O `bancada_ordem.sh verificar` (passos 1–6) é o critério de "bancada em ordem" para a malha completa: E2 (passos
  1–5) e A1 (passo 6).

### 6.6 DBaaS persistente (achado 85; critério 5 do gate GA1)

O chart `dbaas` do ric-dep não tem opção de persistência no modo autônomo. Ele monta o ConfigMap, só leitura, no
próprio `/data`, que é o `dir` do Redis. O chart oficial não foi alterado. O pós-renderizador do Helm
(`deploy/ric/helm-postrenderer/ric_helm_post_renderer.py`) muda o manifesto do DBaaS:

- o ConfigMap passa a ser montado em `/conf`, e o Redis lê `/conf/redis.conf`;
- `/data` vira um PVC `data` (`volumeClaimTemplates`, `ReadWriteOnce`, StorageClass padrão do cluster);
- o `redis.conf` ganha `appendonly yes` e `appendfsync everysec`; o RDB continua desligado (`save ""`).

O `scripts/deploy_ric.sh` faz isso por padrão:

```bash
bash scripts/deploy_ric.sh                                  # RIC_DBAAS_PERSIST=1, PVC de 1Gi
RIC_DBAAS_STORAGECLASS=<classe> bash scripts/deploy_ric.sh  # testbed: classe com reclaimPolicy Retain
RIC_DBAAS_PERSIST=0 bash scripts/deploy_ric.sh              # chart oficial, Redis sem disco
```

O `volumeClaimTemplates` de um StatefulSet não muda por `helm upgrade`. Quando a persistência muda, o script apaga e
recria o StatefulSet do DBaaS, o que reinicia o DBaaS e apaga o estado antigo. Depois disso, rode
`bash scripts/bancada_ordem.sh reparar`. O script também reinstala o plugin quando o instalado difere do repositório.

Na migração da bancada (3/12/2026), o `reparar` reiniciou o E2Term, e o pod novo caiu com "Failed to init inotify
(inotify_init1) Too many open files": o pod antigo ainda estava vivo, e o WSL tem
`fs.inotify.max_user_instances=128`. O `reparar` agora recria o E2Term (escala 0 e 1).

**Verificação na bancada (3/12/2026).** Com a bancada em ordem, o pod `statefulset-ricplt-dbaas-server-0` foi
apagado e recriado (novo `uid`, PVC `data-statefulset-ricplt-dbaas-server-0` em `local-path`):

| | Antes | Depois |
| :-- | :-- | :-- |
| chaves no Redis (`dbsize`) | 23 | 23, mesma lista |
| tipos A1 | 20000, 20001, 20002, 20008, 21000, 21001 | os mesmos |
| políticas | `rdl-governance`, `greenran-rdl`, `greenran-ranslicer`, `greenran-energysaver`, `ts-limiar` | as mesmas |
| E2T no E2Mgr (`/v1/e2t/list`) | `10.109.97.25:38000` | o mesmo |
| `bancada_ordem.sh verificar` | bancada em ordem | bancada em ordem, sem `reparar` |

Como as políticas persistem no A1 Mediator, ele não as reenvia. A RDL continua com a política efetiva da última
entrega (`a1_policy`, `applied: true`).

**No testbed.** Use o mesmo `deploy_ric.sh` e uma StorageClass com `reclaimPolicy: Retain`, para o volume
sobreviver a um `helm uninstall`. Repita o teste acima: apague o pod do DBaaS e rode o `verificar` sem `reparar`.
Com isso, o critério 5 do GA1 fica fechado também no testbed.
