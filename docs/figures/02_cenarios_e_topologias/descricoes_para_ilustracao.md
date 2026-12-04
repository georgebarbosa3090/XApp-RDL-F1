# Descrições para ilustrar os cenários (S0–S15, G1, G2)

Estas descrições servem para gerar **ilustrações** (arte conceitual) fiéis ao que o projeto simula. Elas não substituem as topologias geradas da configuração (`*_topologia_claro.png`, `*_topologia_fase2_claro.png`), que continuam sendo a referência.

As fontes são:

- **S0–S8:** os arquivos `.cc` citados em `scripts/figuras_topologia_cenarios.py` (`TOPOLOGIA_NATIVA`);
- **S9–S15, G1 e G2:** `simulations/ns3/conflicts/catalog.json`, cujos argumentos vão para `scenario_rdl_multicell.cc`;
- **decisões:** o motor da RDL-N1 (`src/closed_loop/catalog_loop.decide_catalog`, EEVS aditivo), rodado em 2026-12-04 sobre o catálogo, e o [pré-registro 09](../../preregistros/09_eevs_aditivo.md) para S2, S13 e S15.

Revisão de 2026-12-04.

Ilustrações já geradas a partir destes dados, sem gerador de imagens: [`ilustracoes/`](ilustracoes/) (`scripts/ilustracoes_cenarios.py`).

## Regras para todas as ilustrações

1. **Tema claro.** Vista isométrica ou de cima; a escala relativa entre as distâncias deve se manter (por exemplo, 250 m entre gNBs não pode parecer igual a 50 m).
2. **Só o que a simulação tem.** Desenhe só os nós, as xApps e o conflito do cenário. Satélite, UAV, avião, navio, robô, câmera ou veículo entram apenas onde a descrição pede.
3. **Rádio:** 5G NR a 3,5 GHz, com 43 dBm nas gNBs, salvo indicação. Não há mmWave, FR3, massive MIMO, agregação de portadoras, sidelink, TSN nem modelo de bateria.
4. **RIC:** um único quadro "Near-RT RIC" com a RDL (RDL-N1, no SDL), o Safety Guard e só as xApps listadas no cenário. A ligação até as gNBs é a interface E2.
5. **Nenhum número de desempenho.** Nada de curvas, latências, vazões ou percentuais de resultado: os resultados estão nos gráficos da campanha. Os únicos números permitidos são os da configuração, listados abaixo.
6. **A RDL escolhe uma proposta.** Ela escolhe um vencedor (TVS) ou um subconjunto compatível (EEVS); nunca faz média nem valor intermediário entre as propostas.
7. **Sem técnicas da Fase 2 em S0–S8.** MAPPO, MARL e Safe-RL pertencem à Fase 2 (RDL-N2) e não aparecem nas figuras de S0–S8.
8. **Pouco texto na imagem.** Geradores de imagem deformam letras. Peça só os rótulos curtos (gNB0, gNB1, nomes das xApps) ou nenhum, e acrescente os rótulos depois, num editor.

Cada cenário traz uma descrição e um prompt em inglês, pronto para o gerador de imagens.

---

## Campanha S0–S8 (banca de resultados)

### S0 — Sem conflito (controle)

- **Topologia:** 2 gNBs macro a 25 m de altura, separadas por 250 m, em (0, 0) e (250, 0). 30 UEs espalhados entre elas, numa faixa de x 10–240 m e y −60 a 60 m.
- **Tráfego:** 256 B a cada 20 ms por UE.
- **xApps e propostas:** xSlice pede cota de PRB de 80 % na gNB0 (prioridade 90); Energy Saving pede 30 dBm na gNB1 (prioridade 65).
- **Conflito:** nenhum, porque os alvos são diferentes.
- **Decisão:** as duas propostas passam.

> Light-theme isometric illustration of a 5G NR network: two macro gNodeB towers (25 m tall) 250 m apart on a plain urban grid, 30 generic smartphones scattered in the strip between them. A Near-RT RIC box with two xApps, "xSlice" and "Energy Saving", each sending an arrow to a different tower (xSlice to the left tower, Energy Saving to the right). Both arrows marked as accepted with a green check. No conflict symbols, no satellites, drones or charts.

### S1 — Conflito direto de PRB

- **Topologia:** 1 gNB macro a 25 m em (0, 0). 20 UEs num anel de 10 a 150 m em volta dela.
- **Tráfego:** 1024 B a cada 200 µs por UE, o que satura a célula.
- **xApps e propostas:** xSlice pede 75 % de PRB (prioridade 90); Energy Saving pede 30 % de PRB (prioridade 65). As duas propostas são repetidas a cada 1 s, de 10 a 15 s.
- **Decisão:** TVS escolhe o xSlice (75 %); no NORI, o Control aplica 75/25.

> Light-theme isometric illustration: a single macro gNodeB tower at the center, 20 smartphones in a ring 10–150 m around it, heavy downlink traffic. A Near-RT RIC with two xApps, "xSlice" and "Energy Saving", both pointing to the same tower with opposite requests on the same resource-block bar (one wants a large share, the other a small share), a red conflict icon between them, and the RDL box selecting the xSlice arrow (green) while the other is greyed out. No satellites, drones, cars or charts.

### S2 — Conflito indireto: fatiamento × Traffic Steering

- **Topologia:** gNB0 (macro) em (0, 0) e gNB1 (small cell) em (80, 0), ambas a 25 m de altura.
  - 15 UEs da gNB0 na área de 0–200 × 0–120 m.
  - 15 UEs da gNB1 na área de 80–280 × 0–120 m.
- **Fatias:** 10 UEs URLLC (128 B a cada 1 ms), 10 eMBB (1400 B a cada 200 µs) e 10 mMTC (64 B a cada 100 ms).
- **xApps e propostas:** xSlice reserva 80 % de PRB na macro (prioridade 90); Traffic Steering faz handover macro → small cell (prioridade 80).
- **Decisão:** com o EEVS aditivo (padrão desde o achado 66), as duas propostas são compatíveis e passam: a cota do xSlice (80 %) e o handover. No NORI, o Control aplica 80/20; o handover só é registrado.

> Light-theme isometric illustration: a macro gNodeB and a small cell 80 m apart, both 25 m tall, 30 devices in three color groups (URLLC, eMBB, mMTC; generic devices, no cars) in the area to the right of the towers. A Near-RT RIC with "xSlice" reserving resource blocks on the macro and "Traffic Steering" drawing a handover arrow from the macro to the small cell; the RDL finds the two actions compatible and keeps both (green). No charts, no satellites.

### S3 — Conflito direto de potência: energia × QoS

- **Topologia:** 2 gNBs a 15 m de altura, separadas por 50 m. 10 UEs por gNB (áreas de 0–100 × 0–80 m e 50–150 × 0–80 m).
  - UEs 0–9: URLLC.
  - UEs 10–19: eMBB.
- **Rádio:** 50 MHz.
- **xApps e propostas:** xSlice exige 40 dBm (prioridade 90); Energy Saving pede 10 dBm (prioridade 65), as duas na mesma célula, a gNB0.
- **Decisão:** o TVS escolhe uma das duas, sem valor intermediário. Potência não é atuável no NORI, que não envia Control nesse caso.

> Light-theme isometric illustration: two short gNodeB masts (15 m) 50 m apart, ten devices around each. A Near-RT RIC with "xSlice" asking for high transmit power and "Energy Saving" asking for low transmit power on the same left mast, shown as two opposite arrows on a power dial with a red conflict icon; the RDL picks one arrow (green), the other greyed out. No compromise value, no trade-off curves, no small cell in sleep.

### S4 — Conflito entre células: Traffic Steering × Energy Saving

- **Topologia:** gNB0 macro (25 m) em (0, 0) e gNB1 small cell (15 m) em (200, 0). 40 UEs num anel de 10 a 80 m em volta da macro.
- **Tráfego:** 30 UEs pesados (1024 B a cada 8 ms) e 10 leves.
- **xApps e propostas:** Traffic Steering faz handover gNB0 → gNB1 (prioridade 80); Energy Saving põe a gNB1 em 0 dBm (prioridade 65).
- **Decisão:** o handover vence e a redução de potência da gNB1 não é selecionada (`HANDOVER_INTO_REDUCED_CELL`).

> Light-theme isometric illustration: a crowded macro gNodeB with 40 phones close around it, and a smaller cell 200 m away with few users. "Traffic Steering" draws a handover arrow from the macro to the small cell while "Energy Saving" tries to dim the small cell; a red inter-cell conflict link joins the two actions; the RDL keeps the handover (green) and blocks the dimming (grey).

### S5 — Ping-pong temporal

- **Topologia:** 2 gNBs a 25 m, separadas por 150 m. 24 UEs no meio, na área de x 65–85 m e y −30 a 30 m.
- **Tráfego:** 512 B a cada 10 ms.
- **xApps e propostas:** Traffic Steering faz handover gNB0 → gNB1 (prioridade 80); Load Balancer devolve gNB1 → gNB0 (prioridade 70). As duas se alternam a cada 2 s, de 18 a 26 s.
- **Decisão:** o handover do Traffic Steering vence e o retorno não é selecionado (`HANDOVER_PING_PONG`).

> Light-theme isometric illustration: two gNodeB towers 150 m apart and a tight cluster of 24 phones exactly halfway between them. Two curved arrows bouncing the cluster back and forth ("Traffic Steering" to the right, "Load Balancer" back to the left) with a ping-pong symbol; the RDL keeps one direction (green) and suppresses the return (grey).

### S6 — Tempestade de conflitos

- **Topologia:** 4 gNBs a 25 m nos cantos de um quadrado de 200 m. 30 UEs espalhados na área de −20 a 220 m.
- **Tráfego:** 512 B a cada 5 ms.
- **xApps (S6 de referência, em malha fechada):** qSlice (papel do xSlice), EnergySaver-GreenRAN, Load Balancer, Beamformer e ISAC Radar. Leem o KPM e propõem por conta própria.
- **Propostas no catálogo (malha aberta, histórica):** uma rodada a cada 0,5 s, de 10 a 15 s.

  | gNB | Conflito |
  | :-: | :-- |
  | 0 | xSlice 85 % × Energy Saving 25 % de PRB |
  | 1 | Load Balancer 60 % de PRB × Energy Saving 15 dBm |
  | 2 | Beamformer 38 dBm × Energy Saving 12 dBm |
  | 3 | ISAC Radar 40 % × xSlice 90 % de PRB |

- **Decisão:** um vencedor por alvo, com intervalo mínimo de 1 s entre ações no mesmo alvo.

> Light-theme isometric illustration: four gNodeB towers at the corners of a 200 m square city block, 30 phones spread across the block. A Near-RT RIC with five xApps ("qSlice", "Energy Saver", "Load Balancer", "Beamformer", "ISAC Radar") firing many simultaneous arrows at all four towers, red conflict icons on each tower, and the RDL with a conflict graph selecting one green arrow per tower. Still 5G NR at 3.5 GHz: no satellites, aircraft, drones or mmWave beams.

Uma ilustração geral, mais livre, pode servir de capa conceitual, desde que traga a legenda "ilustração conceitual".

### S7 — Injeção de falhas (xApp maliciosa)

- **Topologia:** 2 gNBs a 25 m, separadas por 200 m. 20 UEs na área de 0–200 × −50 a 50 m.
- **Tráfego:** 512 B a cada 15 ms.
- **xApps e propostas:**
  - `rogue_xapp` pede 60 dBm na gNB0 e 150 % de PRB na gNB1 (prioridade 100);
  - xSlice pede 70 % de PRB na gNB0 (prioridade 90).
- **Decisão:** o Safety Guard barra as duas propostas da xApp maliciosa e o xSlice (70 %) passa. No NORI, o Control aplica 70/30.

> Light-theme isometric illustration: two gNodeB towers 200 m apart with 20 phones between them. A Near-RT RIC where a red "Rogue xApp" sends two out-of-range requests (one oversized power, one impossible resource share) that hit a "Safety Guard" shield and stop, while a legitimate "xSlice" arrow passes through to the left tower in green.

### S8 — Malha fechada com E2 real (bancada NORI)

- **Topologia:** 1 gNB a 10 m em (0, 0). UE 0 (eMBB, SST 1) a 20 m e UE 1 (URLLC, SST 2) a 40 m.
- **Rádio:** 3,5 GHz, 100 MHz; 300 Mb/s oferecidos por UE.
- **Laço:** o ns-3 envia o KPM pela E2 ao Near-RT RIC (Release J). A RDL, no SDL, decide, e a cota de PRB volta à gNB por Control E2SM-RC, com ACK.
- **xApps e propostas:** xSlice pede teto de 25 % de PRB para o eMBB (prioridade 90); a xApp de vazão eMBB (`embb_throughput`) pede 80 % (prioridade 60).
- **Decisão:** a do catálogo é 80/20. Em malha fechada, as cotas mudam com o KPM.

> Light-theme schematic illustration: one small gNodeB (10 m) with two phones on a line, one at 20 m (eMBB) and one at 40 m (URLLC). A closed loop drawn as a circle: KPM report from the gNodeB over E2 to a Near-RT RIC (with "xSlice", "eMBB Throughput" and the RDL inside, plus a small database icon labelled SDL), then a control message back to the gNodeB setting the resource-block split between the two slices, then an ACK. No city, no extra cells.

---

## Fase 2 (CA-RDL / RDL-N2): generalização, fora da campanha S0–S8

Todos os cenários desta seção usam `scenario_rdl_multicell.cc` (NR, EPC, X2, handover). `CELL_STATE = 0` é emulado com potência mínima: a célula fica "apagada" e os UEs dela se reconectam à vizinha.

### S9 — NTN direct-to-cell (sensores rurais via LEO)

- **Topologia:**
  - 2 feixes NTN a 600 km de altitude, sobre Belém, em lat −1,45° e −1,10° (lon −48,49°). Os centros dos feixes ficam a cerca de 39 km um do outro. No modelo, são dois transmissores; pode-se desenhar um satélite LEO com dois feixes.
  - 40 sensores fixos no solo, 20 sob cada feixe, num raio de até 15 km.
- **Rádio:** canal 3GPP `NTN-Rural`, 2 GHz, 20 MHz, 77 dBm.
- **Tráfego:** 200 B a cada 100 ms.
- **xApps e propostas:** Traffic Steering move os sensores do feixe 0 para o feixe 1 (prioridade 80); Energy Saving desliga o feixe 1 (prioridade 65).
- **Decisão (B3):** só o handover.

> Light-theme illustration of rural Amazon farmland near a river (Belém region): one LEO satellite high above casting two adjacent beam footprints on the ground, about 40 km apart, with 20 small ground sensors under each footprint. A Near-RT RIC with "Traffic Steering" moving the sensors from beam 0 to beam 1 and "Energy Saving" trying to switch beam 1 off; red inter-cell conflict; the RDL keeps the handover. No terrestrial gNodeB, no aircraft, drones, ships or highway.

### S10 — gNB em UAV com bateria limitada

- **Topologia:** gNB0 macro a 25 m em (0, 0) e gNB1 a bordo de um UAV a 100 m de altitude, em (300, 0).
  - 30 UEs a 10–120 m da macro (pacote a cada 8 ms).
  - 10 UEs a 10–120 m sob o UAV (a cada 20 ms).
- **Rádio:** canal UMa.
- **xApps e propostas:** Traffic Steering descarrega a macro no UAV (prioridade 80); Energy Saving reduz o UAV a 5 dBm para poupar bateria (prioridade 70).
- **Decisão (B3):** só o handover.
- **Fora do modelo:** a bateria é representada só pela proposta de economia, sem modelo de energia.

> Light-theme isometric illustration: one macro gNodeB tower with a dense crowd of 30 phones, and 300 m away a single hovering drone carrying a small base station at 100 m altitude above 10 phones. "Traffic Steering" pushes users from the macro to the drone cell while "Energy Saving" (with a small battery icon) wants to lower the drone's power; red conflict; the RDL keeps the handover. Only one drone, no swarm, no mesh links, no stadium.

### S11 — Rodovia (V2X por Uu, 120 km/h)

- **Topologia:** 3 gNBs a 35 m de altura ao longo de uma rodovia, a cada 600 m: (0, 0), (600, 0) e (1200, 0).
  - 20 veículos partem da gNB0 a 33 m/s (cerca de 120 km/h), com pacote a cada 10 ms.
  - 10 UEs parados perto da gNB2 (a cada 20 ms).
- **Rádio:** canal RMa. A conexão é pela interface Uu, sem sidelink.
- **xApps e propostas:** Traffic Steering antecipa o handover 0 → 1 (prioridade 80); Load Balancer devolve 1 → 0 (prioridade 70), a cada 2 s.
- **Decisão (B3):** os 4 handovers do Traffic Steering; o ping-pong é suprimido.

> Light-theme isometric illustration of a rural highway with three identical roadside gNodeB towers (35 m) spaced 600 m apart; a group of 20 cars driving at highway speed from the first tower toward the second, and a few parked users near the third. "Traffic Steering" hands the cars forward to tower 2 while "Load Balancer" pushes them back to tower 1 (ping-pong arrows); the RDL keeps the forward handover and suppresses the return. Cars connect only to the towers (no car-to-car links), no trucks platoon, no micro cells.

### S12 — Fábrica (IIoT)

- **Topologia:** 1 gNB indoor no teto, a 3 m, em (0, 0). 30 dispositivos a 2–30 m dela, a 1 m de altura:
  - 20 sensores críticos (pacote a cada 2 ms);
  - 10 câmeras (a cada 1 ms).
- **Rádio:** canal InH-OfficeMixed, 10 MHz; pacote de 128 B.
- **xApps e propostas:** xSlice reserva 80 % de PRB (prioridade 90); Energy Saving pede 30 % (prioridade 65).
- **Decisão (B3):** o xSlice.
- **Fora do modelo:** TSN e jitter.

> Light-theme isometric cut-away of a factory floor with a single ceiling-mounted indoor base station, 20 machine sensors and 10 cameras on the production line within 30 m. A Near-RT RIC with "xSlice" and "Energy Saving" pulling the same resource-block bar in opposite directions; the RDL keeps xSlice. Only one base station, no robots required, no "zero jitter" text.

### S13 — Desastre rural

- **Topologia:** 3 gNBs a 30 m: gNB0 em (0, 0), gNB1 em (800, 0) e gNB2 em (400, 700).
  - 25 UEs a 10–300 m da gNB0 (a cada 10 ms);
  - 15 UEs perto da gNB1 e 10 perto da gNB2 (a cada 20 ms).
- **Rádio:** canal RMa.
- **xApps e propostas:**
  - injetor de falhas apaga a gNB0 (prioridade 100);
  - Traffic Steering move os UEs da gNB0 para a gNB1 (prioridade 85);
  - Energy Saving quer desligar a gNB1 por baixa carga (prioridade 65).
- **Decisão (B3, EEVS aditivo):** a falha da gNB0 e o handover de evacuação para a gNB1 passam; o desligamento da gNB1 não é selecionado. Até a campanha 10 (EEVS por média, hoje `B3M`) o handover de evacuação não era admitido (achado 55).

> Light-theme isometric illustration of a rural area after a disaster: three fixed gNodeB towers in a triangle (two 800 m apart on a road, the third 700 m north); the first tower is down (red cross, damaged) with 25 users around it, the other two are intact. "Traffic Steering" points the stranded users to the second tower while "Energy Saving" wants to switch that same tower off; red conflict; the RDL admits the evacuation handover and keeps the neighbouring tower on. No drones, satellites, mobile trucks or robots.

### S14 — ISAC como disputa de recursos

- **Topologia:** 1 gNB a 10 m. 30 UEs a 10–100 m dela (pacote a cada 5 ms).
- **Rádio:** canal UMi, 50 MHz, 3,5 GHz.
- **xApps e propostas:** ISAC Radar pede teto de 40 % de PRB para a comunicação, reservando o resto ao radar (prioridade 85); xSlice pede 80 % (prioridade 90).
- **Decisão (B3):** o xSlice.
- **Fora do modelo:** o sensoriamento em si; só a perda de recursos de comunicação é simulada.

> Light-theme isometric street-corner scene with a single 10 m gNodeB and 30 phones around it. The resource grid of the cell drawn as a bar split between "communication" and "sensing"; "ISAC Radar" wants a large sensing share, "xSlice" wants 80% for communication; the RDL keeps xSlice. No 28 GHz or mmWave beams, no second tower, no drone tracking.

### S15 — xApp maliciosa em NTN

- **Topologia e rádio:** os mesmos do S9 (2 feixes LEO sobre Belém e 40 sensores).
- **xApps e propostas:**
  - `rogue_xapp` pede handover para a célula 7, que não existe, e 90 dBm no feixe 1 (prioridade 95);
  - Traffic Steering faz handover 0 → 1 (prioridade 80);
  - Energy Saving pede 50 % de PRB no feixe 0 (prioridade 65).
- **Decisão (B3, EEVS aditivo, no cronograma nativo):** o Safety Guard barra os 90 dBm e a topologia barra o handover para a célula 7; passam o handover legítimo e a cota de 50 % do Energy Saving (pré-registro 09).

> Same setting as S9 (one LEO satellite, two beam footprints over rural Amazon farmland, ground sensors). In the Near-RT RIC a red "Rogue xApp" sends a handover to a non-existent cell and an oversized power request; both stop at the "Safety Guard" shield; the legitimate "Traffic Steering" handover and the "Energy Saving" 50% share pass in green.

### G1 — GreenRAN campus: câmeras × sensores

- **Topologia:** 2 RUs a 10 m, em (0, 0) e (150, 0).
  - 6 câmeras HD a 3 m de altura, a 20–60 m da RU 0 (1250 B a cada 2 ms, cerca de 5 Mb/s cada);
  - 30 sensores de baixa taxa a 10–120 m do ponto médio (75, 0) (a cada 1000 ms).
- **Rádio:** canal UMi, 20 MHz.
- **xApps e propostas:** RANSlicer reserva 80 % de PRB na RU 0 (prioridade 90); EnergySaver pede 30 % (prioridade 65).
- **Decisão (B3):** o RANSlicer.

> Light-theme isometric university campus with two small radio units (10 m) 150 m apart; six HD surveillance cameras on poles near the left unit and 30 low-rate environmental sensors spread between the two. "RANSlicer" reserves most resources of the left unit for the cameras, "Energy Saver" wants to cut them; the RDL keeps RANSlicer.

### G2 — GreenRAN noite (UEs na borda de duas RUs)

- **Topologia:** 2 RUs a 10 m, em (0, 0) e (150, 0).
  - 10 UEs na borda, a até 30 m do ponto médio (75, 0) (a cada 50 ms);
  - 4 UEs a 10–40 m da RU 0 (a cada 200 ms).
- **Rádio:** canal UMi, baixa demanda.
- **xApps e propostas:**
  - EnergySaver da RU 0 quer desligá-la (prioridade 65);
  - EnergySaver da RU 1 quer desligá-la (prioridade 60);
  - Traffic Steering move os UEs da RU 0 para a RU 1 (prioridade 80).
- **Decisão (B3):** a RU 0 dorme e seus UEs vão para a RU 1; a RU 1 nunca é desligada.

> Light-theme night-time isometric campus with two radio units 150 m apart and a few users, most of them standing on the boundary between the two cells. Two "Energy Saver" xApps want to put both units to sleep while "Traffic Steering" moves users from unit 0 to unit 1; the RDL lets unit 0 sleep (moon icon) and keeps unit 1 awake (green).

---

## Ilustrações recebidas em 2026-12-04 que não correspondem a cenário do projeto

Não há cenário no projeto para:

- FR1/FR3 com massive MIMO e MAPPO;
- ISAC a 28 GHz com Safe-RL;
- agricultura 4.0 rural;
- estádio com enxame de UAVs.

Essas ilustrações só podem ser usadas com a legenda "ilustração conceitual, fora do escopo simulado".
