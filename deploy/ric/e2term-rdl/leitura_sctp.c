/*
 * Autor: George Barbosa
 * Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
 *
 * Mensagens E2 maiores que 8192 bytes no E2Term oficial, sem recompilá-lo (carregada com LD_PRELOAD).
 *
 * O E2Term (6.0.6) chama sctp_recvmsg() com 8192 bytes fixos, direto no payload de uma mensagem do RMR reservada com
 * os mesmos 8192, e trata cada retorno como um E2AP PDU completo. O KPM de 20 UEs tem 17180 bytes: chegava como três
 * pedaços, nenhum decodificável ("Error 1/2 Decoding (unpack) E2AP PDU"), e a Indication se perdia.
 * Aqui as duas pontas crescem juntas para 64 KiB, o máximo que as xApps recebem (RMR_MAX_RCV_BYTES):
 *   - rmr_init() e rmr_alloc_msg(): toda mensagem do RMR é reservada com pelo menos 64 KiB;
 *   - sctp_recvmsg(): lê até 64 KiB e só volta com a mensagem inteira (MSG_EOR, RFC 6458, 5.3).
 * A leitura só passa de 8192 depois de o RMR estar ampliado; sem isso ela escreveria fora do buffer.
 *
 * Compilar: bash deploy/ric/e2term-rdl/compilar.sh
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <poll.h>
#include <stddef.h>
#include <sys/socket.h>
#include <unistd.h>

#define ORIGINAL 8192
#define MAXIMO 65536
#define ESPERA_MS 1000              /* o resto da mensagem já está a caminho */

typedef void *(*fn_init)(char *, int, int);
typedef void *(*fn_alloc)(void *, int);
typedef int (*fn_recv)(int, void *, size_t, struct sockaddr *, socklen_t *, void *, int *);

static volatile int rmr_ampliado = 0;

#define AVISO(t) do { ssize_t r_ = write(2, t, sizeof(t) - 1); (void)r_; } while (0)

void *rmr_init(char *porta, int maximo, int opcoes)
{
    static fn_init original;
    if (!original)
        *(void **)&original = dlsym(RTLD_NEXT, "rmr_init");
    void *ctx = original(porta, maximo < MAXIMO ? MAXIMO : maximo, opcoes);
    rmr_ampliado = 1;
    AVISO("leitura_sctp: mensagens E2 de ate 65536 bytes\n");
    return ctx;
}

void *rmr_alloc_msg(void *ctx, int tamanho)
{
    static fn_alloc original;
    if (!original)
        *(void **)&original = dlsym(RTLD_NEXT, "rmr_alloc_msg");
    return original(ctx, tamanho < MAXIMO ? MAXIMO : tamanho);
}

int sctp_recvmsg(int fd, void *msg, size_t tamanho, struct sockaddr *de, socklen_t *de_len, void *info, int *flags)
{
    static fn_recv original;
    if (!original)
        *(void **)&original = dlsym(RTLD_NEXT, "sctp_recvmsg");
    if (tamanho != ORIGINAL || !rmr_ampliado)
        return original(fd, msg, tamanho, de, de_len, info, flags);
    int lido = 0, f, sem_flags = 0;
    if (!flags)
        flags = &sem_flags;
    const int pedidas = *flags;
    for (;;) {
        f = pedidas;
        int n = original(fd, (char *)msg + lido, (size_t)(MAXIMO - lido), de, de_len, info, &f);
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
        *flags = f;
        if (n == 0)
            return 0;               /* associação encerrada */
        lido += n;
        if ((f & MSG_EOR) || lido == MAXIMO) {
            if (!(f & MSG_EOR))
                AVISO("leitura_sctp: mensagem E2 maior que 65536 bytes\n");
            return lido;
        }
    }
}
