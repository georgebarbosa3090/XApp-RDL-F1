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
