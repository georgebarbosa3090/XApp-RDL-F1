# 15 — Plano de fatiamento para o testbed sem slicing: P1 (fatia no núcleo) e P4 (fatiamento na pilha aberta)

**Estado:** proposta, 2026-11-24. Detalha as propostas P1 e P4 da [varredura dos testbeds, §7](compliance/VARREDURA_TESTBEDS_OPENRAN_BRASIL.md), escritas depois de a equipe do GreenRAN informar, em 2026-11-12, que o testbed não terá fatiamento ([doc 11](11_greenran_xapps_rapp_e_testbed.md)). Nada aqui foi implementado ainda.

## 1. Onde P1 e P4 entram

A arbitragem da RDL não depende de fatiamento: a cota de PRB por fatia (`PRB_QUOTA`) é um dos parâmetros controlados (`src/e2/rc/control_parameter.py`). A falta de fatiamento no testbed afeta o papel do xSlice (hoje a qSlice), o RANSlicer-GreenRAN, os cenários com cota por fatia (S0, S1, S2, S6, S7, S8, S12, S14 e G1) e o gate TB7.

| Proposta | O que preserva | Prazo | Quem faz |
| :-- | :-- | :-- | :-- |
| P3 (teto de PRB da célula) | o conflito de PRB, sem fatias | imediato | RDL |
| **P1 (fatia no núcleo)** | o RANSlicer com fatia real, decidida pela xApp ou pela rApp e aplicada no 5GC | médio | RDL com o GT IQoS (UFPA) |
| **P4 (fatiamento na pilha aberta)** | a cota de PRB por fatia via E2SM-RC, como na norma | longo | grupo do GreenRAN e parceiros (entregáveis de código de fatiamento com a ASSE) |
| P5 (separar a evidência) | regra de relato: o que foi medido no ns-3 e o que foi medido no testbed | sempre | artigos |

Descrição: P1 e P4 não competem. O P1 dá fatia real logo, mas com troca lenta (no núcleo); o P4 dá a cota de PRB por fatia na RAN, que é o que a RDL arbitra na janela de 200 ms, mas depende de desenvolvimento na pilha.

## 2. P1: fatia no núcleo (5GC)

### 2.1 Ideia

Cada fatia é um S-NSSAI (SST e SD) no núcleo, com DNN, SMF e UPF próprios e QoS ou AMBR por fatia. A decisão de fatia (que UE fica em que fatia, e com que limite) vem do RANSlicer-GreenRAN, da rApp Resource_Optimizer_GR ou da RDL; a troca acontece no núcleo. É o caminho que o GT IQoS da UFPA já percorreu no testbed: xApp classificadora e gerenciadora de fatias em srsRAN, RIC do O-RAN SC e Open5GS, trocando a fatia do UE pelo SST da sessão PDU no núcleo, com vazão e PRB do KPM como entradas ([varredura, §3](compliance/VARREDURA_TESTBEDS_OPENRAN_BRASIL.md)).

### 2.2 Arquitetura

| Camada | Componente | Papel no P1 |
| :-- | :-- | :-- |
| UE | UEs comerciais ou srsUE com mais de um S-NSSAI permitido | pedem a sessão PDU na fatia indicada |
| RAN | gNB srsRAN (ou OAI) com a lista de S-NSSAI da célula | anuncia as fatias; não precisa de cota de PRB por fatia |
| Núcleo | Open5GS: AMF, NSSF, UDM e UDR comuns; um SMF e um UPF por fatia | seleciona SMF e UPF pelo S-NSSAI ([exemplo com Open5GS e srsRAN][s5ui-srsran]; [com UERANSIM][s5ui-snssai]); limita cada fatia pelo AMBR ou QoS da assinatura |
| Near-RT RIC | RIC do O-RAN SC, xApp RDL, RANSlicer-GreenRAN, KPM | o RANSlicer propõe; a RDL arbitra com as demais xApps |
| Atuador do núcleo (novo) | adaptador entre a RDL e o provisionamento do Open5GS | aplica a troca de fatia e o limite por fatia; devolve o resultado como um ACK do RC |
| Non-RT RIC | rApp Resource_Optimizer_GR e A1 21000 | intenção por fatia, como já é para o RANSlicer |

Descrição: o que é novo para a RDL é só o atuador do núcleo e o parâmetro que ele aplica; KPM, arbitragem, Safety Guard e registro continuam os mesmos.

### 2.3 Mudanças na RDL

| Peça | Mudança |
| :-- | :-- |
| Parâmetro | `SLICE_ASSIGN` (param_id 7): fatia (índice na lista de S-NSSAI do perfil do testbed) de um UE; e `SLICE_AMBR` (param_id 8), limite por fatia em Mb/s. Sem capacidade padrão: só despachados quando o perfil do testbed declara o atuador do núcleo (fail-closed, como `CELL_STATE` e `A3_OFFSET`). |
| Safety Guard | faixa e frequência por UE: no máximo uma troca de fatia por UE a cada `T_troca` (a medir, provavelmente segundos), porque a troca reanexa a sessão |
| Percepção | conflitos novos: `SLICE_ASSIGN` × `HANDOVER` do mesmo UE (indireto) e `SLICE_AMBR` × `PRB_QUOTA` ou `TX_POWER` na mesma célula (indireto); disputa de `SLICE_AMBR` entre o RANSlicer e outra xApp (direto) |
| RDL-N2 | entram nas famílias do docs/07 da Fase 2 (§8): `SLICE_AMBR` direto na família E e os pares na família B; `SLICE_ASSIGN` × `HANDOVER` numa família nova, só depois de haver conflitos reais |
| Laço | a troca de fatia fica fora da janela de 200 ms: a RDL arbitra na janela, mas a ação só é confirmada quando o núcleo responde. A histerese do Refinement cobre o tempo de reanexação. |
| Despacho | o `control_dispatcher` ganha o backend do núcleo ao lado do E2; o registro da decisão e o ACK seguem o formato da cadeia E2, marcados como `canal: núcleo` |
| KPM e fatia do UE | a fatia de cada UE vem do núcleo (SST da sessão), como fez o GT IQoS, enquanto a RAN não reportar `DRB.NetworkSlicing.SST` no KPM |

Descrição: param_ids 7 e 8 seguem os já usados (1 a 6, `src/e2/rc/control_parameter.py`); os nomes são propostas.

### 2.4 Etapas e portões

| Portão | Entrega | Critério |
| :-- | :-- | :-- |
| C0 | Perguntas ao GT IQoS respondidas (§2.6) e acesso ao código e à configuração deles | mecanismo de troca de fatia conhecido e reproduzível |
| C1 | Open5GS com duas fatias (SST 1 eMBB e SST 2 URLLC), um SMF e um UPF por fatia, na bancada do projeto (k3s, Helm) | um UE conecta em cada fatia; o tráfego passa pelo UPF certo |
| C2 | Limite por fatia aplicado e medido | vazão de cada fatia respeita o limite configurado |
| C3 | Atuador do núcleo com testes contra o núcleo real (sem backend falso; regra do projeto desde 2026-12-02) | troca de fatia e limite aplicados com ACK e motivo de recusa |
| C4 | `SLICE_ASSIGN` e `SLICE_AMBR` na RDL (parâmetros, Safety Guard, percepção, registro) | testes de unidade; conflitos detectados nos casos sintéticos |
| C5 | Malha com o RANSlicer na bancada (NORI ou srsRAN emulado) e o atuador do núcleo | o RANSlicer propõe, a RDL arbitra com a EnergySaver, o núcleo aplica, o KPM mostra o efeito |
| C6 | Testbed da UFPA | TB7 com fatia real no núcleo; tempo de troca medido |

Descrição: C1 a C5 podem ser feitos na bancada do projeto, sem depender do testbed; C6 depende do acesso à ilha do GreenRAN.

### 2.5 Riscos

| Risco | Efeito | Mitigação |
| :-- | :-- | :-- |
| Troca de fatia lenta (reanexação da sessão) | não cabe na janela de 200 ms; a disputa com o PRB da RAN muda de escala de tempo | tratar como decisão Non-RT (A1) ou com histerese longa; medir em C6 |
| UE comercial sem suporte a vários S-NSSAI | a troca não acontece | srsUE na bancada; confirmar os UEs da ilha |
| Fatia no núcleo não isola recursos de rádio | a fatia URLLC divide os PRBs com a eMBB; o atraso no ar não melhora | combinar com P3 (teto de PRB da célula) ou P2 (peso por UE); relatar como limite |
| Mecanismo do GT IQoS não documentado | retrabalho em C0 | pedir o código cedo |

### 2.6 Perguntas ao GT IQoS

1. Como a xApp troca a fatia: provisionamento da assinatura no Open5GS seguido de nova sessão, modificação da sessão existente ou outro meio? Quanto tempo leva?
2. Versões de Open5GS, srsRAN e RIC do O-RAN SC, e os arquivos de configuração das fatias.
3. Que UEs foram usados, e se aceitam mais de um S-NSSAI.
4. Se o limite por fatia foi aplicado pelo AMBR da sessão, pela QoS do PCF ou pelo UPF.
5. Se o código pode ser usado no projeto, e sob que licença.

## 3. P4: fatiamento na pilha aberta

### 3.1 Estado das pilhas

| Pilha | Fatiamento | E2 | Observação |
| :-- | :-- | :-- | :-- |
| srsRAN Project | listado no Anexo IV do testbed; S-NSSAI (SST e SD) por célula na configuração do gNB ([referência de configuração][srs-cfg]); RAN slicing nas notas da versão 24.10 ([notas][srs-rel]) | KPM e RC; no RC, só CONTROL Style 2 ([documentação][srs-pdf]). O RIC simplificado da SRS traz uma xApp de exemplo que muda a cota de PRB por fatia pelo RC CONTROL Style 2 ([oran-sc-ric][srs-ric], [simple_rc_xapp.py][srs-rc]) | a documentação de fevereiro de 2026 diz que o srsRAN Project foi descontinuado e passou ao OCUDU ([PDF][srs-pdf]): a trilha precisa confirmar onde o fatiamento e o E2 continuam |
| OAI (com FlexRIC) | por um modelo de serviço próprio do FlexRIC (controle e indicação de fatia), com a xApp `xapp_slice_moni_ctrl` ([nSxApp][nsxapp]; [OAI e FlexRIC][oai-flexric]) | sem RC CONTROL Style 2 no testbed (Anexo IV) | a RDL fala RMR com o RIC do O-RAN SC; com o FlexRIC, precisa de ponte E42 ↔ RMR ou rodar como xApp do FlexRIC |

Descrição: um trabalho externo já controlou a cota de PRB por fatia (razões mínima, máxima e dedicada) em srsRAN e em OAI com a mesma xApp ([xDevSM][xdevsm]); isso indica que a cota existe nas duas pilhas, mas não substitui a confirmação na ilha.

### 3.2 Trilha A: srsRAN (ou OCUDU) com o RIC do O-RAN SC

| Etapa | Entrega | Critério |
| :-- | :-- | :-- |
| A0 | Confirmar com o GERCOM e com a ilha qual pilha e versão vão rodar (srsRAN Project ou OCUDU) | versão e commit no perfil do testbed (TB0) |
| A1 | Duas fatias por célula na configuração do gNB e no núcleo | UEs nas duas fatias; tráfego separado |
| A2 | Cota de PRB por fatia pela xApp de exemplo da SRS | razão máxima por fatia muda a vazão medida |
| A3 | Capturar o E2 Setup e o RIC Control (tshark), para fixar Style, Action, IDs dos RAN Parameters e o leiaute | IDs no perfil do testbed; leiaute documentado |
| A4 | Estender o codec da RDL para o leiaute da pilha (hoje só o leiaute plano do NORI; doc 11) | ida e volta do codec com as mensagens capturadas em A3 |
| A5 | KPM por fatia (nomes 3GPP) na kpm-probe | vazão, PRB e atraso por fatia no KPM |
| A6 | RANSlicer, EnergySaver e RDL no testbed | TB7 com cota por fatia via E2 |

Descrição: visão geral; o detalhamento de A3, A4 e A5, que são as três peças que faltam à RDL, está em §3.2.1 a §3.2.6.

#### 3.2.1 Ponto de partida

O codec E2 que a xApp RDL e a kpm-probe usam no E2 real (`src/e2/v3/codec.py`) já codifica o E2SM-RC v03.01 com o ASN.1 compilado (`asn1tools`, ASN.1 do NORI fixado por commit e sha256) e já implementa a ação de cota de PRB por fatia. A diferença para o srsRAN está na **árvore de RAN Parameters** e no **UE do cabeçalho**:

| Item | NORI (aceito hoje) | srsRAN, pela xApp de exemplo da SRS ([e2sm_rc_module.py][srs-rcmod]) |
| :-- | :-- | :-- |
| Estilo e ação | RC CONTROL Style 2, Action 6 (Slice-level PRB quota) | o mesmo (`send_control_request_style_2_action_6`) |
| Formatos | Control Header Format 1; Control Message Format 1 | os mesmos |
| UE no cabeçalho | `gNB-UEID` nominal (a cota é por fatia; o NORI só registra o UE em log) | `gNB-DU-UEID` com o `gNB-CU-UE-F1AP-ID` do UE |
| Árvore de parâmetros | 1 = RRM Policy Ratio List, lista de estruturas com 3 = SST, 4 = Max, 5 = Min, 6 = Dedicated | 1 RRM Policy Ratio List (lista) → 2 RRM Policy Ratio Group (estrutura) → 3 RRM Policy (estrutura) → 5 RRM Policy Member List (lista) → 6 RRM Policy Member (estrutura) → 7 PLMN Identity e 8 S-NSSAI (9 SST, 10 SD); 11 Min, 12 Max e 13 Dedicated PRB Policy Ratio |
| Unidade das razões | inteiro, porcentagem | inteiro, porcentagem de 0 a 100; Max < Min é recusado pela própria xApp |
| RAN Function ID do RC | 3 | 3 (padrão da xApp de exemplo) |
| Versão do E2SM-RC | v03.01 | o gNB declara v03.00 ([tutorial do Near-RT RIC][srs-tut]); o ASN.1 da xApp não foi conferido |
| Mensagem RMR | 12040 | 12040 |

Descrição: a posição de 11 a 13 na árvore (irmãos do 5, dentro do 3) vem dos comentários e da indentação do código da SRS, não de texto explícito; o próprio código anota que o ID 4 não existe na norma. A captura (A3) é que fixa a árvore.

**Licença:** o `oran-sc-ric` da SRS é AGPL-3.0. Ele entra só como ferramenta externa de captura e de comparação; nenhum trecho é copiado para a RDL (Apache-2.0). O ASN.1 continua vindo do NORI ou da especificação O-RAN, conferido por sha256.

#### 3.2.2 Bancada da captura (A1 e A2)

Antes do testbed, na bancada do projeto (WSL, k3s, Helm), para não depender do acesso à ilha:

| Peça | Escolha | Observação |
| :-- | :-- | :-- |
| gNB | srsRAN Project (ou OCUDU) na versão que o GERCOM confirmar em A0, com ZMQ (rádio por software) | `e2: enable_du_e2: true, e2sm_kpm_enabled: true, e2sm_rc_enabled: true`; duas fatias em `cell_cfg.slicing` (SST 1 e SST 2, com `sched_cfg.min_prb_policy_ratio` e `max_prb_policy_ratio`) ([referência de configuração][srs-cfg]; [exemplo de gNB com ZMQ][srs-zmq]) |
| UEs | srsUE com ZMQ, um por fatia | os UEs pedem a sessão no S-NSSAI da sua fatia |
| Núcleo | Open5GS com os dois S-NSSAI (a mesma peça do P1, portão C1) | sem a fatia no núcleo o UE não entra na fatia 2 ([discussão #602 do srsRAN][srs-602]) |
| Near-RT RIC | a Release J que a bancada usa desde 2026-11-27 (plano escrito com a Release I); o `oran-sc-ric` da SRS (i-release) como referência se o RIC recusar o E2 Setup | a kpm-probe e a xApp RDL rodam na Release I |
| Captura | `tcpdump` na interface SCTP do E2 (porta 36421 do gNB e 36422 do E2Term) e dissecação com `tshark` | o mesmo procedimento da bancada NORI (doc 04) |

Descrição: rodar tudo por ZMQ na bancada tira o rádio do caminho; o objetivo de A1 e A2 é ter o E2 do srsRAN funcionando com duas fatias e a xApp de exemplo mudando a cota, que é a referência do que o gNB aceita.

#### 3.2.3 A3: captura e fixação do perfil

| Mensagem | O que extrair | Campo do perfil (`configs/testbed_ufpa/backends/srsran_gercom.yaml`) |
| :-- | :-- | :-- |
| E2 Setup Request: RAN Function Definition do RC | RAN Function ID, OID, versão, estilos e ações de CONTROL anunciados, lista de RAN Parameters da ação 6 (IDs, nomes, tipos) | `rc.version`, `rc.ran_function_id`, `rc.prb_quota.param_ids`, `rc.prb_quota.layout` |
| E2 Setup Request: RAN Function Definition do KPM | RAN Function ID, OID, estilos de REPORT, nomes de métricas, se aceita rótulo de fatia (`sliceID`) | `kpm.version`, `kpm.ran_function_id`, `kpm.metrics`, `kpm.slice.ue_sst` |
| RIC Control Request da xApp de exemplo | bytes do cabeçalho e da mensagem para uma entrada conhecida (PLMN, SST, SD, Min, Max, Dedicated) | arquivos de referência dos testes do codec (A4) |
| RIC Control Acknowledge ou Failure | se o gNB aplica, recusa ou ignora; causa da recusa | regras de ACK e de recusa da kpm-probe |
| KPM antes e depois do Control | efeito da cota na vazão de cada fatia | critério de A2 |

**Perguntas que a captura precisa responder:**
1. A cota vale para a fatia inteira ou só para o UE do cabeçalho? A xApp de exemplo manda o F1AP ID de um UE. Se a cota for por fatia, a RDL envia o UE nominal, como no NORI. Se for por UE, o `PRB_QUOTA` da RDL vira uma ação por UE da fatia, e a percepção precisa saber disso.
2. Como a cota do RC se combina com o `sched_cfg` estático da configuração: substitui, limita ou soma?
3. A razão dedicada (13) reserva PRBs mesmo sem tráfego? A xApp de exemplo usa 100 por padrão. A convenção da RDL (`PRB_QUOTA` = teto da eMBB) precisa de uma regra de tradução fixada aqui (§3.2.4).
4. O gNB anuncia a ação 6 no E2 Setup? Se não anunciar, a RDL não despacha (registro de capacidades em modo estrito, `src/e2/rc/capability_registry.py`).

**Saída:** os PCAPs com sha256 em `experiments/` (fora do git, como as demais evidências brutas), o perfil sem `A_CONFIRMAR` nos campos de RC e KPM e uma nota em `docs/compliance/` com a dissecação. Fecha os gates TB0 a TB4 na bancada e prepara TB5 e TB6.

#### 3.2.4 A4: extensão do codec

| Peça | Mudança | Arquivo |
| :-- | :-- | :-- |
| Leiaute | `layout` lido do perfil: `nori_flat` (atual) ou `oran_nested` (árvore 1 → 2 → 3 → 5 → 6 → 7, 8 (9, 10); 11, 12, 13) | `src/e2/v3/codec.py` (`rc_slice_quota_message`) |
| IDs | os IDs da árvore vêm de `rc.prb_quota.param_ids` do perfil, conferidos contra o E2 Setup; sem coincidência, o despacho é recusado (fail-closed) | `src/e2/v3/codec.py`, `src/e2/rc/capability_registry.py` |
| Cabeçalho | UE `gNB-DU-UEID` (F1AP ID) além do `gNB-UEID` nominal, escolhido pelo perfil; UE real só se A3 mostrar que a cota é por UE | `rc_slice_quota_header` |
| Fatia | PLMN, SST e SD de cada fatia vêm do perfil (o NORI só usa SST) | `SlicePrbQuota` |
| Tradução da convenção | `PRB_QUOTA` da RDL = teto da fatia eMBB → Max da eMBB; Min e Dedicated fixos por fatia no perfil; a fatia protegida (URLLC) recebe Min fixo. A regra fica no perfil e no registro da decisão | `src/e2/rc/mapper.py` |
| ASN.1 | se a versão anunciada pelo gNB for a v03.00, compilar o ASN.1 dessa versão com sha256 fixado (`ensure_asn1`), sem trocar o do NORI | `src/e2/v3/codec.py` |
| Decodificação | ida e volta nos dois leiautes; a kpm-probe registra o leiaute usado em cada RIC Control | `src/e2/v3/codec.py`, `deploy/helm/xapp-kpm-probe` |

**Testes:**
- arquivos de referência de A3: para a mesma entrada, o codec da RDL tem de gerar os mesmos bytes que a xApp da SRS (o APER é determinístico) e decodificar os bytes dela sem perda;
- o `tshark` disseca o RIC Control da RDL igual ao da SRS;
- o leiaute `nori_flat` continua byte a byte igual ao de hoje (as campanhas na bancada NORI não mudam);
- perfil com `A_CONFIRMAR` ou IDs divergentes do E2 Setup: despacho recusado com motivo.

**Critério:** os testes passam e, na bancada de A2, o RIC Control enviado pela kpm-probe muda a vazão da fatia como o da xApp de exemplo (TB5 e TB6).

#### 3.2.5 A5: KPM por fatia

O que o srsRAN Project declara no tutorial do Near-RT RIC ([limitações][srs-tut]): REPORT Styles 1 a 5; período de medida de no mínimo 1 s; as métricas `DRB.UEThpDl`, `DRB.UEThpUl`, `DRB.RlcPacketDropRateDl`, `DRB.PacketSuccessRateUlgNBUu`, `DRB.RlcSduTransmittedVolumeDL` e `DRB.RlcSduTransmittedVolumeUL`, mais CQI, RSRP e RSRQ "dummy". Nenhuma métrica com rótulo de fatia é citada, e o tutorial é de 2024 (pode estar desatualizado).

| Caminho | Como | Quando usar |
| :-- | :-- | :-- |
| K1: rótulo de fatia | assinar com `labelInfoList` com `sliceID` (S-NSSAI) em vez de `noLabel` (hoje a kpm-probe pede `noLabel`, `kpm_action_definition`) | se A3 mostrar o rótulo no RAN Function Definition |
| K2: KPM por UE e mapa UE → fatia | REPORT Style 4 ou 5 (o codec já decodifica o Indication Format 3, por UE) e soma por fatia na kpm-probe, com o mapa UE → S-NSSAI vindo da configuração dos UEs ou do núcleo (P1) | padrão, se K1 não existir |
| K3: medida fora do E2 | vazão e atraso por fatia no UPF de cada fatia (P1) ou na aplicação | só para validar K1 ou K2, nunca como entrada das xApps |

**Lacunas que mudam o que as xApps veem:**
- **Atraso:** nenhuma métrica de atraso está na lista. A qSlice decide pelo atraso da fatia URLLC; sem ela, a qSlice não roda no srsRAN. Saídas: pedir ou desenvolver uma métrica de atraso por DRB do 3GPP TS 28.552 (o nome exato a escolher com a equipe da pilha) como parte do P4, ou deixar a qSlice só no ns-3 (P5).
- **PRB por fatia:** sem uso de PRB por fatia, o RANSlicer e a percepção de conflito implícito de `PRB_QUOTA` (nível 3 da governança) ficam sem a medida que usam no NORI (`sst1_prb_share_pct`).
- **Período:** com 1 s de período mínimo, a RDL recebe KPM a cada 1 s, e não a cada 200 ms como no ns-3; a janela de decisão continua de 200 ms, mas as xApps decidem sobre medidas de 1 s. Isso entra no relato.

**Critério:** vazão por fatia no KPM coerente (±10 %) com a medida no UPF ou na aplicação (K3), nas duas fatias, com a cota mudando.

#### 3.2.6 A6: integração e TB7

1. A kpm-probe e a xApp RDL com o perfil `srsran_gercom` completo; RANSlicer-GreenRAN e EnergySaver-GreenRAN como proponentes (papéis `ranslicer` e `energysaver` em `src/main.py`).
2. Cenário com as duas fatias e a EnergySaver propondo teto de PRB (no testbed ela não tem canal de potência, varredura §5): conflito direto de `PRB_QUOTA` na mesma fatia, arbitrado pela RDL.
3. Cadeia completa registrada como na bancada NORI: E2 Setup, subscrição, KPM_t0, decisão, RIC Control, ACK e KPM_t1 com o efeito por fatia (`scripts/closed_loop/verificar_cadeia.py`).
4. Primeiro na bancada (srsRAN por ZMQ), depois na ilha do GreenRAN, com o mesmo perfil e só os endereços trocados.

**Responsabilidades:**

| Parte | RDL (este projeto) | GERCOM, ilha e grupo do GreenRAN |
| :-- | :-- | :-- |
| A0 versão da pilha | perguntar e registrar no perfil | responder |
| A1 e A2 bancada com srsRAN | montar na bancada do projeto | conferir a configuração |
| A3 captura | capturar, dissecar e preencher o perfil | confirmar o que difere na ilha |
| A4 codec | implementar e testar | — |
| A5 KPM por fatia | K2 na kpm-probe | K1 e a métrica de atraso na pilha (desenvolvimento do P4) |
| A6 TB7 | executar e registrar | acesso à ilha e operação do rádio |

### 3.3 Trilha B: OAI com FlexRIC

| Etapa | Entrega | Critério |
| :-- | :-- | :-- |
| B0 | Confirmar com o LACIS o ramo do OAI e do FlexRIC com fatiamento | versão e commit no perfil |
| B1 | Fatias e `xapp_slice_moni_ctrl` funcionando | cota por fatia muda a vazão |
| B2 | Ponte E42 ↔ RMR (a mesma que o xSlice e o Energy Saving originais precisam; doc 12) ou a RDL como xApp do FlexRIC | proposta da RDL vira controle de fatia do FlexRIC |
| B3 | Codec do modelo de serviço de fatia do FlexRIC | ida e volta com mensagens capturadas |
| B4 | TB7 na ilha do OAI | arbitragem com cota por fatia |

Descrição: a trilha A é mais curta para a RDL (RMR e RC padrão); a trilha B serve se a ilha do GreenRAN usar OAI.

### 3.4 Riscos

| Risco | Efeito | Mitigação |
| :-- | :-- | :-- |
| srsRAN Project descontinuado (passagem ao OCUDU) | versões novas podem mudar o E2 e o fatiamento | fixar versão e commit no perfil; acompanhar o OCUDU |
| Leiaute do RC diferente do NORI | o codec recusa ou codifica errado | A3 e A4 antes de qualquer campanha |
| Fatiamento do OAI fora do E2SM-RC | a RDL não entra sem ponte | trilha B só se a ilha usar OAI |
| Desenvolvimento na pilha fora do escopo da RDL | prazo depende do grupo e da ASSE | a RDL entrega o codec, a kpm-probe e os testes; a pilha fica com o grupo |

## 4. Ordem proposta

1. **Agora:** P3 no testbed e P5 nos artigos (não mudam).
2. **P1, em paralelo:** C0 com o GT IQoS; C1 a C5 na bancada do projeto; C6 quando a ilha da UFPA estiver disponível.
3. **P4, trilha A:** A0 a A3 assim que o GERCOM ou a ilha confirmarem a pilha (são capturas e configuração); A4 a A6 depois, como entregável do grupo com a RDL.
4. **P4, trilha B:** só se a ilha do GreenRAN usar OAI.

Descrição: o P1 dá fatia real primeiro; o P4 traz a cota por fatia na RAN, que é o mesmo parâmetro dos cenários do ns-3, e por isso é o que torna comparáveis os números do testbed e da simulação.

## 5. O que muda na evidência

- Com o P1, o testbed mede a arbitragem com fatia no núcleo; o ns-3 continua medindo a cota de PRB na RAN. Os artigos dizem qual é qual (P5).
- Com o P4 na trilha A, o testbed passa a medir o mesmo parâmetro do ns-3 (`PRB_QUOTA`), mas por fatia, enquanto o ns-3 aplica a cota como teto de RBGs da célula (`simulations/ns3/rdl-nr-common.h`). A diferença de semântica entra no relato.
- Nenhum resultado do P1 ou do P4 entra em campanha antes de o perfil do testbed fechar os campos `A_CONFIRMAR` correspondentes.

## 6. Em aberto

- O que exatamente falta na ilha do GreenRAN: várias fatias no gNB, a cota por fatia do RC ou o KPM por fatia (varredura, §7).
- Qual pilha a ilha vai rodar, e em que versão.
- Se o núcleo da ilha aceita mais de um S-NSSAI com QoS próprio.
- As respostas do GT IQoS (§2.6).

## Fontes

- [Varredura dos testbeds do OpenRAN@Brasil](compliance/VARREDURA_TESTBEDS_OPENRAN_BRASIL.md) (Anexo IV, GT IQoS, xDevSM).
- Exemplos de configuração do Open5GS com seleção de SMF e UPF pelo S-NSSAI: [com srsRAN][s5ui-srsran] e [com UERANSIM][s5ui-snssai].
- srsRAN Project: [referência de configuração][srs-cfg], [notas de versão][srs-rel] e [documentação em PDF][srs-pdf] (E2 só com KPM e RC CONTROL Style 2; descontinuação e passagem ao OCUDU).
- RIC simplificado da SRS: [oran-sc-ric][srs-ric] e a [xApp de exemplo de cota por fatia][srs-rc].
- Detalhes da trilha A: [biblioteca E2SM-RC da SRS][srs-rcmod] (IDs da ação 6), [tutorial do Near-RT RIC do srsRAN][srs-tut] (versões, métricas KPM e limitações), [configuração do gNB com ZMQ][srs-zmq] e [discussão sobre várias fatias][srs-602].
- OAI e FlexRIC: [nSxApp (arXiv 2507.11499)][nsxapp] e [README de integração][oai-flexric].
- [xDevSM (arXiv 2602.03821)][xdevsm]: cota de PRB por fatia controlada em srsRAN e OAI pela mesma xApp.

[s5ui-srsran]: https://www.github.com/s5uishida/open5gs_5gc_srsran_sample_config
[s5ui-snssai]: https://github.com/s5uishida/open5gs_5gc_ueransim_snssai_upf_sample_config
[srs-cfg]: https://docs.srsran.com/projects/project/en/latest/user_manuals/source/config_ref.html
[srs-rel]: https://docs.srsran.com/projects/project/en/latest/general/source/5_release_notes.html
[srs-pdf]: https://docs.srsran.com/_/downloads/project/en/latest/pdf/
[srs-ric]: https://github.com/srsran/oran-sc-ric
[srs-rc]: https://github.com/srsran/oran-sc-ric/blob/main/xApps/python/simple_rc_xapp.py
[nsxapp]: https://web3.arxiv.org/pdf/2507.11499
[oai-flexric]: https://projetos.imd.ufrn.br/reginalab/sdran-openairinterface/-/blame/158dfd5f8cf0943ef34ef06a052d8077dda7f1b6/openairinterface5g/flexric_bkp/README.md
[xdevsm]: https://arxiv.org/pdf/2602.03821
[srs-rcmod]: https://github.com/srsran/oran-sc-ric/blob/main/xApps/python/lib/e2sm_rc_module.py
[srs-tut]: https://docs.srsran.com/projects/project/en/latest/tutorials/source/near-rt-ric/source/index.html
[srs-zmq]: https://github.com/srsran/oran-sc-ric/blob/main/e2-agents/srsRAN/gnb_zmq.yaml
[srs-602]: https://github.com/srsran/srsRAN_Project/discussions/602
