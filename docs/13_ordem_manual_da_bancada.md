# 13 — Ordem de subida da bancada, componente por componente

Este guia faz à mão o que o [`bancada_ordem.sh`](../scripts/bancada_ordem.sh) faz sozinho: para tudo, sobe cada componente na ordem e confere cada um antes do seguinte.

- **Quando usar:** depois de reiniciar o WSL ou o cluster, quando o `reparar` não resolve, ou para achar em qual componente está o defeito.
- **O que ele supõe:** tudo já foi instalado. Para instalar pela primeira vez, siga o [04 §7.7.2](04_instalacao_e_operacao.md#772-opção-manual).
- **Regra única:** só passe ao próximo componente quando o sinal de pronto aparecer.
- **Não use com uma simulação rodando.** Parar qualquer um destes componentes invalida a execução.

```mermaid
flowchart LR
  D["1. DBaaS"] --> A["2. AppMgr"] --> R["3. RtMgr"] --> S["4. SubMgr"] --> M["5. A1 Mediator"] --> E["6. E2Mgr"] --> T["7. E2Term"] --> K["8. kpm-probe (RDL)"] --> X["9. xApps, uma por vez"] --> N["10. A1-PMS e rApps"] --> NO["11. NORI"] --> V["12. Conferência"]
```

## Por que a ordem importa

| Regra | O que acontece se for quebrada |
| :-- | :-- |
| DBaaS antes de todos | os componentes sobem sem o estado do RIC (nós E2, assinaturas e tipos A1) |
| RtMgr antes do E2Term | o RtMgr não conhece o E2Term, e o NORI recebe `E2 Setup Failure` |
| E2Mgr antes do E2Term | o E2Term fica preso à ligação antiga, e o E2 Setup não chega ao E2Mgr ([achado 99](07_certificacao_e_achados.md)) |
| RtMgr antes da RDL e das xApps | elas ficam sem a tabela de rotas |
| xApps **uma por vez** | quando muitas se registram juntas, o RtMgr pode perder as confirmações de rota e não se recupera sozinho (achado 109) |
| No AppMgr, só xApps com pod | o RtMgr espera cerca de 12 s por xApp ausente a cada envio de rotas |
| NORI por último | sem a rota do E2 Setup, o E2Term descarta o pedido (`RMR_ERR_NOENDPT`) |

Descrição: as dependências entre os componentes e o defeito que cada uma evita.

## Preparação

Rode no Ubuntu, na raiz do repositório, e use o **mesmo terminal** até o fim, porque os passos usam estas variáveis e funções:

```bash
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml     # no Kubernetes (kubeadm): $HOME/.kube/config
export NORI=nori3                               # nori-ns3 para a bancada anterior
export VENV=$HOME/.venvs/xapp-rdl               # o ambiente Python do projeto nesta máquina

sobe()  { kubectl -n "$1" scale "deploy/$2" --replicas=1 && kubectl -n "$1" rollout status "deploy/$2" --timeout=300s; }
para()  { kubectl -n "$1" scale "deploy/$2" --replicas=0; }
e2mgr() { kubectl -n ricplt exec deploy/deployment-ricplt-e2mgr -- curl -s "$@"; }   # curl de dentro do cluster
rotas() { kubectl -n ricplt logs deploy/deployment-ricplt-rtmgr --since="${1:-150s}" | grep 'Routes to Endpoint'; }
```

No WSL, deixe também uma janela do PowerShell aberta com `wsl -d Ubuntu -- sleep infinity`. Sem nenhuma sessão, o WSL desliga em poucos minutos e leva o cluster junto.

## 0. Parar tudo

**Confirme que nada está simulando.** O comando não deve imprimir nenhuma linha:

```bash
kubectl -n ricsim exec deploy/$NORI -- ps -eo stat=,args= | grep -E 'nori-rc|nori-rdl|nori-nli|ns3 run' | grep -v '^Z' | grep -v grep
```

**Anote as xApps que estão no ar**, para subir as mesmas depois:

```bash
XAPPS=$(kubectl -n ricxapp get deploy --no-headers | awk '$2 !~ /^0/ && $1 != "kpm-probe" {print $1}'); echo "$XAPPS"
```

**Pare quem usa RMR**, das xApps para dentro. O DBaaS e o AppMgr continuam no ar:

```bash
for x in $XAPPS kpm-probe; do para ricxapp $x; done
for c in e2term-alpha submgr e2mgr a1mediator rtmgr; do para ricplt deployment-ricplt-$c; done
```

**Espere os pods sumirem.** Um pod antigo ainda vivo pode derrubar o novo com `Too many open files`:

```bash
kubectl -n ricplt get pods      # devem restar só o dbaas-server e o appmgr
kubectl -n ricxapp get pods     # nenhuma das xApps anotadas, nem a kpm-probe
```

## 1. DBaaS

Guarda o estado do RIC. Não o reinicie se ele já estiver pronto.

```bash
kubectl -n ricplt rollout status statefulset/statefulset-ricplt-dbaas-server --timeout=300s
kubectl -n ricplt exec statefulset-ricplt-dbaas-server-0 -- redis-cli ping
```

**Pronto quando:** responde `PONG`.

## 2. AppMgr

Registra as xApps. Não o reinicie se ele já estiver pronto.

```bash
kubectl -n ricplt rollout status deploy/deployment-ricplt-appmgr --timeout=300s
```

**Pronto quando:** `successfully rolled out`.

## 3. RtMgr

Distribui a tabela de rotas a todos os outros. Por isso vem primeiro.

```bash
sobe ricplt deployment-ricplt-rtmgr
```

**Pronto quando:** o pod está em 1/1. Um reinício logo no começo é normal: o RtMgr desiste se o E2Mgr demora a responder e sobe de novo.

## 4. SubMgr

Cuida das assinaturas de KPM.

```bash
sobe ricplt deployment-ricplt-submgr
```

**Pronto quando:** `successfully rolled out`.

## 5. A1 Mediator

Recebe as políticas do Non-RT RIC.

```bash
sobe ricplt deployment-ricplt-a1mediator
```

**Pronto quando:** `successfully rolled out`. Os tipos de política são conferidos no passo 10.

## 6. E2Mgr

Aceita ou recusa os nós E2.

```bash
sobe ricplt deployment-ricplt-e2mgr
e2mgr -o /dev/null -w '%{http_code}\n' http://localhost:3800/v1/health
```

**Pronto quando:** responde `200`.

## 7. E2Term

É a porta de entrada do NORI. É o mais lento: pode levar de 3 a 5 min até aceitar a tabela.

```bash
sobe ricplt deployment-ricplt-e2term-alpha
```

**Pronto quando** as três conferências passam:

```bash
# a) o E2Mgr o conhece: a lista não pode vir vazia ([])
e2mgr http://localhost:3800/v1/e2t/list; echo

# b) ele aceitou a tabela do RtMgr: devem aparecer duas linhas, a 12001 e a 1102
kubectl -n ricplt exec deploy/deployment-ricplt-e2term-alpha -- sh -c 'grep -E "mse\|(12001|1102)\|-1\|" "${RMR_SEED_RT:-router.txt}.stash"'

# c) o RMR dele está pronto: deve aparecer uma linha
kubectl -n ricplt logs deploy/deployment-ricplt-e2term-alpha | grep -m1 'stop sending E2_TERM_INIT'
```

Se a conferência (b) falhar por mais de 4 min, volte ao passo 0. Recriar só o E2Term não basta quando o defeito está no RtMgr (achado 105). O log do E2Term gira: em um pod que já está no ar há muito tempo, a linha (c) pode ter sido descartada.

## 8. kpm-probe (RDL)

É o pod da RDL. Vem antes das xApps, que mandam as propostas a ele.

```bash
sobe ricxapp kpm-probe
rotas 70s | grep kpm-probe-rmr | tail -1
```

**Pronto quando:** o pod está em 1/1 (cerca de 80 s) e a linha termina com `Route Update Status: OK`. O RtMgr reenvia a tabela a cada 60 s; repita o segundo comando até ela aparecer.

## 9. xApps, uma por vez

Repita para cada xApp anotada no passo 0. **Não suba a seguinte antes do `OK` da anterior.**

```bash
X=xapp-qslice                                   # uma de $XAPPS
sobe ricxapp $X
rotas 70s | grep -- "-$X-rmr" | tail -1         # repita até terminar com OK
```

Ou deixe o terminal esperar por você, na mesma ordem:

```bash
for X in $XAPPS; do
  T=$(date -u +%Y-%m-%dT%H:%M:%SZ); sobe ricxapp $X; OK=nao
  for i in $(seq 30); do
    sleep 3
    if kubectl -n ricplt logs deploy/deployment-ricplt-rtmgr --since-time=$T | grep -- "-$X-rmr" | grep 'Status: OK' >/dev/null; then OK=sim; break; fi
  done
  echo "$X confirmada: $OK"; [ $OK = sim ] || break
done
```

**Pronto quando** as duas conferências passam:

```bash
# a) o último envio a cada destino terminou em OK: não deve imprimir nada
rotas 150s | sed -E 's/.*Endpoint: ([^ ]+) (.*)/\1 \2/' | awk '{u[$1]=$0} END {for (d in u) if (u[d] !~ /Status: OK/) print "SEM OK:", d}'

# b) o AppMgr lista só xApps com pod: não deve imprimir nada
diff <(e2mgr http://service-ricplt-appmgr-http.ricplt:8080/ric/v1/xapps | python3 -c 'import json,sys; print("\n".join(sorted(x["name"] for x in json.load(sys.stdin) if x.get("instances"))))') \
     <(kubectl -n ricxapp get deploy --no-headers | awk '$2 !~ /^0/ {print $1}' | sort)
```

**Se aparecer `successful` sem o `OK`:** o RtMgr se perdeu. Esperar não adianta; volte ao passo 0.

## 10. A1-PMS e rApps

Só se a bancada tiver o laço Non-RT.

```bash
sobe nonrtric a1pms
e2mgr http://service-ricplt-a1mediator-http.ricplt:10000/A1-P/v2/policytypes; echo
```

**Tipos esperados:** 20000, 20001, 20002, 21000 e 21001. O 20008 só existe quando o pod `xapp-ts-adqp` está no ar. Se faltar algum dos cinco:

```bash
A1_IP=$(kubectl -n ricplt get svc service-ricplt-a1mediator-http -o jsonpath='{.spec.clusterIP}')
$VENV/bin/python scripts/a1/register_policy_types.py --a1-url http://$A1_IP:10000
```

Se faltar o 20008: `kubectl -n ricxapp rollout restart deploy/xapp-ts-adqp`.

Espere o `ric1` ficar disponível (até 3 min) e só então suba os rApps:

```bash
e2mgr http://a1pms.nonrtric:8081/a1-policy/v2/rics; echo      # deve mostrar "state":"AVAILABLE"
sobe nonrtric rapp-ro
sobe nonrtric rapp-go
```

**Pronto quando:** `ric1` está em `AVAILABLE` e os dois rApps estão em 1/1. Se um rApp já estava no ar e falhando, use `kubectl -n nonrtric rollout restart deploy/<rapp>`.

## 11. NORI

Só se conecta ao E2Term quando uma simulação começa. Por isso o pod pode ter ficado no ar desde o passo 0.

```bash
sobe ricsim $NORI
kubectl -n ricsim exec deploy/$NORI -- test -f /workspace/READY && echo pronto
```

**Pronto quando:** imprime `pronto`. Depois de um reinício do pod, leva cerca de 13 min no notebook. Se não imprimir, acompanhe com `kubectl -n ricsim logs -f deploy/$NORI`.

Com rádio real, este passo é ligar o agente E2 do gNB ([04 §7.7.3](04_instalacao_e_operacao.md#773-ran-real)).

## 12. Conferência final

```bash
bash scripts/bancada_ordem.sh verificar
```

**Pronto quando:** termina com `bancada em ordem` e código 0. Este comando só lê. Só rode uma simulação depois dele.

## Se só um componente reiniciou

| Reiniciou | O que refazer |
| :-- | :-- |
| DBaaS | conferir os tipos A1 (passo 10) e depois a lista de E2T (passo 7a); se algo faltar, tudo a partir do passo 0 |
| RtMgr | tudo a partir do passo 0 |
| E2Mgr | só o E2Term (`para`, esperar o pod sumir e passo 7) |
| E2Term | esperar as três conferências do passo 7 |
| Uma xApp | só ela (passo 9) |
| SubMgr ou A1 Mediator | rodar o `verificar`; se faltar confirmação de rota, tudo a partir do passo 0 |
| WSL ou cluster inteiro | esperar os pods voltarem e refazer tudo a partir do passo 0 |

Descrição: o menor caminho de volta para cada reinício. Na dúvida, comece do passo 0.

## O que o script faz em cada comando

| Comando | O que faz | Passos deste guia |
| :-- | :-- | :-- |
| `verificar` | só lê | as conferências dos passos 1 a 11 |
| `reparar` | recria o E2Term se preciso; reinicia as xApps mais antigas que o RtMgr; refaz os tipos A1 e os rApps parados | 7, 9 e 10 |
| `recriar` | recria o RtMgr e chama o `reparar` | 3, 7, 9 e 10 |
| `recriar-rmr` | recria RtMgr, SubMgr, A1 Mediator e E2Mgr, um de cada vez, e chama o `reparar` | 3 a 7, 9 e 10 |

Descrição: os comandos do script e os passos equivalentes.

**Diferença que importa:** no script, as xApps reiniciam todas juntas. Em 2026-12-23, com oito xApps e a `kpm-probe`, isso fez o RtMgr se perder em duas recriações seguidas; subindo uma por vez, as nove confirmaram na primeira tentativa. Até o script ser corrigido, com muitas xApps prefira este guia.

## Conferências do `verificar` e o passo correspondente

| Conferência | Passo | O que fazer se falhar |
| :-- | :-: | :-- |
| 1. Plataforma pronta | 1 a 7 | subir o que faltar, na ordem |
| 2. E2Term depois do RtMgr | 7 | recriar o E2Term |
| 2b. E2Term registrado no E2Mgr | 7a | recriar o E2Term |
| 2c. E2Term depois do E2Mgr | 7 | recriar o E2Term |
| 3 e 3c. Tabela enviada e aceita | 7b | esperar 4 min; se continuar, passo 0 |
| 3b. RMR do E2Term pronto | 7c | esperar 3 min; se continuar, recriar o E2Term |
| 4. xApps registradas e com pod | 9b | reiniciar a xApp apontada |
| 4b. Rotas confirmadas | 9a | esperar 2 min; se continuar, passo 0 |
| 5. NORI pronto e parado | 11 | esperar o `READY` ou o fim da simulação |
| 6. Laço Non-RT | 10 | registrar os tipos e reiniciar o rApp parado |

Descrição: onde agir para cada falha apontada pelo `verificar`.

## O que foi testado

Em 2026-12-23, no k3s do notebook: a sintaxe de todos os blocos e os comandos que só leem, com a bancada no ar. As paradas e subidas não foram executadas a partir deste texto, porque havia uma campanha rodando. A mesma sequência, dos passos 0 e 3 a 9, foi feita nesse dia pelo roteiro da campanha e deixou a bancada em ordem.
