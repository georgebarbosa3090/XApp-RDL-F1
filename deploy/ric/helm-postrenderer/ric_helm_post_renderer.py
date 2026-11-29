#!/usr/bin/env python3
"""
Pós-renderizador Helm para os charts ric-dep da Release I em Kubernetes >= 1.22 (k3s 1.26).

Os charts da Release I ainda usam APIs removidas no Kubernetes 1.22:
  - rbac.authorization.k8s.io/v1beta1 -> trocado por rbac.authorization.k8s.io/v1 (mesmo esquema);
  - Ingress networking.k8s.io/v1beta1 -> removido: só expõe as APIs pelo Kong, que não é implantado
    e não participa da cadeia E2 (os componentes se falam por Services internos e RMR).
Os charts oficiais não são alterados. Cada alteração é registrada em stderr.

RtMgr com patch (docs/21 §6.1): com RIC_RTMGR_BINARY apontando para o binário compilado por
deploy/ric/rtmgr-rdl/build_rtmgr_rdl.sh, o Deployment do RtMgr continua com a imagem oficial 0.9.6 e
recebe esse binário montado sobre /rtmgr (hostPath, só leitura). O sha256 dele vai numa anotação do
pod, para o Kubernetes recriar o pod quando o binário mudar. Sem a variável, nada muda.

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


def transform(manifest: str):
    kept, log = [], []
    rtmgr_binary = os.environ.get("RIC_RTMGR_BINARY", "").strip()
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
