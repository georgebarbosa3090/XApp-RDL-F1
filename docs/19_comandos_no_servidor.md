# 19 — Comandos para rodar no servidor

Sequência pronta para copiar e colar, na ordem, numa estação Ubuntu 22.04 ou 24.04 (x86_64) com `sudo`. Requisitos, explicações e limitações estão no [docs/18](18_implantacao_em_servidor.md).

## 1. Pacotes do sistema e SCTP

```bash
sudo apt-get update
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y git curl build-essential cmake ninja-build python3 python3-venv python3-pip tshark
sudo modprobe sctp
echo sctp | sudo tee /etc/modules-load.d/sctp.conf
```

## 2. k3s v1.26.5

```bash
curl -sfL https://get.k3s.io | INSTALL_K3S_VERSION=v1.26.5+k3s1 sh -s - --write-kubeconfig-mode 644
echo 'export KUBECONFIG=/etc/rancher/k3s/k3s.yaml' >> ~/.bashrc
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
kubectl get nodes
```

## 3. Helm 4

```bash
curl -fsSL -o get_helm.sh https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-4
bash get_helm.sh
helm version
```

Anote a versão que aparecer: o `versions.lock` registra só "v4".

## 4. Repositórios e venv

```bash
mkdir -p ~/rdl && cd ~/rdl
git clone --branch malha-fechada https://github.com/georgebarbosa3090/XApp-RDL-F1.git
git clone --branch main https://github.com/georgebarbosa3090/XApp-RDL-F2.git
python3 -m venv ~/.venvs/xapp-rdl
~/.venvs/xapp-rdl/bin/pip install "pydantic>=2.0.0" "structlog>=23.1.0" "prometheus-client>=0.19.0" "pycrate>=0.7.0" "requests>=2.31.0" "numpy>=1.24.0" "fastapi>=0.100.0" "uvicorn>=0.20.0" "PyYAML>=6.0.1"
```

## 5. Pacote do TS original e binário do RtMgr

Os dois ficam fora do git e são copiados da estação de desenvolvimento:
- **Pacote do TS:** leva o próprio carregador dinâmico e serve em qualquer Linux x86_64.
- **Binário do RtMgr:** é o RtMgr 0.9.6 com o patch das rotas de ACK, compilado contra a imagem oficial. Com ele no lugar, a fase `rtmgr` não compila, e o servidor não precisa baixar o Go nem o go-swagger.

### 5.1 Na estação de desenvolvimento (Ubuntu do WSL)

Gere o pacote do TS e confira os dois artefatos:

```bash
(cd ~/xapps-originais/ts-pod-bundle && sha256sum --quiet -c MANIFEST.sha256)
tar -C ~/xapps-originais -czf ~/ts-pod-bundle.tgz ts-pod-bundle
(cd ~ && sha256sum ts-pod-bundle.tgz > ts-pod-bundle.tgz.sha256)
(cd ~/oran/rtmgr-rdl && sha256sum rtmgr > rtmgr.sha256 && cat rtmgr.sha256)
```

O sha256 do RtMgr deve começar com `4e1527ff602f`, o valor registrado no [docs/17](17_ric_real_em_todas_simulacoes.md) §6.2.

Envie os quatro arquivos num único `scp` (troque `<servidor>` pelo endereço SSH):

```bash
scp ~/ts-pod-bundle.tgz ~/ts-pod-bundle.tgz.sha256 ~/oran/rtmgr-rdl/rtmgr ~/oran/rtmgr-rdl/rtmgr.sha256 <servidor>:~/
```

### 5.2 No servidor

Confira a cópia e coloque cada artefato onde o `implantar_servidor.sh` o procura:

```bash
cd ~ && sha256sum -c ts-pod-bundle.tgz.sha256 && sha256sum -c rtmgr.sha256
mkdir -p ~/xapps-originais && tar -C ~/xapps-originais -xzf ~/ts-pod-bundle.tgz
(cd ~/xapps-originais/ts-pod-bundle && sha256sum --quiet -c MANIFEST.sha256)
mkdir -p ~/oran/rtmgr-rdl && mv ~/rtmgr ~/rtmgr.sha256 ~/oran/rtmgr-rdl/
chmod +x ~/oran/rtmgr-rdl/rtmgr
```

| Artefato | Lugar no servidor | Variável que muda o lugar |
| :-- | :-- | :-- |
| pacote do TS | `~/xapps-originais/ts-pod-bundle` | `TS_BUNDLE_DIR` |
| binário do RtMgr | `~/oran/rtmgr-rdl/rtmgr` | `RTMGR_RDL_DIR` (diretório) |

**Descrição:** cada linha diz onde o script espera o artefato e qual variável de ambiente aponta para outro lugar.

Para compilar no próprio servidor em vez de copiar, veja o [docs/18](18_implantacao_em_servidor.md) §3.5 (TS) e §3.6 (RtMgr). Sem o binário, a fase `rtmgr` do `tudo` compila sozinha.

## 6. Conferir a estação e implantar tudo

```bash
cd ~/rdl/XApp-RDL-F1
bash scripts/implantar_servidor.sh pre
NORI_JOBS=8 NORI_MEM=12Gi bash scripts/implantar_servidor.sh tudo
```

- Com 16 GB de RAM, use o padrão (2 processos e 3,5 GiB): tire `NORI_JOBS=8 NORI_MEM=12Gi`.
- O `pre` só confere a estação e termina com código 1 se faltar algo obrigatório.
- O `tudo` compila o RtMgr com o patch só se o binário do §5 não estiver no lugar. Depois sobe, na ordem:
  - RIC e A1-PMS;
  - RDL N12, as 10 xApps, o TS e os rApps;
  - a governança, com o teste de conectividade;
  - Grafana e InfluxDB, Neo4j e NORI.

## 7. Esperar o NORI compilar e fechar a ordem de subida

A primeira compilação leva horas, e o `tudo` não espera por ela.

```bash
kubectl -n ricsim logs -f deploy/nori-ns3
bash scripts/implantar_servidor.sh ordem
```

## 8. Rodar um cenário e certificar

```bash
bash scripts/bancada_ordem.sh verificar
RC_MODE=xapps bash scripts/run_nori_scenario.sh S8 9401     # já coleta, disseca e mede o efeito
~/.venvs/xapp-rdl/bin/python scripts/certification/certify_chain.py --run nori_S8_B3_seed9401
```

`RC_MODE=xapps` é obrigatório na bancada do `implantar_servidor.sh`: a fase `rdl` implanta a kpm-probe com `rc.decision: xapps` (`values-rdl-pods.yaml`), e sem a variável o script procura o modo `catalog` e para com código 3 ("xApp kpm-probe não está pronta em modo catalog"). Se a dissecação rodou sem o `tshark` (R14 em `WARN`, G1/G3 não certificados), instale-o e refaça só a coleta: `bash scripts/collect_nori_run.sh <run_id>` (mova antes `experiments/e2_dissection/<run_id>`).

A semente 9401 é só um exemplo; as campanhas seguem os pré-registros em [`docs/preregistros`](preregistros).

## 9. Observabilidade e grafo

No servidor, cada comando num terminal:

```bash
bash scripts/observe/grafana.sh
bash scripts/observe/influx_live.sh
kubectl -n nonrtric port-forward svc/kg-neo4j 7474:7474
```

Para abrir de outra máquina, crie um túnel SSH a partir dela (troque `<servidor>` pelo endereço SSH):

```bash
ssh -L 3000:127.0.0.1:3000 -L 7474:127.0.0.1:7474 <servidor>
```

Depois abra `http://localhost:3000` (Grafana) e `http://localhost:7474` (Neo4j).

## 10. Se algo falhar

- **Uma fase isolada:** repita só ela, por exemplo `bash scripts/implantar_servidor.sh governanca` ou `bash scripts/implantar_servidor.sh xapps ts`.
- **A governança falhou no teste de conectividade:** desfaça com `helm -n ricplt uninstall ric-governance` e guarde a saída da fase.
- **Depois de reiniciar o RtMgr ou o E2Term:** rode `bash scripts/bancada_ordem.sh reparar`.
