# 22 — Comandos para rodar no servidor

Sequência pronta para copiar e colar, na ordem, numa estação Ubuntu 22.04 ou 24.04 (x86_64) com `sudo`. Requisitos, explicações e limitações estão no [docs/22](22_implantacao_em_servidor.md).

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

## 5. Pacote do TS original

Copiado da estação de desenvolvimento. O pacote leva o próprio carregador dinâmico e serve em qualquer Linux x86_64. Na estação de desenvolvimento (Ubuntu do WSL):

```bash
tar -C ~/xapps-originais -czf ~/ts-pod-bundle.tgz ts-pod-bundle
```

Copie o `ts-pod-bundle.tgz` para o servidor (por exemplo com `scp`). No servidor:

```bash
mkdir -p ~/xapps-originais && tar -C ~/xapps-originais -xzf ~/ts-pod-bundle.tgz
(cd ~/xapps-originais/ts-pod-bundle && sha256sum --quiet -c MANIFEST.sha256)
```

Para compilar o TS no próprio servidor em vez de copiar, veja o [docs/22](22_implantacao_em_servidor.md) §3.5.

## 6. Conferir a estação e implantar tudo

```bash
cd ~/rdl/XApp-RDL-F1
bash scripts/implantar_servidor.sh pre
NORI_JOBS=8 NORI_MEM=12Gi bash scripts/implantar_servidor.sh tudo
```

- Com 16 GB de RAM, use o padrão (2 processos e 3,5 GiB): tire `NORI_JOBS=8 NORI_MEM=12Gi`.
- O `pre` só confere a estação e termina com código 1 se faltar algo obrigatório.
- O `tudo` compila o RtMgr com o patch e depois sobe, na ordem:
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
bash scripts/run_nori_scenario.sh S8 9401
bash scripts/collect_nori_run.sh <run_id>
~/.venvs/xapp-rdl/bin/python scripts/certification/certify_chain.py
```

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
