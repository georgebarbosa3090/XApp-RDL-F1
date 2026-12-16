/*
 * Autor: George Barbosa
 * Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
 *
 * Leitura de mensagens SCTP inteiras no E2Term oficial, sem recompilá-lo (carregada com LD_PRELOAD).
 *
 * O E2Term chama read() no soquete SCTP e trata cada retorno como um E2AP PDU completo. Com mensagens grandes em
 * rajada (o KPM de 20 UEs tem 17 kB e sai uma cópia por assinante) o kernel entrega a mensagem em partes, e só a
 * última traz MSG_EOR (RFC 6458, 5.3). O E2Term tentava decodificar cada parte e descartava a Indication.
 * Aqui o read() de um soquete SCTP só volta com a mensagem inteira. Os demais descritores não mudam.
 * O buffer de recepção também cresce, para a entrega em partes ser rara.
 *
 * Compilar: bash deploy/ric/e2term-rdl/compilar.sh
 */
#define _GNU_SOURCE
#include <errno.h>
#include <netinet/in.h>
#include <poll.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <sys/types.h>
#include <sys/uio.h>
#include <unistd.h>

#ifndef SO_PROTOCOL
#define SO_PROTOCOL 38
#endif
#define ESPERA_MS 1000              /* o resto da mensagem já está a caminho */
#define BUFFER_RECEPCAO (2 * 1024 * 1024)

static void aviso(const char *texto, size_t n)
{
    (void)!syscall(SYS_write, 2, texto, n);
}
#define AVISO(t) aviso(t, sizeof(t) - 1)

ssize_t read(int fd, void *buf, size_t tamanho)
{
    int erro = errno, protocolo = 0;
    socklen_t l = sizeof(protocolo);
    if (getsockopt(fd, SOL_SOCKET, SO_PROTOCOL, &protocolo, &l) != 0 || protocolo != IPPROTO_SCTP) {
        errno = erro;               /* a consulta não altera o errno de quem chamou */
        return syscall(SYS_read, fd, buf, tamanho);
    }
    int atual = 0;
    l = sizeof(atual);
    if (getsockopt(fd, SOL_SOCKET, SO_RCVBUF, &atual, &l) == 0 && atual < BUFFER_RECEPCAO) {
        int novo = BUFFER_RECEPCAO;
        setsockopt(fd, SOL_SOCKET, SO_RCVBUF, &novo, sizeof(novo));
    }
    errno = erro;
    size_t lido = 0;
    for (;;) {
        struct iovec v = {(char *)buf + lido, tamanho - lido};
        struct msghdr m = {0};
        m.msg_iov = &v;
        m.msg_iovlen = 1;
        ssize_t n = recvmsg(fd, &m, 0);
        if (n < 0) {
            if (errno == EINTR)
                continue;
            if (lido == 0 || (errno != EAGAIN && errno != EWOULDBLOCK))
                return -1;
            struct pollfd p = {fd, POLLIN, 0};
            if (poll(&p, 1, ESPERA_MS) > 0)
                continue;
            AVISO("leitura_sctp: mensagem SCTP incompleta\n");
            errno = EIO;
            return -1;
        }
        if (n == 0)
            return 0;               /* associação encerrada */
        lido += (size_t)n;
        if (m.msg_flags & MSG_EOR)
            return (ssize_t)lido;
        if (lido == tamanho) {
            AVISO("leitura_sctp: mensagem maior que o buffer do E2Term\n");
            return (ssize_t)lido;
        }
    }
}
