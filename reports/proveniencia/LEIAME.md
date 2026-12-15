# Reparos de proveniência

`reparo_hashes_logs_xapp.txt`: em 2026-12-14, 160 execuções do orquestrador em malha fechada com o TS original
(`aq_adqp_*`, `aq_ex_*`, `cal*`, `cl_s9s15_*`, `val_*`) tinham `logs/xapp_traffic_steering.log` fora do `hashes.sha256`:
o orquestrador copiava o log depois que o executor do ns-3 fechava o arquivo de hashes (corrigido em `715599da`).
O script `scripts/closed_loop/registrar_hash_logs_xapp.py` acrescentou a linha de cada log. Esse hash foi calculado
depois do fato: atesta o conteúdo do log a partir do reparo, não desde o fim da execução. Os demais arquivos de
cada execução mantêm os hashes originais.

No mesmo dia, 7 execuções que estavam em `experiments/runs/` sem evidência válida foram movidas para
`experiments/runs_failed/` (convenção do projeto), sem alteração de conteúdo:

- `aq_ex_S13_N12X_completo_seed16822` a `16825` e `cal400_S5_N12_completo_seed16999`, `cal400b_S5_N12_completo_seed16999`:
  o ns-3 abortou (`run_status: FAILED`, código 250, `terminate called without an active exception`);
- `nori_S8_B3_simtime_seed9307`: E2 Setup Failure, sem manifesto nem hashes (docs/17 §6.4).

## Evidências da campanha SDL de 2026-12-02 versionadas em 2026-12-15

As 65 execuções NORI que embasam o docs/22 e a apresentação v5 estavam só no clone da bancada (WSL) e entraram no
repositório sem alteração de conteúdo, com os seus `hashes.sha256` originais:

- `nori_S{0..8}_B3_seed950{1..5}` e `nori_S8_B3_xapps_seed96{01..10}`, com `experiments/e2_dissection/` e
  `experiments/xapp_logs/` de cada uma; as S8 de verificação do patch 0005 (`nori_S8_B3_p5*`) e as demais S8 da bancada;
- os certificados de 2026-11-30 e 2026-12-02 em `reports/certification/`;
- o estado do RIC, do Non-RT RIC, do SDL e do grafo antes e depois de cada fase em `experiments/campanha_sdl_20261202/`.

Conferido: `sha256sum -c` de cada execução e `scripts/validate_provenance.py` (977 execuções aprovadas).
