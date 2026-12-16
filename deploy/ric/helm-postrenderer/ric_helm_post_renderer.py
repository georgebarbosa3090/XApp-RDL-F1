#!/usr/bin/env python3
"""
Pós-renderizador Helm para os charts ric-dep da Release I em Kubernetes >= 1.22 (k3s 1.26).

Os charts da Release I ainda usam APIs removidas no Kubernetes 1.22:
  - rbac.authorization.k8s.io/v1beta1 -> trocado por rbac.authorization.k8s.io/v1 (mesmo esquema);
  - Ingress networking.k8s.io/v1beta1 -> removido: só expõe as APIs pelo Kong, que não é implantado
    e não participa da cadeia E2 (os componentes se falam por Services internos e RMR).
Os charts oficiais não são alterados. Cada alteração é registrada em stderr.

RtMgr com patch (docs/01 §B.6.1): com RIC_RTMGR_BINARY apontando para o binário compilado por
deploy/ric/rtmgr-rdl/build_rtmgr_rdl.sh, o Deployment do RtMgr continua com a imagem oficial 0.9.6 e
recebe esse binário montado sobre /rtmgr (hostPath, só leitura). O sha256 dele vai numa anotação do
pod, para o Kubernetes recriar o pod quando o binário mudar. Sem a variável, nada muda.

E2Term com leitura de mensagens SCTP inteiras: com RIC_E2TERM_SCTP_LIB apontando para a biblioteca compilada por
deploy/ric/e2term-rdl/compilar.sh, o Deployment do E2Term continua com a imagem oficial e a carrega com LD_PRELOAD.
Sem ela, o KPM com muitos UEs chega em partes e o E2Term descarta a Indication. Sem a variável, nada muda.

DBaaS persistente (gate GA1, docs/07): com RIC_DBAAS_PERSIST_SIZE (ex.: 1Gi), o StatefulSet do DBaaS
(modo autônomo) ganha um PVC em /data (volumeClaimTemplates; StorageClass padrão do cluster ou
RIC_DBAAS_STORAGECLASS), o redis.conf passa a ser lido de /conf e o AOF é ligado (appendonly yes,
appendfsync everysec). Assim os tipos e as políticas A1, o RNIB e o estado da RDL sobrevivem ao
reinício do pod. Sem a variável, nada muda (chart oficial: Redis sem disco).

Empacotado como plugin postrenderer/v1 do Helm 4 (plugin.yaml ao lado), usado por
scripts/deploy_ric.sh:
  helm plugin install deploy/ric/helm-postrenderer
  helm upgrade --install ... --post-renderer ric-k8s122
Só usa a biblioteca padrão (roda com o python3 do sistema).
"""

import hashlib
import os
import re
import sys

RBAC_OLD = "rbac.authorization.k8s.io/v1beta1"
RBAC_NEW = "rbac.authorization.k8s.io/v1"
RTMGR_DEPLOYMENT = "deployment-ricplt-rtmgr"
E2TERM_DEPLOYMENT = "deployment-ricplt-e2term-alpha"
E2TERM_LIB = "/opt/rdl/leitura_sctp.so"
DBAAS_STATEFULSET = "statefulset-ricplt-dbaas-server"
DBAAS_CONFIGMAP = "configmap-ricplt-dbaas-config"


def _one_match(pattern: str, body: str, what: str) -> "re.Match":
    found = list(re.finditer(pattern, body, re.MULTILINE))
    if len(found) != 1:
        print(f"[post-renderer] ERRO: {what} encontrado {len(found)} vezes no Deployment do RtMgr", file=sys.stderr)
        raise SystemExit(1)
    return found[0]


def _prepend_list_item(body: str, key: str, item: list, what: str) -> str:
    """Põe ``item`` (linhas, a primeira sem o "- ") como primeiro elemento da lista ``key:``.

    O recuo vem do primeiro elemento já existente: o Helm 4 reformata o YAML antes do pós-renderizador
    (listas sem recuo extra), então o recuo do chart renderizado não vale.
    """
    m = _one_match(rf"^[ ]*{key}:\n([ ]*)- ", body, what)
    ind = m.group(1)
    text = f"{ind}- {item[0]}\n" + "".join(f"{ind}  {line}\n" for line in item[1:])
    return body[:m.start(1)] + text + body[m.start(1):]


def mount_rtmgr_binary(body: str, path: str):
    """Monta o binário do RtMgr com patch sobre /rtmgr no Deployment oficial."""
    with open(path, "rb") as fh:
        sha = hashlib.sha256(fh.read()).hexdigest()
    m = _one_match(r"^  template:\n([ ]*)metadata:\n", body, "template.metadata")
    ind = m.group(1)
    body = (body[:m.end()] + f"{ind}  annotations:\n{ind}    rdl.oran/rtmgr-binary-sha256: \"{sha}\"\n"
            + body[m.end():])
    body = _prepend_list_item(body, "volumeMounts",
                              ["mountPath: /rtmgr", "name: rtmgr-rdl-binary", "readOnly: true"], "volumeMounts")
    body = _prepend_list_item(body, "volumes",
                              ["name: rtmgr-rdl-binary", "hostPath:", f"  path: {path}", "  type: File"], "volumes")
    return body, sha


def preload_e2term_lib(body: str, path: str):
    """Carrega a biblioteca de leitura SCTP no E2Term oficial (LD_PRELOAD, hostPath só leitura)."""
    with open(path, "rb") as fh:
        sha = hashlib.sha256(fh.read()).hexdigest()
    m = _one_match(r"^  template:\n([ ]*)metadata:\n", body, "template.metadata")
    ind = m.group(1)
    body = (body[:m.end()] + f"{ind}  annotations:\n{ind}    rdl.oran/e2term-sctp-lib-sha256: \"{sha}\"\n"
            + body[m.end():])
    body = _prepend_list_item(body, "env", ["name: LD_PRELOAD", f"value: {E2TERM_LIB}"], "env")
    body = _prepend_list_item(body, "volumeMounts",
                              [f"mountPath: {E2TERM_LIB}", "name: e2term-sctp-lib", "readOnly: true"], "volumeMounts")
    body = _prepend_list_item(body, "volumes",
                              ["name: e2term-sctp-lib", "hostPath:", f"  path: {path}", "  type: File"], "volumes")
    return body, sha


def persist_dbaas_statefulset(body: str, size: str, storage_class: str) -> str:
    """DBaaS (modo autônomo) com volume persistente em /data; o redis.conf passa para /conf.

    O chart oficial monta o ConfigMap (só leitura) no próprio /data, o "dir" do Redis: não há onde
    gravar o AOF. Aqui o ConfigMap vai para /conf e /data vira um PVC do volumeClaimTemplates.
    """
    m = _one_match(r"^([ ]*)- /data/redis\.conf$", body, "args /data/redis.conf")
    body = body[:m.start()] + f"{m.group(1)}- /conf/redis.conf" + body[m.end():]
    m = _one_match(r"^([ ]*)- mountPath: /data\n\1  name: config$", body, "volumeMount config em /data")
    ind = m.group(1)
    body = (body[:m.start()] + f"{ind}- mountPath: /conf\n{ind}  name: config\n{ind}  readOnly: true\n"
            f"{ind}- mountPath: /data\n{ind}  name: data" + body[m.end():])
    sc = f"      storageClassName: {storage_class}\n" if storage_class else ""
    vct = ("  volumeClaimTemplates:\n  - metadata:\n      name: data\n    spec:\n"
           "      accessModes:\n      - ReadWriteOnce\n" + sc +
           f"      resources:\n        requests:\n          storage: {size}\n")
    m = _one_match(r"^spec:\n", body, "spec")
    return body[:m.end()] + vct + body[m.end():]


def persist_dbaas_config(body: str) -> str:
    """Liga o AOF no redis.conf do DBaaS (appendonly yes, fsync a cada segundo).

    O Helm 4 reformata o YAML: o redis.conf pode vir como bloco literal ou como string entre aspas
    com "\\n" escapados; os dois formatos são tratados.
    """
    quoted = r'(?m)^  redis\.conf: ".*\\nappendonly no\\n.*"$'
    if re.search(quoted, body):
        return body.replace("\\nappendonly no\\n", "\\nappendonly yes\\nappendfsync everysec\\n", 1)
    m = _one_match(r"^([ ]*)appendonly no$", body, "appendonly no")
    ind = m.group(1)
    return body[:m.start()] + f"{ind}appendonly yes\n{ind}appendfsync everysec" + body[m.end():]


def transform(manifest: str):
    kept, log = [], []
    rtmgr_binary = os.environ.get("RIC_RTMGR_BINARY", "").strip()
    e2term_lib = os.environ.get("RIC_E2TERM_SCTP_LIB", "").strip()
    dbaas_size = os.environ.get("RIC_DBAAS_PERSIST_SIZE", "").strip()
    dbaas_sc = os.environ.get("RIC_DBAAS_STORAGECLASS", "").strip()
    for doc in re.split(r"(?m)^---[ \t]*$", manifest):
        body = doc.strip("\n")
        if not body.strip():
            continue
        kind = re.search(r"(?m)^kind:\s*(\S+)", body)
        name = re.search(r"(?m)^  name:\s*(\S+)", body)
        label = f"{kind.group(1) if kind else '?'}/{name.group(1) if name else '?'}"
        if kind and kind.group(1) == "Ingress":
            log.append(f"removido {label} (Ingress v1beta1; Kong não implantado)")
            continue
        if RBAC_OLD in body:
            body = body.replace(RBAC_OLD, RBAC_NEW)
            log.append(f"apiVersion {RBAC_OLD} -> {RBAC_NEW} em {label}")
        if rtmgr_binary and kind and kind.group(1) == "Deployment" and name and name.group(1) == RTMGR_DEPLOYMENT:
            body, sha = mount_rtmgr_binary(body, rtmgr_binary)
            log.append(f"binário do RtMgr com patch montado sobre /rtmgr em {label} (sha256 {sha[:12]})")
        if e2term_lib and kind and kind.group(1) == "Deployment" and name and name.group(1) == E2TERM_DEPLOYMENT:
            body, sha = preload_e2term_lib(body, e2term_lib)
            log.append(f"leitura SCTP inteira carregada em {label} (sha256 {sha[:12]})")
        if dbaas_size and kind and name and name.group(1) == DBAAS_STATEFULSET and kind.group(1) == "StatefulSet":
            if re.search(r"(?m)^[ ]*- /data/conf/redis\.conf$", body):
                log.append(f"AVISO: {label} em alta disponibilidade; persistência não aplicada")
            else:
                body = persist_dbaas_statefulset(body, dbaas_size, dbaas_sc)
                log.append(f"PVC de {dbaas_size} em /data e redis.conf em /conf em {label}")
        if dbaas_size and kind and name and name.group(1) == DBAAS_CONFIGMAP and kind.group(1) == "ConfigMap":
            if "sentinel.conf" in body:
                log.append(f"AVISO: {label} em alta disponibilidade; AOF não ligado")
            else:
                body = persist_dbaas_config(body)
                log.append(f"AOF ligado (appendonly yes, appendfsync everysec) em {label}")
        kept.append(body)
    return "".join(f"---\n{b}\n" for b in kept), log


def main() -> int:
    out, log = transform(sys.stdin.read())
    for line in log:
        print(f"[post-renderer] {line}", file=sys.stderr)
    sys.stdout.write(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
