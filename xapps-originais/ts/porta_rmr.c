/* Autor: George Barbosa
 * Porta RMR do Traffic Steering por execução, sem alterar o original.
 *
 * O ts_xapp escuta sempre na porta 4560 (fixa em ts_xapp.cpp), e a RMR abre a porta com SO_REUSEPORT: duas execuções
 * simultâneas na mesma máquina escutam juntas e o kernel distribui as mensagens entre elas. Esta biblioteca, usada
 * por LD_PRELOAD só no processo do TS, troca a porta no bind(): RDL_PORTA_DE -> RDL_PORTA_PARA.
 */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <dlfcn.h>
#include <netinet/in.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>

int bind(int fd, const struct sockaddr *addr, socklen_t len)
{
  static int (*real)(int, const struct sockaddr *, socklen_t) = NULL;
  if (!real) real = (int (*)(int, const struct sockaddr *, socklen_t))dlsym(RTLD_NEXT, "bind");
  const char *de = getenv("RDL_PORTA_DE"), *para = getenv("RDL_PORTA_PARA");
  struct sockaddr_storage novo;
  if (addr && de && para && len <= sizeof novo && (addr->sa_family == AF_INET || addr->sa_family == AF_INET6)) {
    memcpy(&novo, addr, len);
    /* sin_port e sin6_port ficam na mesma posição */
    in_port_t *porta = &((struct sockaddr_in *)&novo)->sin_port;
    if (*porta == htons((uint16_t)atoi(de))) {
      *porta = htons((uint16_t)atoi(para));
      fprintf(stderr, "[RDL] porta RMR em uso: %s (no lugar de %s)\n", para, de);
      return real(fd, (struct sockaddr *)&novo, len);
    }
  }
  return real(fd, addr, len);
}
