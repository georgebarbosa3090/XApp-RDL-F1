# 20 — Bancada em k3s ou em Kubernetes (kubeadm): duas modalidades de cluster

A bancada inteira (Near-RT RIC, xApps, RDL, Non-RT RIC/A1-PMS, rApps, grafo de conhecimento no Neo4j, NORI e a Fase 2) roda em **duas modalidades de cluster**, instaladas lado a lado no mesmo WSL:

| Modalidade | Instalação | KUBECONFIG |
| :-- | :-- | :-- |
| **k3s** (original, [04 §7.1](04_instalacao_e_operacao.md#71-cluster-k3s-nativo-ou-kubernetes-kubeadm)) | `sudo bash scripts/install_k3s_service.sh` | `/etc/rancher/k3s/k3s.yaml` |
| **k8s** (Kubernetes upstream, `kubeadm`) | `sudo bash scripts/install_k8s_kubeadm.sh` | `~/.kube/config` |

Só uma roda por vez (as duas usam a porta 6443 e as interfaces `cni0`/`flannel.1` do Flannel). Alternar:

```bash
bash scripts/cluster_mode.sh status      # qual está ativo, nós e pods
sudo bash scripts/cluster_mode.sh k8s    # para o k3s e liga o k8s
sudo bash scripts/cluster_mode.sh k3s    # para o k8s e liga o k3s
```

Alternar não apaga nada: cada cluster guarda as próprias cargas (o k3s no containerd embutido e em `/var/lib/rancher/k3s`; o k8s no containerd do sistema, no etcd e em `/opt/local-path-provisioner`). A bancada implantada num cluster não aparece no outro; para ter as duas, implante a bancada (§4) em cada uma. Os scripts do projeto escolhem o `KUBECONFIG` pelo serviço ativo (`k3s` → arquivo do k3s; senão `~/.kube/config`), e `scripts/deploy_helm.sh` escolhe como importar a imagem da xApp (`CLUSTER_RUNTIME=k8s|k3s|k3d`, detectado). Os charts não mudam entre as modalidades.

O restante deste documento trata da modalidade k8s.

Escrito em 2026-11-30, na primeira instalação em Windows 11 + WSL2 (Ubuntu 24.04, kernel 6.18, 10 GB e 4 CPUs no WSL).

## 1. O que muda em relação ao k3s

| Peça | k3s (antes) | k8s / kubeadm (agora) |
| :-- | :-- | :-- |
| Plano de controle | binário único `k3s server` (sqlite) | `kube-apiserver`, `controller-manager`, `scheduler` e `etcd` como pods estáticos do kubeadm |
| Versão | k3s v1.36.4 (doc 04 cita v1.26.5) | Kubernetes **v1.36.7** (`kubeadm`, `kubelet`, `kubectl` de `pkgs.k8s.io`, fixados com `apt-mark hold`) |
| Runtime | containerd embutido do k3s (`/run/k3s/containerd`) | containerd do sistema (`/run/containerd/containerd.sock`), o mesmo do Docker; Kubernetes no namespace `k8s.io`, Docker no `moby` |
| CNI | Flannel embutido (10.42.0.0/16) | Flannel **v0.28.11** (10.244.0.0/16) |
| NetworkPolicy | kube-router embutido | kube-router **v2.12.0** só como firewall (`--run-router=false --run-service-proxy=false`), o mesmo arranjo do k3s. Sem ele o chart `ric-governance` seria ignorado em silêncio |
| Volumes | `local-path` embutido | local-path-provisioner **v0.0.37**, StorageClass padrão com o mesmo nome `local-path` (os charts `nori-ns3` e `kg-neo4j` não mudam) |
| Métricas | metrics-server embutido | metrics-server **v0.9.1** (`--kubelet-insecure-tls`) |
| Kubeconfig | `/etc/rancher/k3s/k3s.yaml` | `/etc/kubernetes/admin.conf`, copiado para `~/.kube/config` do usuário |
| IP do nó | IP do `eth0` (muda a cada boot do WSL) | **10.250.0.10** numa interface dummy `k8s0` (unidade `k8s-node-ip.service`), para os certificados do kubeadm continuarem válidos depois de reiniciar o WSL |
| Swap | — | o WSL tem swap; o kubelet roda com `failSwapOn: false` e `swapBehavior: NoSwap` |
| SCTP (E2Term, porta 36422) | módulo `sctp` | módulo `sctp` carregado no boot (`/etc/modules-load.d/k8s-rdl.conf`) |

Os scripts que tinham `KUBECONFIG=/etc/rancher/k3s/k3s.yaml` fixo agora escolhem sozinhos: `KUBECONFIG` do ambiente; senão o arquivo do k3s se o serviço `k3s` estiver ativo; senão `~/.kube/config`. O `scripts/deploy_helm.sh` detecta o cluster ativo (`kubelet` → `k8s`, `k3s` → `k3s`, nenhum → `k3d` legado), só cria cluster k3d no último caso e importa a imagem da xApp no containerd certo (`ctr -n k8s.io` no k8s, `k3s ctr` no k3s).

## 2. Pré-requisitos

| Item | Valor |
| :-- | :-- |
| WSL | Ubuntu 24.04 com `[boot] systemd=true` em `/etc/wsl.conf` |
| Memória do WSL | 10 GB (`%UserProfile%\.wslconfig`); RIC + A1-PMS + Neo4j + NORI cabem com folga. Com 5 GB, siga os limites de [04 §7](04_instalacao_e_operacao.md#7-bancada-e2-real-near-rt-ric-nori-e-xapp) |
| Disco | ≥ 40 GB livres no disco do Windows que guarda o VHD do WSL (NORI usa ~25 GB) |
| Ferramentas | `helm` 4.x (o pós-renderizador do RIC exige Helm 4), `git`, `curl`, Docker (só para construir a imagem da xApp RDL) |
| Root | os passos de instalação do cluster precisam de root: `sudo`, ou `wsl -d Ubuntu -u root` a partir do Windows |
| **Bancada NORI pronta** | requisito para qualquer execução E2: `BUILD_INFO.json` do pod `nori-ns3` com **Ubuntu 22.04.5**, **g++ 11.4 da distribuição** (`gcc11_source: distro`), o **patch do ACK** (`0001-rc-control-ack.patch`) em `nori_patches` e **E2AP v3.01**. Referência desta estação: pronto em **35 min** com `build.jobs: 2` (achado 80). Conferir: `kubectl -n ricsim exec deploy/nori-ns3 -- cat /workspace/BUILD_INFO.json` e `kubectl -n ricsim exec deploy/nori-ns3 -- test -f /workspace/READY && echo pronto` |

**Mantenha uma sessão do Ubuntu aberta** enquanto o cluster estiver em uso: sem sessão o WSL desliga a distribuição e o cluster cai (mesma observação do k3s em [04 §7.1](04_instalacao_e_operacao.md#71-cluster-k3s-nativo-ou-kubernetes-kubeadm)). No PowerShell:

```powershell
wsl -d Ubuntu -- sleep infinity      # feche para liberar o WSL
```

## 3. Instalar o cluster

```bash
cd ~/XApp-RDL-F1
sudo bash scripts/install_k8s_kubeadm.sh            # instala ou confere (idempotente)
sudo bash scripts/install_k8s_kubeadm.sh --status   # serviços, nós, pods do sistema, StorageClass
```

O script, em ordem:

1. para e desabilita o k3s **sem desinstalar** (`systemctl disable --now k3s` e `k3s-killall.sh`, que derruba os pods e a rede `cni0`/`flannel.1` dele; os dados em `/var/lib/rancher/k3s` ficam) e para os contêineres Docker que disputam memória (k3d, Rancher, Grafana/InfluxDB antigos; voltam com `docker start`);
2. carrega `overlay`, `br_netfilter` e `sctp` e grava os sysctl de rede;
3. cria a interface `k8s0` com o IP fixo do nó;
4. instala `kubeadm`, `kubelet`, `kubectl` e `cri-tools` fixados, e renomeia o link `/usr/local/bin/crictl -> k3s` para `crictl.k3s` (ele apontava para o containerd do k3s);
5. regenera `/etc/containerd/config.toml` com o plugin CRI ligado e `SystemdCgroup = true` (backup em `config.toml.bak-*`);
6. roda `kubeadm init` (nó único; o taint do control-plane é removido para o nó receber cargas) e copia o kubeconfig para `~/.kube/config`;
7. aplica Flannel, kube-router (NetworkPolicy), local-path-provisioner e metrics-server e espera o nó ficar `Ready`.

Variáveis para mudar versões e endereços: `K8S_MINOR`, `K8S_PKG_VERSION`, `K8S_VERSION`, `NODE_IP`, `POD_CIDR`, `SVC_CIDR`, `FLANNEL_VERSION`, `KUBE_ROUTER_VERSION`, `LOCAL_PATH_VERSION`, `METRICS_SERVER_VERSION`, `NETPOL=0` (sem kube-router), `STOP_DOCKER_LABS=0` (não para contêineres Docker).

Conferir:

```bash
export KUBECONFIG=$HOME/.kube/config
kubectl get nodes -o wide          # Ready, INTERNAL-IP 10.250.0.10, v1.36.7
kubectl get pods -A
kubectl get sc                     # local-path (default)
```

### 3.1 Alternar para o k3s, ou apagar o cluster k8s

```bash
sudo bash scripts/cluster_mode.sh k3s                    # para kubelet e pods do k8s, limpa cni0/flannel.1, recria o link do crictl e liga o k3s
sudo bash scripts/cluster_mode.sh k8s                    # o inverso (exige o k8s já instalado)
sudo bash scripts/install_k8s_kubeadm.sh --reset         # kubeadm reset: apaga o cluster k8s (o k3s não é afetado)
```

`install_k8s_kubeadm.sh --restore-k3s` é o mesmo que `cluster_mode.sh k3s`. Parar o kubelet não para os contêineres do plano de controle; por isso o `cluster_mode.sh k3s` também para os pods do k8s pelo CRI, senão o API server do k8s seguraria a porta 6443.

## 4. Implantar a bancada no cluster

A sequência é a mesma nas duas modalidades e está em [04 §7.0](04_instalacao_e_operacao.md) (manual) e em [18 — Implantação em servidor](18_implantacao_em_servidor.md) (automatizada, com [19 — Comandos no servidor](19_comandos_no_servidor.md) para copiar e colar). O orquestrador [`implantar_servidor.sh`](../scripts/implantar_servidor.sh) usa o cluster ativo: o `KUBECONFIG` sai do serviço ligado e a checagem de disco olha `/var/lib/containerd` no k8s e `/var/lib/rancher` no k3s.

```bash
cd ~/XApp-RDL-F1
bash scripts/cluster_mode.sh status                 # confirme "cluster ativo: k8s"
bash scripts/implantar_servidor.sh pre              # só confere (ferramentas, cluster, SCTP, memória, disco, repositórios)
bash scripts/implantar_servidor.sh tudo             # rtmgr, ric, nonrtric, rdl, xapps, ts, rapps, governanca, observabilidade, grafo, nori, ordem
```

| Fase | O que sobe | Namespace |
| :-- | :-- | :-- |
| `rtmgr` | compila o RtMgr 0.9.6 com o patch das rotas de ACK ([04 §7.2](04_instalacao_e_operacao.md), [17 §6.2](17_ric_real_em_todas_simulacoes.md)) | pod temporário |
| `ric` | Near-RT RIC **Release J** (`deploy_ric.sh`; Release I com `RIC_RELEASE=i`) | `ricplt` |
| `nonrtric` | A1-PMS 2.8.1 com o `A1MediatorAdapterI` e os tipos de política no A1 Mediator | `nonrtric` |
| `rdl` | kpm-probe com a RDL-N1 e a RDL-N2 (`RDL_LEVEL=N12`) | `ricxapp` |
| `xapps`, `ts` | xApps proponentes (uma por pod) e o Traffic Steering original com AD/QP | `ricxapp` |
| `rapps` | rApp Resource_Optimizer_GR e rApp de governança | `nonrtric` |
| `governanca` | NetworkPolicies do `ric-governance`, aplicadas pelo kube-router no k8s | `ricplt`, `ricxapp` |
| `observabilidade`, `grafo` | InfluxDB 2 + Grafana; Neo4j com o exportador do grafo da RDL | `monitoring`, `nonrtric` |
| `nori` | chart `nori-ns3` (horas na primeira compilação; a fase não espera) | `ricsim` |
| `ordem` | `bancada_ordem.sh`: reinício ordenado do RIC e verificação | — |

Diferenças no k8s:

- **NORI sem acesso ao PPA do Launchpad**: `NORI_IMAGE=ubuntu:22.04 NORI_GCC11=distro APT_MIRROR=http://br.archive.ubuntu.com/ubuntu/ bash scripts/implantar_servidor.sh nori` (§5; achado 80 de [07](07_certificacao_e_achados.md)).
- **Imagem da xApp RDL autônoma** (`deploy_helm.sh`, fora do `tudo`): o script detecta o k8s e importa a imagem no containerd do nó (`docker save … | sudo ctr -n k8s.io images import -`). No k3s, `sudo k3s ctr images import -`.
- **NetworkPolicy**: só tem efeito com o kube-router instalado (§1).

Fase 2 (RDL-N2, MAPPO): repositório [`XApp-RDL-F2`](https://github.com/georgebarbosa3090/XApp-RDL-F2), clonado ao lado deste. Os testes atuais da Fase 2 usam APIs que estão na branch `malha-fechada` da Fase 1, e não na `main` nem no commit fixado no `pyproject.toml` da Fase 2; instale a Fase 1 em modo editável a partir dessa branch:

```bash
cd ~/XApp-RDL-F2
uv venv && source .venv/bin/activate
uv pip install -e ".[test]" --extra-index-url https://download.pytorch.org/whl/cpu --index-strategy unsafe-best-match
uv pip install --no-deps -e ../XApp-RDL-F1        # Fase 1 na branch malha-fechada (ou derivada)
pytest -q
```

## 5. Rede: o que atrapalhou nesta máquina

| Sintoma | Causa e solução |
| :-- | :-- |
| `apt-get update` parado em `archive.ubuntu.com`/`security.ubuntu.com` dentro do WSL (conexão aberta, nada chega) | Acesso intermitente aos servidores da Canonical (185.125.190.0/24) a partir do WSL. Trocar o espelho em `/etc/apt/sources.list.d/ubuntu.sources` por `http://br.archive.ubuntu.com/ubuntu/` (backup em `/etc/apt/ubuntu.sources.bak-rdl`) e limitar o tempo: `/etc/apt/apt.conf.d/99rdl-network` com `Acquire::http::Timeout "30"; Acquire::Retries "3"; Acquire::ForceIPv4 "true";` |
| `dpkg was interrupted` / `apt-utils : Depends: apt (= 2.8.3)` | Estado do apt anterior à instalação. `sudo dpkg --configure -a`; se o `--fix-broken` remover metapacotes, reinstale-os (`ubuntu-minimal apt-utils`) |
| `git clone` do GitHub cai no meio (`unexpected disconnect while reading sideband packet`) no WSL | Clonar pelo Git do Windows e, no WSL, clonar desse diretório (`git clone /mnt/c/.../XApp-RDL-F1`), depois `git remote set-url origin https://github.com/...` |
| `crictl` falha com `/run/k3s/containerd/containerd.sock` | link do k3s em `/usr/local/bin/crictl`; o instalador renomeia para `crictl.k3s` e instala o `cri-tools` oficial |
| PPA `ppa:ubuntu-toolchain-r/test` (gcc-11 do NORI) e `api.launchpad.net` inacessíveis | o preparo do pod `nori-ns3` para em `add-apt-repository`; ver §8 |
| Pull de imagens lento (~200 KB/s em `registry.k8s.io`, `nexus3.o-ran-sc.org`) | adiantar com `sudo crictl pull <imagem>` enquanto outras etapas rodam |
| Variáveis vazias em `wsl -- bash -c '... $X ...'` chamado do Git Bash | o `$X` é expandido antes de chegar ao WSL; grave um script e rode-o por caminho `/mnt/c/...` (o mesmo de [04 §9](04_instalacao_e_operacao.md#9-solução-de-problemas)) |

## 6. Manutenção do cluster (k8s)

Comandos do dia a dia. Rode no Ubuntu do WSL com `export KUBECONFIG=$HOME/.kube/config` (no k3s, `KUBECONFIG=/etc/rancher/k3s/k3s.yaml`; a maioria dos comandos é igual nas duas modalidades). Os que tocam no nó (`systemctl`, `crictl`, `kubeadm`) precisam de `sudo`.

### 6.1 Estado geral

| Para | Comando |
| :-- | :-- |
| qual cluster está ativo | `bash scripts/cluster_mode.sh status` |
| nó, versão, IP e runtime | `kubectl get nodes -o wide` |
| saúde do plano de controle | `kubectl get --raw='/readyz?verbose'` |
| todos os pods, com nó e IP | `kubectl get pods -A -o wide` |
| só o que não está pronto | `kubectl get pods -A --field-selector=status.phase!=Running` e `kubectl get pods -A \| grep -vE "Running\|Completed"` |
| eventos recentes (o primeiro lugar a olhar num erro) | `kubectl get events -A --sort-by=.lastTimestamp \| tail -30` |
| uso de CPU e memória | `kubectl top nodes` e `kubectl top pods -A --sort-by=memory` (metrics-server) |
| memória livre no WSL | `free -m` e `grep -E "MemTotal\|MemAvailable" /proc/meminfo` |
| serviços e portas (E2Term SCTP NodePort 32222) | `kubectl get svc -A` |
| volumes | `kubectl get pv,pvc -A`; dados em `/opt/local-path-provisioner/` |
| releases Helm da bancada | `helm list -A` |
| painel ao vivo da bancada | `bash scripts/observe/panel.sh` ([05](05_observabilidade_e_campanhas.md)) ou `watch -n5 kubectl get pods -A` |

### 6.2 Operar cargas

| Para | Comando |
| :-- | :-- |
| logs de um pod (e do contêiner anterior, após um crash) | `kubectl -n <ns> logs <pod> [-c <contêiner>] --tail=200 -f` e `kubectl -n <ns> logs <pod> --previous` |
| logs de um Deployment | `kubectl -n ricplt logs deploy/deployment-ricplt-e2term-alpha -f` |
| detalhes, eventos e motivo do último término | `kubectl -n <ns> describe pod <pod>` |
| reiniciar um componente | `kubectl -n <ns> rollout restart deploy/<nome>` e `kubectl -n <ns> rollout status deploy/<nome>` |
| reiniciar o RIC na ordem certa (E2 Setup sem resposta) | `kubectl -n ricplt rollout restart deploy/deployment-ricplt-rtmgr`, esperar pronto, depois `deployment-ricplt-e2mgr` e `deployment-ricplt-e2term-alpha` ([04 §9](04_instalacao_e_operacao.md#9-solução-de-problemas)) |
| escalar (pausar sem desinstalar) | `kubectl -n <ns> scale deploy/<nome> --replicas=0` (e `=1` para voltar) |
| entrar num contêiner | `kubectl -n <ns> exec -it <pod> -- sh` |
| acessar um serviço a partir do Windows/WSL | `kubectl -n <ns> port-forward svc/<serviço> <local>:<remota>` (ex.: `kubectl -n nonrtric port-forward svc/a1pms 8081:8081`) |
| histórico e rollback de um chart | `helm -n <ns> history <release>` e `helm -n <ns> rollback <release> <revisão>` |
| ver os valores aplicados num chart | `helm -n <ns> get values <release> --all` |
| remover um componente | `helm -n <ns> uninstall <release>` |
| remover o RIC inteiro (para trocar de release I ↔ J) | `helm -n ricplt list -q \| xargs -r -n1 helm -n ricplt uninstall` |
| apagar pods presos em `Terminating` | `kubectl -n <ns> delete pod <pod> --grace-period=0 --force` |
| limpar pods terminados | `kubectl delete pods -A --field-selector=status.phase==Succeeded` e `...==Failed` |

### 6.3 Nó, runtime e imagens

| Para | Comando |
| :-- | :-- |
| serviços do nó | `systemctl status kubelet containerd k8s-node-ip` e `journalctl -u kubelet -n 100 --no-pager` |
| contêineres e pods direto no runtime (quando o API server não responde) | `sudo crictl ps -a` e `sudo crictl pods` |
| logs de um contêiner pelo runtime | `sudo crictl logs <id>` |
| imagens presentes | `sudo crictl images` |
| baixar imagem antes de implantar | `sudo crictl pull <imagem>` |
| importar imagem construída no Docker | `docker save <img:tag> \| sudo ctr -n k8s.io images import -` |
| liberar espaço de imagens sem uso | `sudo crictl rmi --prune` |
| espaço em disco do runtime e dos volumes | `sudo du -sh /var/lib/containerd /opt/local-path-provisioner` e `df -h /` |
| isolar o nó para manutenção | `kubectl cordon <nó>` / `kubectl drain <nó> --ignore-daemonsets --delete-emptydir-data` / `kubectl uncordon <nó>` (nó único: o drain para a bancada) |

### 6.4 Certificados, etcd e atualização

| Para | Comando |
| :-- | :-- |
| validade dos certificados do kubeadm (1 ano) | `sudo kubeadm certs check-expiration` |
| renovar os certificados | `sudo kubeadm certs renew all`, depois `sudo systemctl restart kubelet` e recopiar `/etc/kubernetes/admin.conf` para `~/.kube/config` |
| backup do etcd | `sudo crictl exec $(sudo crictl ps -q --name etcd) etcdctl --endpoints=https://127.0.0.1:2379 --cacert=/etc/kubernetes/pki/etcd/ca.crt --cert=/etc/kubernetes/pki/etcd/server.crt --key=/etc/kubernetes/pki/etcd/server.key snapshot save /var/lib/etcd/snapshot-$(date +%F).db` |
| backup da configuração do cluster | `sudo tar czf ~/k8s-backup-$(date +%F).tgz /etc/kubernetes /var/lib/etcd/snapshot-*.db` |
| atualizar o Kubernetes (patch da mesma minor) | `sudo apt-mark unhold kubeadm && sudo apt-get install -y kubeadm=<versão>`, `sudo kubeadm upgrade plan`, `sudo kubeadm upgrade apply v<versão>`, depois o mesmo para `kubelet kubectl`, `sudo systemctl restart kubelet` e `apt-mark hold` de novo; atualize `K8S_*` em `install_k8s_kubeadm.sh` |
| recriar o cluster do zero | `sudo bash scripts/install_k8s_kubeadm.sh --reset` e depois `sudo bash scripts/install_k8s_kubeadm.sh` (os volumes `local-path` em `/opt/local-path-provisioner` sobrevivem, mas os PVCs não) |

## 7. Diagnóstico de erros

Roteiro: `kubectl get pods -A` → `kubectl -n <ns> describe pod <pod>` (seção *Events* e *Last State*) → `kubectl -n <ns> logs <pod> --previous` → `kubectl get events -A --sort-by=.lastTimestamp` → `journalctl -u kubelet`.

| Sintoma | Causa provável | Verificar e corrigir |
| :-- | :-- | :-- |
| `ImagePullBackOff` / `ErrImagePull` | registro inacessível ou lento, tag errada | `describe pod` mostra a imagem e o erro; testar `sudo crictl pull <imagem>`; imagens locais (`iqos-xapp-rdl`) precisam de `imagePullPolicy: Never/IfNotPresent` e de estar no containerd (`sudo crictl images \| grep iqos`) |
| `ErrImageNeverPull` | imagem local ausente no containerd do cluster ativo | importar com `docker save ... \| sudo ctr -n k8s.io images import -` (k8s) ou `sudo k3s ctr images import -` (k3s); `deploy_helm.sh` já faz |
| `ContainerCreating` por muito tempo | imagem grande ainda baixando, volume não montado ou CNI sem IP | `describe pod` (eventos `Pulling`, `FailedMount`, `FailedCreatePodSandBox`); `kubectl -n kube-flannel logs ds/kube-flannel-ds` |
| `FailedCreatePodSandBox ... failed to set up pod network` | Flannel fora do ar ou restos de rede do k3s | `kubectl -n kube-flannel get pods`; `ip -br addr show cni0 flannel.1` (sub-rede 10.244.x no k8s); ao alternar de cluster use sempre `cluster_mode.sh`, que limpa `cni0`/`flannel.1` |
| `CrashLoopBackOff` | o processo sai logo após iniciar | `kubectl logs --previous`; no RIC, verifique se o DBaaS está pronto antes dos outros (`statefulset-ricplt-dbaas-server-0`) |
| `OOMKilled` (em *Last State*) | limite de memória do contêiner ou WSL sem memória | `kubectl top pods -A`; `free -m`; aumentar `resources.limits` no chart ou a memória do WSL (`.wslconfig`); não aumente `build.jobs` do NORI |
| `Pending` | sem recursos, PVC sem volume ou taint | `describe pod` (`Insufficient memory`, `unbound PersistentVolumeClaims`, `untolerated taint`); `kubectl get pvc -A`; nó único: `kubectl taint nodes --all node-role.kubernetes.io/control-plane-` |
| `Evicted` | pressão de disco ou memória no nó | `kubectl describe node \| grep -A5 Conditions`; liberar disco (`sudo crictl rmi --prune`, runs antigos do NORI) e apagar os pods `Evicted` |
| nó `NotReady` | kubelet parado, CNI ausente ou WSL reiniciado | `systemctl status kubelet`; `journalctl -u kubelet -n 50`; `ip addr show k8s0` (deve ter 10.250.0.10; senão `sudo systemctl restart k8s-node-ip kubelet`) |
| `The connection to the server 10.250.0.10:6443 was refused` | API server ainda subindo, kubelet parado ou modo k3s ativo | `bash scripts/cluster_mode.sh status`; `sudo crictl ps --name kube-apiserver`; esperar ~1 min após `wsl` religar |
| `x509: certificate has expired or is not yet valid` | certificados do kubeadm vencidos (1 ano) ou relógio do WSL atrasado | `sudo kubeadm certs check-expiration`; `date` (se atrasado, `wsl --shutdown` sincroniza o relógio) |
| cluster cai sozinho depois de um tempo | o WSL desligou a distribuição (nenhuma sessão aberta) | manter `wsl -d Ubuntu -- sleep infinity` aberto (§2) |
| NetworkPolicy não tem efeito | kube-router ausente (só Flannel) | `kubectl -n kube-system get ds kube-router`; reinstalar com `install_k8s_kubeadm.sh` (`NETPOL=1`) |
| DNS de serviço não resolve dentro do pod | CoreDNS fora do ar | `kubectl -n kube-system get pods -l k8s-app=kube-dns`; teste: `kubectl run -it --rm dns --image=busybox:1.36 --restart=Never -- nslookup service-ricplt-e2term-sctp-alpha.ricplt` |
| E2 Setup do NORI sem resposta | RIC subiu fora de ordem ou SCTP indisponível | `lsmod \| grep sctp`; reinício ordenado do RIC (§6.2); logs `kubectl -n ricplt logs deploy/deployment-ricplt-e2term-alpha` |
| subscrição volta com `ErrorSource: RTMGR` | A1 Mediator ausente: o RtMgr espera por ele | `kubectl -n ricplt get pods \| grep a1mediator` ([04 §7.2](04_instalacao_e_operacao.md#72-near-rt-ric-o-ran-sc-release-j-padrão-release-i)) |
| `helm upgrade` falha com `another operation is in progress` | release presa em `pending-*` | `helm -n <ns> history <release>`; `helm -n <ns> rollback <release> <última revisão boa>` |
| `crictl` reclama de `/run/k3s/containerd/containerd.sock` | link do k3s no PATH | `which crictl` deve ser `/usr/bin/crictl` no modo k8s (`cluster_mode.sh k8s` renomeia o link) |
| A1-PMS em `CrashLoopBackOff` com `NullPointerException ... CgroupV2Subsystem.getInstance` | bug do JDK 17 da imagem 2.8.0 com cgroup v2 + driver systemd (kubeadm) | já tratado no chart (`-XX:-UseContainerSupport` em `javaOptions`, achado 79 de [07](07_certificacao_e_achados.md)); se alterar `javaOptions`, mantenha a opção |
| CronJob `kg-neo4j-export` com conexão recusada, ou rota RMR da governança sem destino | Service da RDL com nome diferente do esperado | `kubectl -n ricxapp get svc \| grep rdl` deve listar `service-ricxapp-iqos-xapp-rdl-http` e `-rmr` (achado 78); reinstale o chart `iqos-xapp-rdl` atual |
| pod `nori-ns3` parado em `add-apt-repository` | PPA do gcc-11 inacessível | `--set image=ubuntu:22.04 --set toolchain.gcc11Source=distro --set aptMirror=http://br.archive.ubuntu.com/ubuntu/` (achado 80); no orquestrador, `NORI_IMAGE=ubuntu:22.04 NORI_GCC11=distro APT_MIRROR=...` |
| `nori-ns3` demora horas para ficar pronto depois de cada reinício do pod (log parado em `Get:` do apt) | o contêiner perde o FS e o `entrypoint.sh` reinstala os pacotes de sistema; numa rede lenta (40–75 kB/s até os espelhos em 2026-12-01), o `apt-get update` sozinho levou 20 min | desde 2026-12-02 o apt usa um cache no volume (`/workspace/apt-cache`, README do chart): só o primeiro início baixa tudo. Confira com `kubectl -n ricsim logs deploy/nori-ns3 \| grep -E 'apt:'`, que deve mostrar `listas do volume (...); sem update` |
| pod `nori-ns3` reinicia sem parar (`BackOff`), *Last State* `exitCode: 7`, log `ERRO: patch 0001-rc-control-ack.patch não se aplica ao NORI` | chart anterior a 2026-12-02: o teste "já aplicado" um a um falha com os patches sobrepostos (achado 86) | `bash scripts/conferir_patches_nori.sh` (saída 0: a árvore está certa e só o teste falhava); atualizar o chart (`helm upgrade nori-ns3 deploy/helm/nori-ns3 -n ricsim -f <(helm -n ricsim get values nori-ns3 -o yaml)`); o pod novo fica READY sem recompilar |
| fase `governanca` falha com `NetworkPolicy "e2term-rmr-data-rdl-only" ... exists and cannot be imported into the current release` | sobra de uma implantação anterior com a release `ric-governance` em outro namespace (o fluxo atual instala no `ricplt`, com `values-rdl-pods.yaml`) | `helm list -A \| grep ric-governance`; `helm -n <namespace antigo> uninstall ric-governance` e repetir `bash scripts/implantar_servidor.sh governanca` |
| releases antigas ocupando memória depois de migrar para a bancada de pods | xApps de referência e RDL autônoma (`ricxapp-qos-xslice`, `ricxapp-energy-saving`, `ricxapp-traffic-steering`, `ricxapp-iqos-xapp-rdl`) não fazem parte do `implantar_servidor.sh tudo` | `helm -n ricxapp uninstall <release>`; a RDL roda na kpm-probe (fase `rdl`) e as proponentes em `xapps-proponentes` |
| logs do NORI: acompanhar a compilação | — | `kubectl -n ricsim logs -f deploy/nori-ns3`; pronto quando `/workspace/READY` existe: `kubectl -n ricsim exec deploy/nori-ns3 -- ls /workspace/READY` |

## 8. Estado desta instalação (2026-11-30)

Windows 11 + WSL2 Ubuntu 24.04 (kernel 6.18, 10 GB e 4 CPUs no WSL), modalidade **k8s** ativa, branch `malha-fechada` da Fase 1 com a modalidade k8s por cima. O k3s v1.36.4 continua instalado e desabilitado (`cluster_mode.sh k3s` o religa). Implantação pelo `implantar_servidor.sh` (fases `rtmgr` a `ordem`), com `NORI_IMAGE=ubuntu:22.04 NORI_GCC11=distro APT_MIRROR=http://br.archive.ubuntu.com/ubuntu/`.

| Componente | Namespace | Estado | Verificação |
| :-- | :-- | :-- | :-- |
| Kubernetes v1.36.7 (kubeadm), Flannel, kube-router, local-path, metrics-server | `kube-system`, `kube-flannel`, `local-path-storage` | pronto | nó `Ready` em 10.250.0.10; StorageClass `local-path` padrão |
| RtMgr corrigido (patch `0001-rotas-ack-so-para-quem-declara`) | — | compilado | sha256 `4e1527ff602f…`, idêntico ao da estação anterior (build reprodutível) |
| Near-RT RIC **Release J** (DBaaS 0.6.4, AppMgr 0.5.8, RtMgr 0.9.6 + patch, E2Mgr 6.0.6, E2Term 6.0.6, SubMgr 0.10.2, A1 Mediator 3.2.2) | `ricplt` | 7/7 prontos | `bancada_ordem.sh verificar`: E2Term depois do RtMgr, rota do E2 Setup (12001 → E2Mgr) presente, 13 xApps registradas = 13 com pod |
| Non-RT RIC: A1-PMS 2.8.1 (`A1MediatorAdapterI`) e rApps (Resource_Optimizer_GR, governança) | `nonrtric` | prontos | — |
| RDL-N1 + RDL-N2 na kpm-probe (`RDL_LEVEL=N12`, `rc.decision: xapps`) e 11 xApps proponentes | `ricxapp` | prontas | — |
| TS original (`ric-app-ts` beb44e0) e pod AD/QP | `ricxapp` | prontos | pacote compilado aqui (RMR 4.9.4 `f447e29`, xapp-frame-cpp `j-release` `86cba26`; 84 bibliotecas, `MANIFEST.sha256` conferido) |
| Governança (`ric-governance`, `values-rdl-pods.yaml`) | `ricplt` | aplicada pelo kube-router | RDL → E2Term permitida; proponente → E2Term **bloqueada**; proponente → RDL e rApp → RDL permitidas |
| Grafo de conhecimento: Neo4j 5.26 + CronJob | `nonrtric` | pronto | exportação da RDL da kpm-probe: 15 nós, 22 arestas, `status: OK` |
| Bancada NORI (ns-3.42 + 5G-LENA + NORI, patches 0001–0004, `ubuntu:22.04`, g++ 11.4) | `ricsim` | pronta | compilação inicial em 35 min (`build.jobs: 2`), recompilação incremental com os patches 0002–0004 |
| Fase 1: testes | — | **604 passando**, 4 pulados | `pytest -q` |
| Fase 2 (RDL-N2/MAPPO, torch 2.15 CPU) | — | **55 passando** | com a Fase 1 da `malha-fechada` em modo editável (§4) |

Correções feitas durante a instalação: achados 77–81 de [07](07_certificacao_e_achados.md).

### 8.1 Cadeia E2 com a Release J

`RC_MODE=xapps bash scripts/run_nori_scenario.sh S8 9401`, execução `nori_S8_B3_seed9401` (evidência local, não versionada):

| Elo | Resultado |
| :-- | :-- |
| E2 Setup, Subscription, KPM_t0, RIC Control, ACK, KPM_t1 | presentes no PCAP (quadros #002, #040, #118, #121, #122, #143) |
| Decisão | Control decidido pela RDL-N1 a partir do KPM_t0 (`decision_source: H_RDL`); cotas SST 1 = 80 %, SST 2 = 20 % |
| ACK com várias xApps no RIC | recebido pela kpm-probe e correlacionado (1,7 ms), com 13 xApps registradas e o RtMgr corrigido |
| Indications | 76 recebidas pela xApp, todas casadas por sha256 com o PCAP |
| Certificador (tshark 4.2.2) | G0, **G1** e **G3** certificados; G4 não certificado (efeito `INCONSISTENT` em v5 e v6); G5/G6 bloqueados (exigem a campanha pareada) |
| Efeito na RAN | as duas fatias subiram ~25 % depois do Control (o teto de 20 % do SST 2 previa queda); a simulação terminou 71 s atrás do tempo real nesta estação de 4 CPUs, e o R7 acusa o SO 22.04 contra o 20.04 do lock |

A causa do `INCONSISTENT` não foi investigada: entram a base 22.04 do NORI, a calibração feita em outra estação e o atraso do tempo real com 4 CPUs (achados 73 e 75).

## 9. Ordem de subida: comando, espera e erros por item

Esta seção junta, item a item, a ordem de subida da bancada no k8s, o comando que sobe ou reinicia cada item, quanto esperar e os erros que aparecem. A ordem e as regras de reinício do RIC vêm de [04 §7.0](04_instalacao_e_operacao.md#70-sequência-de-implantação-manual-e-automatizada). Os tempos foram medidos nesta estação em 2026-12-01, depois de um `wsl --shutdown`. A estação tem 4 CPUs e 10 GB no WSL. Os comandos rodam no Ubuntu do WSL, a partir de `~/XApp-RDL-F1`, com `export KUBECONFIG=$HOME/.kube/config`.

### 9.1 Itens na ordem

A coluna "Espera medida" vai do início do contêiner até o pod ficar `Ready`. Numa estação maior, os tempos tendem a ser menores. O tempo do NORI depende da rede.

| Ordem | Item | Comando (subir ou reiniciar) | Espera medida | Pronto quando | Erros possíveis: sintoma → correção |
| --: | :-- | :-- | :-- | :-- | :-- |
| 0 | Sessão do Ubuntu no WSL | PowerShell: `wsl -d Ubuntu -- sleep infinity` (deixe aberto) | imediata | `wsl -l -v` mostra `Ubuntu Running` | **O cluster cai alguns segundos depois de cada comando.** Sem sessão aberta, o WSL desliga a distribuição: o systemd e o kubelet não a seguram. Mantenha a sessão aberta. **`Wsl/Service/E_UNEXPECTED` ao abrir o Ubuntu** → `wsl --shutdown` e abrir de novo. Isso derruba todas as distribuições, inclusive a `Ubuntu-20.04`. |
| 1 | Nó: containerd, kubelet e IP 10.250.0.10 (`k8s0`) | sobem com o systemd; à mão: `sudo systemctl restart k8s-node-ip kubelet` | containerd e kubelet cerca de 10 s depois da distribuição | `systemctl is-active containerd kubelet`; `ip -br addr show k8s0` | **`systemd-sysctl` em `failed` (`systemctl --failed`)** → inofensivo se `net.ipv4.ip_forward`, `net.bridge.bridge-nf-call-iptables` e `-ip6tables` estiverem em 1 (`cat /proc/sys/net/...`). **kubelet com `node "<nó>" not found`** → normal até o API server subir. |
| 2 | Plano de controle (etcd, kube-apiserver, controller-manager, scheduler; pods estáticos) | sobe com o kubelet | 12 a 17 s; o API respondeu cerca de 15 s depois de abrir a distribuição | `kubectl get --raw=/readyz` devolve `ok` | **`connection to the server 10.250.0.10:6443 was refused`** → esperar. Se passar de 1 min: `sudo crictl ps --name kube-apiserver`. Se a distribuição caiu, ver o item 0. **Script fala com o cluster errado** → os scripts escolhem o k3s quando o serviço `k3s` está ativo; exporte `KUBECONFIG=$HOME/.kube/config`. |
| 3 | Rede e serviços do cluster (Flannel, kube-proxy, kube-router, CoreDNS, local-path, metrics-server) | sobem sozinhos | 0 a 6 s; metrics-server, 21 s | `kubectl get pods -n kube-system -n kube-flannel` prontos; `kubectl top node` responde | **Flannel em `Error` logo depois do reinício** → some sozinho quando o API sobe. **`kubectl top`: `metrics not available yet`** → esperar 1 min. |
| 4 | DBaaS (Redis do RIC) | primeira vez: `bash scripts/deploy_ric.sh`; reinício: `kubectl -n ricplt rollout restart statefulset/statefulset-ricplt-dbaas-server` | 16 s | pod `statefulset-ricplt-dbaas-server-0` em 1/1 | **Volta vazio a cada reinício** (Redis sem persistência): somem os tipos de política A1 e o estado do RNIB. Refaça os itens 10 e 14. |
| 5 | AppMgr | `bash scripts/deploy_ric.sh` | pronto ao iniciar | pod 1/1 | xApp registrada sem pod: o RtMgr espera cerca de 12 s por ela a cada distribuição de rotas ([04 §7.0](04_instalacao_e_operacao.md#70-sequência-de-implantação-manual-e-automatizada)). |
| 6 | RtMgr (com o patch das rotas de ACK) | `bash scripts/deploy_ric.sh` | 16 s | pod 1/1; `sha256sum` do binário = `4e1527ff602f…` (§8) | **RtMgr reiniciado depois do E2Term:** E2 Setup Failure, com `E2TAddress doesn't exist` no log do RtMgr → reiniciar o E2Term (item 8). |
| 7 | E2Mgr, SubMgr e A1 Mediator | `bash scripts/deploy_ric.sh` | E2Mgr 11 s; SubMgr 38 s; A1 Mediator 31 s | pods 1/1 | **A1 Mediator com `Policy Type Not Found` e A1-PMS com `503 Service Unavailable from PUT .../a1mediator...`** → o DBaaS voltou vazio; ver o item 10. |
| 8 | E2Term | `kubectl -n ricplt rollout restart deploy/deployment-ricplt-e2term-alpha` e `kubectl -n ricplt rollout status deploy/deployment-ricplt-e2term-alpha --timeout=300s` | **174 s**, o mais lento do RIC | pod 1/1, iniciado depois do RtMgr | **E2Term iniciado antes do RtMgr** → `bash scripts/bancada_ordem.sh reparar`, que o reinicia. |
| 9 | Tabela de rotas no E2Term (12001 → E2Mgr) | automática (o RtMgr distribui) | cerca de 5 min depois do início do E2Term (2,4 min depois de ele ficar pronto) | `bancada_ordem.sh verificar`, passo 3 em `OK` | **NORI conectou antes da tabela:** o E2Term descarta o E2 Setup com `RMR_ERR_NOENDPT` para o tipo 12001 → esperar o passo 3 antes de rodar o NORI. |
| 10 | Tipos de política A1 no A1 Mediator (20000, 20001, 20002, 21000, 21001) | `$VENV/bin/python scripts/a1/register_policy_types.py --a1-url http://$(kubectl -n ricplt get svc service-ricplt-a1mediator-http -o jsonpath='{.spec.clusterIP}'):10000`. Também rodam no `deploy_a1pms.sh` e no `deploy_rapps.sh`. | imediato; o A1-PMS sincroniza a cada minuto | `GET http://a1pms.nonrtric:8081/a1-policy/v2/rics` mostra `ric1` com `"state":"AVAILABLE"` e os 6 tipos (estes 5 mais o 20008 do item 14) | **`.../bin/python: No such file or directory`** → o padrão dos scripts é `~/.venvs/xapp-rdl`, mas nesta estação o venv é `~/XApp-RDL-F1/.venv`. Use `VENV=$HOME/XApp-RDL-F1/.venv` (ou `PYTHON=...`). |
| 11 | A1-PMS (Non-RT RIC) | `bash scripts/smo/deploy_a1pms.sh`; reinício: `kubectl -n nonrtric rollout restart deploy/a1pms` | 22 s | pod 1/1 e `ric1` `AVAILABLE` (item 10) | **`ric1` em `UNAVAILABLE`, `Synchronization failure for ric: ric1`** → faltam tipos no A1 Mediator (itens 10 e 14). **`NullPointerException ... CgroupV2Subsystem`** → já tratado no chart (§7). |
| 12 | kpm-probe (RDL-N1 + RDL-N2) | `RDL_LEVEL=N12 bash scripts/deploy_kpm_probe.sh -f deploy/helm/xapp-kpm-probe/values-rdl-pods.yaml` | 77 s | pod 1/1 e evento `rmr_ready` no `/data/logs/kpm_probe_events.jsonl` | **Sonda de prontidão com `503` no primeiro minuto** → normal (venv do volume e RMR subindo). **`run_nori_scenario.sh` para com código 3 ("não está pronta em modo catalog")** → rode com `RC_MODE=xapps` (§8.1). |
| 13 | xApps proponentes (11 pods) | `bash scripts/deploy_xapps.sh` | 60 a 71 s cada | pods 1/1; `bancada_ordem.sh verificar`, passo 4 em `OK` | **`FALHA xapp-<nome> subiu antes do RtMgr`** (depois de um reinício do WSL, o kubelet sobe tudo de uma vez; em 2026-12-01 foi a `xapp-qslice`) → `bash scripts/bancada_ordem.sh reparar`, cerca de 25 s por xApp. |
| 14 | TS original e pod AD/QP (tipo 20008) | `TS_BUNDLE_DIR=... bash scripts/deploy_ts_original.sh`; reinício do AD/QP: `kubectl -n ricxapp rollout restart deploy/xapp-ts-adqp` | TS pronto ao iniciar; AD/QP 71 s | o tipo `20008` aparece no A1-PMS | **20008 ausente** (o AD/QP registra o tipo ao subir; se subiu antes do DBaaS, o registro se perde) → reiniciar o AD/QP. |
| 15 | rApps (GreenRAN ResourceOptimizer e governança) | `bash scripts/deploy_rapps.sh`; reinício: `kubectl -n nonrtric rollout restart deploy/rapp-governance deploy/rapp-greenran-optimizer` | cerca de 20 s depois de o A1-PMS ver o `ric1` | pods 1/1; log com `A1-PMS ...: HTTP 200` | **`CrashLoopBackOff` com `HTTP 423 ... Near-RT RIC: is not operational, id: ric1, state: UNAVAILABLE`** → itens 10 e 14, depois `rollout restart`. Sem o restart, o backoff pode levar até 5 min para tentar de novo. |
| 16 | Neo4j e exportação do grafo (CronJob a cada minuto) | `bash scripts/implantar_servidor.sh grafo` | Neo4j 31 s | job `kg-neo4j-export-*` em `Completed`, com `"status": "OK"` no log | **`URLError: <urlopen error timed out>`** → a kpm-probe ainda não está pronta; passa sozinho no minuto seguinte. |
| 17 | NORI (ns-3 + 5G-LENA + NORI) | primeira vez: `bash scripts/implantar_servidor.sh nori`; depois sobe sozinho | **a cada reinício do pod**, refaz `apt-get update` e `apt-get install`, porque o sistema de arquivos do contêiner não persiste. As compilações são puladas pelos *stamps* no volume. Em 2026-12-01, o `apt-get update` levou 20 min 15 s (49,8 MB a 41 kB/s, pelo espelho `br.archive.ubuntu.com`), e o `apt-get install` veio depois. Com o cache do apt no volume (PR #9, `/workspace/apt-cache`), só o primeiro início baixa tudo. | `kubectl -n ricsim exec deploy/nori-ns3 -- test -f /workspace/READY && echo pronto` | **Log parado em `Get:` por muitos minutos** → rede lenta até o espelho; ver §5 (espelho e tempo limite do apt). **Parado em `add-apt-repository`** → PPA inacessível; use `NORI_IMAGE=ubuntu:22.04 NORI_GCC11=distro` (§7). |
| 18 | Verificação final | `bash scripts/bancada_ordem.sh verificar` | 5 s | código 0 | **Código 1** → o próprio script diz qual passo falhou; `reparar` corrige o RIC e as xApps. O `run_nori_scenario.sh` para com código 5 se a bancada estiver fora de ordem. |

Descrição: uma linha por item da bancada, na ordem de subida. A coluna de erros traz o sintoma visto no log ou no `kubectl` e a correção.

### 9.2 Depois de reiniciar o WSL

Com o WSL reiniciado, o kubelet sobe tudo de uma vez e não segue ordem nenhuma. Em 2026-12-01, o DBaaS subiu 11 s depois do RtMgr e do A1 Mediator, e uma xApp subiu antes do RtMgr. Sequência para voltar a uma bancada pronta:

1. No PowerShell, abra e deixe aberta a sessão: `wsl -d Ubuntu -- sleep infinity` (item 0).
2. No Ubuntu, espere o API server (cerca de 15 s) e os pods do RIC e das xApps (cerca de 3,5 min; o E2Term é o último):

   ```bash
   export KUBECONFIG=$HOME/.kube/config
   until kubectl get --raw=/readyz >/dev/null 2>&1; do sleep 5; done
   kubectl get pods -A | grep -vE 'Running|Completed'
   ```

3. Corrija a ordem do RIC e das xApps (item 13):

   ```bash
   bash scripts/bancada_ordem.sh reparar
   ```

4. Recrie os tipos A1, que o DBaaS perdeu (itens 10 e 14), e reinicie os rApps (item 15):

   ```bash
   export VENV=$HOME/XApp-RDL-F1/.venv
   A1_IP=$(kubectl -n ricplt get svc service-ricplt-a1mediator-http -o jsonpath='{.spec.clusterIP}')
   $VENV/bin/python scripts/a1/register_policy_types.py --a1-url http://$A1_IP:10000
   kubectl -n ricxapp rollout restart deploy/xapp-ts-adqp
   kubectl -n ricxapp rollout status deploy/xapp-ts-adqp --timeout=600s
   kubectl -n nonrtric rollout restart deploy/rapp-governance deploy/rapp-greenran-optimizer
   ```

5. Espere o NORI (item 17). Ele é o último e o mais demorado:

   ```bash
   kubectl -n ricsim logs -f deploy/nori-ns3          # Ctrl+C quando aparecer o READY
   kubectl -n ricsim exec deploy/nori-ns3 -- test -f /workspace/READY && echo pronto
   ```

6. Confira tudo antes de simular (item 18):

   ```bash
   bash scripts/bancada_ordem.sh verificar
   ```

Sem o NORI, os passos 2 a 4 somam cerca de 7 min de espera em 2026-12-01. O NORI levou mais de 20 min só no `apt-get update`.

### 9.3 Folga para mais xApps

Medição de 2026-12-01, com a bancada completa (13 xApps, RIC, A1-PMS, Neo4j, rApps) e o NORI ainda sem simulação:

| Recurso | Alocável | Pedido (*requests*) | Limite (*limits*) | Uso real |
| :-- | --: | --: | --: | --: |
| CPU | 4 | 2,865 (71 %) | 1 (25 %) | 0,46 (11 %) |
| Memória | 9,6 GiB | 3,8 GiB (39 %) | 9,2 GiB (95 %) | 2,9 GiB (29 %) |

Descrição: totais do nó (`kubectl describe node` e `kubectl top node`).

- **Cada xApp proponente** pede 20m de CPU e 64 Mi de memória, com limite de 192 Mi, e usa cerca de 46 Mi parada. Pelos pedidos, cabem dezenas de xApps a mais.
- **O que limita de fato é a CPU durante a simulação.** Com 4 CPUs, a execução `nori_S8_B3_seed9401` terminou 71 s atrás do tempo real (§8.1). Cada xApp nova tira CPU do ns-3 quando processa KPM.
- **A soma dos limites de memória já chega a 95 % do nó.** Se várias xApps chegarem perto do limite ao mesmo tempo, o kernel começa a matar processos por falta de memória. Ao acrescentar xApps, acompanhe `kubectl top pods -A` durante uma execução, ou reduza os limites.
