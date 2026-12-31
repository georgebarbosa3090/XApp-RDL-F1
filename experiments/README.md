# Dados brutos e resultados das execuções

Autor: George Barbosa

Esta pasta fica vazia na `main`, para o clone ser leve. Os dados estão no ramo [`dados-brutos`](https://github.com/georgebarbosa3090/XApp-RDL-F1/tree/dados-brutos/experiments) do repositório original, com o manifesto e os hashes SHA-256 de cada execução.

| Pasta no ramo `dados-brutos` | Conteúdo |
| :-- | :-- |
| `runs/` | execuções válidas: manifesto, captura do E2, decisões por janela, medidas da rede e hashes |
| `runs_failed/` | tentativas sem valor, com o motivo |
| `e2_dissection/`, `xapp_logs/` | mensagens E2 decodificadas e eventos das xApps |
| `training/` | dados e modelos de treino da AD e da QP |
| `campanhas_nori3/`, `s8_*/` | registros das campanhas e resultados do S8 |

Os caminhos `experiments/...` citados nos documentos são desse ramo.

**Clone leve:**

```bash
git clone --depth 1 https://github.com/georgebarbosa3090/XApp-RDL-F1.git
```

**Baixar só o que interessa** (confere os hashes):

```bash
bash scripts/baixar_dados_brutos.sh 'experiments/runs/n1sbrc_S7_*_seed18301'   # execuções escolhidas
bash scripts/baixar_dados_brutos.sh --testes                                   # as que os testes leem
```

**Dados novos** vão para o ramo `dados-brutos`, nunca para a `main`: o CI recusa.
