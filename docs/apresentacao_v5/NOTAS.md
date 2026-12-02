# Notas para a apresentação v5 e o relatório da campanha S0–S8 com SDL

Pedidos do autor (2026-12-02), na ordem em que vieram. Tudo aqui entra na v5 e no relatório.

## Escopo

- Só os cenários **S0–S8**. Nada de G1, G2, S9–S15 (sai, por exemplo, o slide 26 da v4).
- Remover dados desnecessários (receitas de instalação dos slides 34–38 da v4 e o que não for resultado de S0–S8).
- Prioridade à **malha fechada** para validar a cadeia E2.

## Didática

- Fórmulas (TVS, EEVS) com: a ideia em uma frase; a fórmula com legenda de cada símbolo; de onde vem cada nota;
  um exemplo resolvido com uma decisão real da campanha, com os pesos padrão e com os da política A1; o que cada
  termo favorece ou pune, em linguagem de operador.
- Pesos confirmados no código (`src/core/reasoning.py`): TVS 0,40 SLA + 0,25 vazão + 0,15 energia + 0,10 estabilidade
  + 0,10 prioridade; EEVS 0,45 Q + 0,20 E + 0,15 J − 0,35 V. A política A1 20001 troca SLA/QoS e energia
  (`src/rdl_xapp.py`: `sla_weight` → `w_sla` e `w_qos_ind`; `energy_weight` → `w_energy` e `w_energy_ind`).

## Gráficos (melhorar e acrescentar, com insights da campanha)

Cadeia E2 por cenário; funil propostas → conflitos → Controls → ACKs; vazão por fatia antes/depois do Control;
latência do ACK; notas do TVS por perfil de política; chaves da RDL no DBaaS ao longo da campanha; atraso da
simulação em relação ao tempo real. Paleta validada do guia de visualização, um eixo por gráfico, rótulos diretos.

## Políticas A1 (slide sucinto + seção no relatório)

Ativas no A1 Mediator às 14:10 (`experiments/campanha_sdl_20261202/estado_antes/a1_politicas.json`):

| Tipo | Instância (publicada por) | Valores | O que faz |
| :-- | :-- | :-- | :-- |
| 20000 Governança da RDL | `rdl-governance` (rApp de governança) | `xapp_modes: []`, `xapp_priority_caps: []` | modo restrito por xApp e teto de prioridade; vazia, sem efeito |
| 20001 Pesos da RDL | `greenran-rdl` (rApp GreenRAN) | SLA 0,6; energia 0,1; `allow_neighbor_sleep` false; `low_power_threshold_dbm` 10 | perfil diurno; à noite (22–6 h) SLA 0,35 e energia 0,45 |
| 20002 Modelo da RDL-N2 | nenhuma | — | sem instância |
| 21000 Intenção do RANSlicer | `greenran-ranslicer` (rApp GreenRAN) | eMBB ≥ 30 Mb/s e ≤ 100 ms; margem 15 %; piso mMTC 10 %; política aprendida desligada | teto de PRB da eMBB; o piso mMTC limita o teto a 90 % (o 90 % da S8 9402) |
| 21001 EnergySaver | `greenran-energysaver` (rApp GreenRAN) | dorme < 15 % de carga entre 22 e 6 h; acorda > 60 %; mínimo 1 célula; potência reduzida 30 dBm | quando e quanto a EnergySaver propõe |
| 20008 Limiar do TS | `ts-limiar` (TS original) | 5 % | handover só se a vazão prevista na vizinha superar a atual em mais de 5 % |

TVS do S8 (xSlice 25 %, prioridade 90 × eMBB 80 %, prioridade 60), calculado com o código da bancada:

| Pesos | xSlice | eMBB | Vencedor |
| :-- | :-- | :-- | :-- |
| Padrão, sem A1 | 0,7075 | 0,7200 | eMBB (URLLC cortada) |
| A1 diurna (ativa) | 0,8358 | 0,8467 | eMBB (URLLC cortada) |
| A1 diurna + `urllc_priority_boost` 50 | 0,8458 | 0,8467 | eMBB |
| A1 "SLA em risco" (0,75 / 0,10) | 0,9633 | 0,9592 | xSlice (URLLC protegida) |
| A1 noturna (0,35 / 0,45) | 0,9150 | 0,8225 | xSlice (URLLC protegida) |

- A política diurna não protege a URLLC (a eMBB vence por 0,011).
- `urllc_priority_boost` é inócuo aqui: a nota de prioridade tem teto 1,0, então prioridade 90 ganha no máximo +0,01.
- Protegem a URLLC: o modo "SLA em risco" do rApp e, por efeito colateral, o perfil noturno (peso de energia
  favorece o teto menor).
- O modo "SLA em risco" exige o rApp vivo. No modo `catalog` os rApps caem (o `/governance` e o `/kg` da kpm-probe
  respondem 503 porque o decisor persistente só existe no modo `xapps`), e as políticas ficam congeladas no perfil diurno.
- 21000: só age no modo `xapps` (S8 9402: 90/10; 9403: 55/45 sem mudança de vazão). 21001: campanha de dia, sem
  proposta de energia. 20008: NORI com um gNB, sem handover. 20000: vazia.
- Pendente: refazer todas as decisões da campanha com pesos padrão e com os da A1; onde o vencedor mudar, medir
  a diferença na RAN e nos UEs.

## Modos de execução no NORI (explicar na v5 e no relatório)

No NORI, o "cenário" (S0 a S8) não muda a rede simulada. O programa do NORI é sempre o mesmo: 1 gNB, 2 UEs e cota
de PRB como único controle. O que muda entre cenários é de onde vêm as propostas:

| Modo | De onde vêm as propostas | O que valida |
| :-- | :-- | :-- |
| `xapps` (malha fechada) | as xApps reais leem o KPM e propõem | a malha fechada completa. Nesse modo S0 a S7 seriam 8 cópias do mesmo experimento, porque o cenário é só um rótulo. Por isso só o S8 roda aqui |
| `catalog` | as propostas conflitantes do catálogo de cada cenário (S0 sem conflito, S1 conflito direto, S7 xApp rogue…), decididas pela RDL sobre o KPM real | a cadeia E2 real de cada conflito S0–S8: KPM → decisão → Control → ACK → KPM (o "E2 real no NORI" da v4). As propostas não vêm de xApps vivas, e S3–S5 não têm controle atuável (potência e handover) |

Malha fechada para S0–S7 exige portar as topologias desses cenários para o NORI multicélula (patch 0003, que hoje
só tem G1–G3 e S9–S15).

## Achados operacionais da campanha

- rApps e export do grafo em erro no modo `catalog` (503 no `/governance` e no `/kg`; os rApps não tratam o 503).
- Checagem de ordem do RtMgr intermitente (tabela `12001 -> E2Mgr` não encontrada); a campanha repete a execução.
- A espera "NORI livre" do script da campanha travava porque o `pgrep -f "ns3 run"` encontrava o próprio `sh -c`;
  corrigido com `pgrep -f "[n]s3 run"`.

## Patches e melhorias desde a v4 (18/11)

NORI 0001–0004; RtMgr 0.9.6 (rotas de ACK/Failure só para quem declara); A1-PMS (JDK 17 no cgroup v2); Release I → J
com adaptador A1 oficial; kubeadm; xApps, TS com AD/QP e rApps em pods; grafo da RDL no Neo4j; SDL obrigatório
(PR #8); NORI em Ubuntu 22.04 (achado 80), detecção cumulativa de patches (PR #10, achado 82) e cache do apt (PR #9);
ordem de subida (PR #5); ES-GR/TS-GR (PR #6); CI do Helm (PR #4); limpeza de dados (PR #7); melhorias de RDL e
xApps de 19–26/11 (proteção do handover recente, Load Balancer parcial com filtro de RSRP, MRO, CCO, escalonador
por UE, qSlice, RANSlicer com medida ausente, EnergySaver sem aumento de potência, Beamformer ativo, AD/QP originais,
QP por UE com margem conformal).
