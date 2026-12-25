# syntax=docker/dockerfile:1
# Autor: George Barbosa
# NORI v3.00 já compilado com os patches de deploy/helm/nori-ns3/files/patches-v3, para o chart nori-ns3.
# A compilação é a do entrypoint.sh do chart: a imagem e a bancada compilada no cluster seguem a mesma receita.
# Uso (raiz do repositório): docker build -f docker/nori/Dockerfile -t nori-rdl deploy/helm/nori-ns3/files
FROM ubuntu:24.04

ARG NORI_COMMIT=736914c3d40384016a68203815fda318e017af6c
ARG NS3_COMMIT=d2add90b452d600cfb4859baed8e9ea633519447
ARG NR_COMMIT=cedceadda17392c90587fb9400eb9b1f8c236713
ARG E2SIM_COMMIT=da6f82f286cdbb38af1178f82f85877b12c2f85b
ARG ASN1C_COMMIT=8b8028a80aa8f5545dfcaa9d357150ac0c475f70
ARG BUILD_JOBS=2
ARG VERSAO=local

# release: as otimizações do optimized (-O3, sem asserts nem log), mas sem -march=native, que prenderia o programa ao
# processador de quem compilou
ENV BUILD_PROFILE=release ENABLE_EXAMPLES=true GCC11_SOURCE=imagem NORI_VARIANTE_S8=false NORI_IMAGEM=${VERSAO} \
    NORI_REPO=https://github.com/lasseufpa/nori.git NORI_COMMIT=${NORI_COMMIT} \
    NS3_REPO=https://gitlab.com/nsnam/ns-3-dev.git NS3_COMMIT=${NS3_COMMIT} \
    NR_REPO=https://gitlab.com/cttc-lena/nr.git NR_COMMIT=${NR_COMMIT} \
    E2SIM_REPO=https://gerrit.o-ran-sc.org/r/sim/e2-interface E2SIM_COMMIT=${E2SIM_COMMIT} \
    ASN1C_REPO=https://github.com/nokia/asn1c.git ASN1C_COMMIT=${ASN1C_COMMIT}

COPY entrypoint.sh run.sh inicio_imagem.sh patches-v3/ /scripts/

# Os fontes já com os patches ficam na imagem (GPL-2.0); saem o histórico do git, os objetos e o cache do apt
RUN NORI_SO_COMPILA=true BUILD_JOBS=${BUILD_JOBS} bash /scripts/entrypoint.sh \
 && find /workspace -name '*.o' -delete \
 && find /workspace -name .git -prune -exec rm -rf {} + \
 && rm -rf /workspace/apt-cache /workspace/runs/* /etc/apt/apt.conf.d/98nori-cache /var/lib/apt/lists/*

CMD ["bash", "/scripts/inicio_imagem.sh"]
