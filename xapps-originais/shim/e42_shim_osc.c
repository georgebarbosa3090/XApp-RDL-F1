/*
 * Autor: George Barbosa
 * libe42_shim, backend OSC (docs/08 §7.1 e docs/01 §B.5).
 *
 * Implementa a API E42 do FlexRIC (src/xApp/e42_xapp_api.h) sobre o Near-RT RIC do O-RAN SC (Release J),
 * para que as xApps originais do FlexRIC (xSlice, ES Orange) rodem sem alteração como pods no namespace
 * ricxapp. O backend ns-3 (e42_shim.c) continua igual; os dois têm a mesma API e são ligados a executáveis
 * diferentes (CMakeLists.txt).
 *
 * Elos com o RIC:
 *   - registro no AppMgr (POST /ric/v1/register): o RtMgr passa a distribuir as rotas RMR do pod;
 *   - nós E2: E2Mgr (GET /v1/nodeb/states e /v1/nodeb/<nome>); a RAN Function Definition KPM vem do E2 Setup
 *     do nó e é decodificada pelo codificador ASN.1 do próprio FlexRIC (kpm_dec_func_def_asn, KPM v3.00);
 *   - subscrição: a xApp monta a kpm_sub_data_t como sempre; o shim codifica o Event Trigger e a Action
 *     Definition com o FlexRIC (kpm_enc_event_trigger_asn, kpm_enc_action_def_asn) e pede a subscrição ao
 *     SubMgr pela REST (POST /ric/v1/subscriptions, porta 8088); a notificação do SubMgr chega ao servidor
 *     HTTP do pod e traz o E2EventInstanceId (subid RMR das Indications);
 *   - Indications: RMR 12050; o envelope E2AP (RICindication) é lido por um leitor APER mínimo, e o cabeçalho
 *     e a mensagem E2SM-KPM são decodificados pelo FlexRIC (kpm_dec_ind_hdr_asn, kpm_dec_ind_msg_asn) e
 *     entregues ao callback da xApp, como o FlexRIC faz;
 *   - controle: o RC Control da xApp (rc_ctrl_req_data_t) é codificado em E2SM-RC pelo FlexRIC
 *     (rc_enc_ctrl_hdr_asn, rc_enc_ctrl_msg_asn) e sai como proposta à RDL pelo RMR 30000
 *     (RDL_ACTION_PROPOSAL, JSON com os bytes E2SM-RC em hexa), nunca direto ao E2Term pelo 12040: quem
 *     envia RIC Control é só a RDL (governança, doc 10).
 *
 * Adaptações (documentadas em docs/08 §7.1):
 *   - IDs de RAN Function: a xApp procura o KPM pelo ID 2 e o RC pelo 3 (IDs do FlexRIC); o shim apresenta
 *     as funções do nó com esses IDs e usa os IDs do nó no E2 (RDL_SHIM_KPM_RF_ID e RDL_SHIM_RC_RF_ID;
 *     200 e 300 no NORI);
 *   - estilos de relatório: as duas xApps montam a subscrição só a partir do primeiro estilo da lista
 *     (ric_report_style_list[0]) e só sabem montar o estilo 4. O NORI anuncia o estilo 1 primeiro; com ele a
 *     xApp chamaria um ponteiro nulo. O shim apresenta só os estilos de RDL_SHIM_KPM_STYLES (padrão 4);
 *   - formato das Indications: a xApp lê msg.frm_3 sem conferir o formato. O shim só entrega as Indications
 *     no formato que a Action Definition pede (estilo 4 -> formato 3) e conta as demais (o NORI envia o
 *     formato 1 e o 3 a cada período, qualquer que seja a Action Definition);
 *   - SMs que o nó não anuncia (MAC 142, RLC 143, PDCP 144, GTP 148, pedidas pelo xSlice): a subscrição é
 *     aceita só no shim, sem subscrição E2 e sem Indications (a xApp exige sucesso; o callback só conta).
 *
 * Variáveis de ambiente: ver xapps-originais/shim/osc/README.md.
 */
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include <arpa/inet.h>
#include <assert.h>
#include <ctype.h>
#include <errno.h>
#include <math.h>
#include <netinet/in.h>
#include <pthread.h>
#include <signal.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

#include <curl/curl.h>
#include <openssl/evp.h>
#include <rmr/rmr.h>

#include "xApp/e42_xapp_api.h"
#include "xApp/e2_node_arr_xapp.h"
#include "sm/agent_if/read/sm_ag_if_rd.h"
#include "sm/kpm_sm/kpm_sm_v03.00/dec/kpm_dec_asn.h"
#include "sm/kpm_sm/kpm_sm_v03.00/enc/kpm_enc_asn.h"
#include "sm/rc_sm/enc/rc_enc_asn.h"
#include "sm/rc_sm/ie/rc_data_ie.h"
#include "sm/rc_sm/ie/ir/lst_ran_param.h"
#include "sm/rc_sm/ie/ir/ran_param_list.h"
#include "sm/rc_sm/ie/ir/ran_param_struct.h"
#include "util/byte_array.h"

#define MAX_NODES 16
#define MAX_SUBS 64
#define MAX_STYLES 8
#define RIC_INDICATION 12050
#define RDL_ACTION_PROPOSAL 30000
#define RDL_ACTION_RESULT 30001
#define LEAVES_MAX 16384

/* ============================================================================ configuração (ambiente) */
static const char* env_or(const char* k, const char* d)
{
  const char* v = getenv(k);
  return (v && *v) ? v : d;
}

static struct {
  const char *name, *version, *http_host, *rmr_host, *e2mgr, *submgr, *appmgr, *events_path;
  const char *profile, *xapp_id, *decision_source;
  int http_port, rmr_port, kpm_rf, rc_rf, priority, wait_nodes, slice_index, dedicated_param;
  int styles[MAX_STYLES], n_styles;
} C;

/* ============================================================================ utilidades */
typedef struct {
  char* s;
  size_t n, cap;
} sb_t;

static void sb_putn(sb_t* b, const char* s, size_t n)
{
  if (b->n + n + 1 > b->cap) {
    b->cap = (b->n + n + 1) * 2 + 64;
    b->s = realloc(b->s, b->cap);
    assert(b->s != NULL);
  }
  memcpy(b->s + b->n, s, n);
  b->n += n;
  b->s[b->n] = '\0';
}

static void sb_put(sb_t* b, const char* s) { sb_putn(b, s, strlen(s)); }

static void sb_printf(sb_t* b, const char* fmt, ...)
{
  char tmp[1024];
  va_list ap;
  va_start(ap, fmt);
  int k = vsnprintf(tmp, sizeof(tmp), fmt, ap);
  va_end(ap);
  if (k < (int)sizeof(tmp)) {
    sb_putn(b, tmp, (size_t)k);
    return;
  }
  char* big = malloc((size_t)k + 1);
  va_start(ap, fmt);
  vsnprintf(big, (size_t)k + 1, fmt, ap);
  va_end(ap);
  sb_putn(b, big, (size_t)k);
  free(big);
}

/* string JSON com aspas */
static void sb_jstr(sb_t* b, const char* s)
{
  sb_put(b, "\"");
  for (const unsigned char* p = (const unsigned char*)s; p && *p; ++p) {
    if (*p == '"' || *p == '\\') {
      char e[3] = {'\\', (char)*p, 0};
      sb_put(b, e);
    } else if (*p < 0x20) {
      sb_printf(b, "\\u%04x", *p);
    } else {
      sb_putn(b, (const char*)p, 1);
    }
  }
  sb_put(b, "\"");
}

static void sb_hex(sb_t* b, const uint8_t* d, size_t n)
{
  static const char* H = "0123456789abcdef";
  for (size_t i = 0; i < n; ++i) {
    char x[2] = {H[d[i] >> 4], H[d[i] & 15]};
    sb_putn(b, x, 2);
  }
}

static void sha256_hex(const uint8_t* d, size_t n, char out[65])
{
  unsigned char md[32];
  unsigned int len = 0;
  EVP_Digest(d, n, md, &len, EVP_sha256(), NULL);
  for (int i = 0; i < 32; ++i) sprintf(out + 2 * i, "%02x", md[i]);
  out[64] = '\0';
}

/* eventos em JSON Lines: arquivo RDL_SHIM_EVENTS e stderr (o stdout é da xApp) */
static FILE* g_events = NULL;
static pthread_mutex_t g_ev_mu = PTHREAD_MUTEX_INITIALIZER;

static void ev_emit(const char* kind, const char* fields /* "\"k\":v,..." ou NULL */)
{
  struct timeval tv;
  gettimeofday(&tv, NULL);
  struct tm tm;
  gmtime_r(&tv.tv_sec, &tm);
  char ts[40];
  strftime(ts, sizeof(ts), "%Y-%m-%dT%H:%M:%S", &tm);
  pthread_mutex_lock(&g_ev_mu);
  const char* sep = (fields && *fields) ? "," : "";
  if (g_events) {
    fprintf(g_events, "{\"t_utc\":\"%s.%03ldZ\",\"event\":\"%s\",\"source\":\"libe42_shim/osc\"%s%s}\n", ts,
            (long)(tv.tv_usec / 1000), kind, sep, fields ? fields : "");
    fflush(g_events);
  }
  fprintf(stderr, "{\"t_utc\":\"%s.%03ldZ\",\"event\":\"%s\",\"source\":\"libe42_shim/osc\"%s%s}\n", ts,
          (long)(tv.tv_usec / 1000), kind, sep, fields ? fields : "");
  pthread_mutex_unlock(&g_ev_mu);
}

static void ev(const char* kind, const char* fmt, ...)
{
  char* f = NULL;
  if (fmt) {
    va_list ap;
    va_start(ap, fmt);
    if (vasprintf(&f, fmt, ap) < 0) f = NULL;
    va_end(ap);
  }
  ev_emit(kind, f);
  free(f);
}

static int hexval(int c) { return c <= '9' ? c - '0' : (c | 32) - 'a' + 10; }

static byte_array_t ba_from_hex(const char* h)
{
  byte_array_t ba = {0};
  size_t n = strlen(h) / 2;
  ba.buf = malloc(n ? n : 1);
  ba.len = n;
  for (size_t i = 0; i < n; ++i) ba.buf[i] = (uint8_t)(hexval(h[2 * i]) << 4 | hexval(h[2 * i + 1]));
  return ba;
}

/* ============================================================================ JSON mínimo (leitura) */
typedef enum { J_NULL, J_BOOL, J_NUM, J_STR, J_ARR, J_OBJ } jtype_t;
typedef struct jv {
  jtype_t t;
  double num;
  int b;
  char* str;
  size_t n;
  char** keys;
  struct jv* kids;
} jv_t;

static void j_ws(const char** p)
{
  while (**p && isspace((unsigned char)**p)) (*p)++;
}

static int j_parse(const char** p, jv_t* out);

static char* j_parse_str(const char** p)
{
  if (**p != '"') return NULL;
  (*p)++;
  sb_t b = {0};
  sb_put(&b, "");
  while (**p && **p != '"') {
    if (**p == '\\') {
      (*p)++;
      char c = **p;
      if (!c) break;
      char o = c == 'n' ? '\n' : c == 't' ? '\t' : c == 'r' ? '\r' : c == 'b' ? '\b' : c == 'f' ? '\f' : c;
      if (c == 'u') {
        unsigned v = 0;
        for (int i = 1; i <= 4 && (*p)[i]; ++i) v = v * 16 + (unsigned)hexval((*p)[i]);
        *p += 4;
        o = v < 0x80 ? (char)v : '?';
      }
      sb_putn(&b, &o, 1);
      (*p)++;
    } else {
      sb_putn(&b, *p, 1);
      (*p)++;
    }
  }
  if (**p == '"') (*p)++;
  return b.s;
}

static int j_parse(const char** p, jv_t* out)
{
  memset(out, 0, sizeof(*out));
  j_ws(p);
  char c = **p;
  if (c == '{' || c == '[') {
    int obj = c == '{';
    out->t = obj ? J_OBJ : J_ARR;
    (*p)++;
    j_ws(p);
    if (**p == (obj ? '}' : ']')) {
      (*p)++;
      return 0;
    }
    for (;;) {
      char* key = NULL;
      if (obj) {
        j_ws(p);
        key = j_parse_str(p);
        if (!key) return -1;
        j_ws(p);
        if (**p != ':') {
          free(key);
          return -1;
        }
        (*p)++;
      }
      out->kids = realloc(out->kids, (out->n + 1) * sizeof(jv_t));
      out->keys = realloc(out->keys, (out->n + 1) * sizeof(char*));
      out->keys[out->n] = key;
      if (j_parse(p, &out->kids[out->n]) != 0) {
        out->n++;
        return -1;
      }
      out->n++;
      j_ws(p);
      if (**p == ',') {
        (*p)++;
        continue;
      }
      if (**p == (obj ? '}' : ']')) {
        (*p)++;
        return 0;
      }
      return -1;
    }
  }
  if (c == '"') {
    out->t = J_STR;
    out->str = j_parse_str(p);
    return out->str ? 0 : -1;
  }
  if (!strncmp(*p, "true", 4) || !strncmp(*p, "false", 5)) {
    out->t = J_BOOL;
    out->b = **p == 't';
    *p += out->b ? 4 : 5;
    return 0;
  }
  if (!strncmp(*p, "null", 4)) {
    out->t = J_NULL;
    *p += 4;
    return 0;
  }
  char* end = NULL;
  out->t = J_NUM;
  out->num = strtod(*p, &end);
  if (end == *p) return -1;
  *p = end;
  return 0;
}

static void j_free(jv_t* v)
{
  if (!v) return;
  for (size_t i = 0; i < v->n; ++i) {
    j_free(&v->kids[i]);
    if (v->keys) free(v->keys[i]);
  }
  free(v->kids);
  free(v->keys);
  free(v->str);
  memset(v, 0, sizeof(*v));
}

static jv_t* j_get(jv_t* o, const char* k)
{
  if (!o || o->t != J_OBJ) return NULL;
  for (size_t i = 0; i < o->n; ++i)
    if (o->keys[i] && !strcmp(o->keys[i], k)) return &o->kids[i];
  return NULL;
}

static const char* j_str(jv_t* o, const char* k)
{
  jv_t* v = j_get(o, k);
  return (v && v->t == J_STR) ? v->str : NULL;
}

/* ============================================================================ HTTP cliente (libcurl) */
static size_t curl_sink(char* d, size_t sz, size_t n, void* u)
{
  sb_putn((sb_t*)u, d, sz * n);
  return sz * n;
}

/* devolve o status HTTP (-1 sem resposta); *out recebe o corpo (liberar com free) */
static long http_req(const char* method, const char* url, const char* body, char** out, long timeout_ms)
{
  CURL* h = curl_easy_init();
  if (!h) return -1;
  sb_t resp = {0};
  sb_put(&resp, "");
  struct curl_slist* hd = NULL;
  curl_easy_setopt(h, CURLOPT_URL, url);
  curl_easy_setopt(h, CURLOPT_CUSTOMREQUEST, method);
  curl_easy_setopt(h, CURLOPT_TIMEOUT_MS, timeout_ms);
  curl_easy_setopt(h, CURLOPT_NOSIGNAL, 1L);
  curl_easy_setopt(h, CURLOPT_WRITEFUNCTION, curl_sink);
  curl_easy_setopt(h, CURLOPT_WRITEDATA, &resp);
  if (body) {
    hd = curl_slist_append(hd, "Content-Type: application/json");
    curl_easy_setopt(h, CURLOPT_HTTPHEADER, hd);
    curl_easy_setopt(h, CURLOPT_POSTFIELDS, body);
  }
  long code = -1;
  if (curl_easy_perform(h) == CURLE_OK) curl_easy_getinfo(h, CURLINFO_RESPONSE_CODE, &code);
  curl_slist_free_all(hd);
  curl_easy_cleanup(h);
  if (out)
    *out = resp.s;
  else
    free(resp.s);
  return code;
}

/* ============================================================================ estado */
typedef struct {
  char meid[128];
  global_e2_node_id_t id;
  int connected;
  int has_kpm;
  byte_array_t kpm_def; /* RAN Function Definition KPM do E2 Setup (bytes APER) */
  int kpm_rev;
  char kpm_oid[64], rc_oid[64];
  int has_rc;
} node_t;

typedef struct {
  int used, active, local_only;
  int node;
  uint32_t rf_xapp;
  sm_cb cb;
  byte_array_t trigger, action;
  kpm_act_def_t act_def;
  int has_act_def;
  int ind_format; /* formato da Indication que a Action Definition pede (enum do FlexRIC) */
  int xapp_event_instance;
  long e2_instance; /* E2EventInstanceId da notificação do SubMgr; -1 desconhecido */
  char sub_id[128];
  long n_ind, n_other_format;
} sub_t;

static pthread_mutex_t g_mu = PTHREAD_MUTEX_INITIALIZER;
static node_t g_nodes[MAX_NODES];
static int g_n_nodes = 0;
static sub_t g_subs[MAX_SUBS];
static int g_next_instance = 3001;
static volatile int g_stop = 0;
static volatile int g_rmr_ready = 0;
static void* g_rmr = NULL;

/* fila de saída RMR (propostas); enviada pela thread RMR */
typedef struct out_msg {
  int mtype;
  char meid[128];
  char* payload;
  struct out_msg* next;
} out_msg_t;
static out_msg_t* g_out_head = NULL;
static out_msg_t** g_out_tail = &g_out_head;
static pthread_mutex_t g_out_mu = PTHREAD_MUTEX_INITIALIZER;

static void outbox_push(int mtype, const char* meid, char* payload /* toma posse */)
{
  out_msg_t* m = calloc(1, sizeof(*m));
  m->mtype = mtype;
  snprintf(m->meid, sizeof(m->meid), "%s", meid ? meid : "");
  m->payload = payload;
  pthread_mutex_lock(&g_out_mu);
  *g_out_tail = m;
  g_out_tail = &m->next;
  pthread_mutex_unlock(&g_out_mu);
}

/* ============================================================================ nós E2 (E2Mgr) */
static void plmn_from_hex(const char* h, e2ap_plmn_t* p)
{
  /* PLMN Identity (3 octetos BCD, TS 38.413): MCC2 MCC1 | MNC3 MCC3 | MNC2 MNC1 */
  p->mcc = 1;
  p->mnc = 1;
  p->mnc_digit_len = 2;
  if (!h || strlen(h) != 6) return;
  int d[6];
  for (int i = 0; i < 6; ++i) d[i] = hexval(h[i]);
  int mcc1 = d[1], mcc2 = d[0], mcc3 = d[3], mnc3 = d[2], mnc1 = d[5], mnc2 = d[4];
  p->mcc = (uint16_t)(mcc1 * 100 + mcc2 * 10 + mcc3);
  if (mnc3 == 0xF) {
    p->mnc = (uint16_t)(mnc1 * 10 + mnc2);
    p->mnc_digit_len = 2;
  } else {
    p->mnc = (uint16_t)(mnc1 * 100 + mnc2 * 10 + mnc3);
    p->mnc_digit_len = 3;
  }
}

static uint32_t nbid_from_bits(const char* bits)
{
  uint32_t v = 0;
  for (const char* p = bits; p && *p; ++p)
    if (*p == '0' || *p == '1') v = (v << 1) | (uint32_t)(*p - '0');
  return v;
}

static int node_index_locked(const char* meid)
{
  for (int i = 0; i < g_n_nodes; ++i)
    if (!strcmp(g_nodes[i].meid, meid)) return i;
  return -1;
}

/* lê as RAN Functions do nó no E2Mgr (definição KPM em hexa) */
static void fetch_node_functions(int idx)
{
  char url[512], *body = NULL;
  snprintf(url, sizeof(url), "%s/v1/nodeb/%s", C.e2mgr, g_nodes[idx].meid);
  long st = http_req("GET", url, NULL, &body, 5000);
  jv_t root;
  const char* p = body;
  if (st != 200 || !body || j_parse(&p, &root) != 0) {
    ev("e2_node_functions_error", "\"meid\":\"%s\",\"status\":%ld", g_nodes[idx].meid, st);
    free(body);
    return;
  }
  jv_t* gnb = j_get(&root, "gnb");
  if (!gnb) gnb = j_get(&root, "enb");
  jv_t* rfs = j_get(gnb, "ranFunctions");
  for (size_t i = 0; rfs && rfs->t == J_ARR && i < rfs->n; ++i) {
    jv_t* rf = &rfs->kids[i];
    jv_t* idv = j_get(rf, "ranFunctionId");
    if (!idv || idv->t != J_NUM) continue;
    int id = (int)idv->num;
    const char* def = j_str(rf, "ranFunctionDefinition");
    const char* oid = j_str(rf, "ranFunctionOid");
    jv_t* rev = j_get(rf, "ranFunctionRevision");
    pthread_mutex_lock(&g_mu);
    node_t* n = &g_nodes[idx];
    if (id == C.kpm_rf && def) {
      free_byte_array(n->kpm_def);
      n->kpm_def = ba_from_hex(def);
      n->has_kpm = 1;
      n->kpm_rev = rev && rev->t == J_NUM ? (int)rev->num : 0;
      snprintf(n->kpm_oid, sizeof(n->kpm_oid), "%s", oid ? oid : "");
    } else if (id == C.rc_rf) {
      n->has_rc = 1;
      snprintf(n->rc_oid, sizeof(n->rc_oid), "%s", oid ? oid : "");
    }
    pthread_mutex_unlock(&g_mu);
  }
  ev("e2_node_functions", "\"meid\":\"%s\",\"kpm_ran_function_id\":%d,\"kpm\":%s,\"rc_ran_function_id\":%d,\"rc\":%s",
     g_nodes[idx].meid, C.kpm_rf, g_nodes[idx].has_kpm ? "true" : "false", C.rc_rf,
     g_nodes[idx].has_rc ? "true" : "false");
  j_free(&root);
  free(body);
}

/* uma consulta ao E2Mgr; devolve o número de nós CONNECTED com a função KPM */
static int subscribe_e2(int h);
static void delete_e2(int h);

static int poll_nodes(void)
{
  char url[512], *body = NULL;
  snprintf(url, sizeof(url), "%s/v1/nodeb/states", C.e2mgr);
  long st = http_req("GET", url, NULL, &body, 5000);
  jv_t root;
  const char* p = body;
  int ready = 0;
  if (st != 200 || !body || j_parse(&p, &root) != 0 || root.t != J_ARR) {
    free(body);
    return -1;
  }
  for (size_t i = 0; i < root.n; ++i) {
    jv_t* nb = &root.kids[i];
    const char* meid = j_str(nb, "inventoryName");
    const char* status = j_str(nb, "connectionStatus");
    if (!meid || !status) continue;
    int conn = !strcmp(status, "CONNECTED");
    pthread_mutex_lock(&g_mu);
    int idx = node_index_locked(meid);
    if (idx < 0 && g_n_nodes < MAX_NODES) {
      idx = g_n_nodes++;
      memset(&g_nodes[idx], 0, sizeof(node_t));
      snprintf(g_nodes[idx].meid, sizeof(g_nodes[idx].meid), "%s", meid);
      jv_t* gid = j_get(nb, "globalNbId");
      g_nodes[idx].id.type = ngran_gNB;
      plmn_from_hex(j_str(gid, "plmnId"), &g_nodes[idx].id.plmn);
      g_nodes[idx].id.nb_id.nb_id = nbid_from_bits(j_str(gid, "nbId"));
      g_nodes[idx].id.nb_id.unused = 0;
      g_nodes[idx].connected = -1;
    }
    if (idx < 0) {
      pthread_mutex_unlock(&g_mu);
      continue;
    }
    int was = g_nodes[idx].connected;
    g_nodes[idx].connected = conn;
    pthread_mutex_unlock(&g_mu);
    if (was != conn) {
      ev("e2_node_status", "\"meid\":\"%s\",\"status\":\"%s\"", meid, status);
      if (conn) {
        fetch_node_functions(idx);
        /* nó de volta (nova execução do NORI): refaz as subscrições E2 das xApps nesse nó */
        for (int h = 0; h < MAX_SUBS; ++h)
          if (g_subs[h].used && !g_subs[h].local_only && g_subs[h].node == idx && !g_subs[h].active) subscribe_e2(h);
      } else if (was == 1) {
        for (int h = 0; h < MAX_SUBS; ++h)
          if (g_subs[h].used && !g_subs[h].local_only && g_subs[h].node == idx && g_subs[h].active) delete_e2(h);
      }
    }
    if (conn && g_nodes[idx].has_kpm) ready++;
  }
  j_free(&root);
  free(body);
  return ready;
}

/* ============================================================================ AppMgr */
static const char* RX_MSGS = "\"RIC_SUB_RESP\",\"RIC_SUB_FAILURE\",\"RIC_SUB_DEL_RESP\",\"RIC_INDICATION\",\"TS_QOE_PRED_REQ\"";
/* No RtMgr 0.9.6 (Release I e J), 30000 e 30001 se chamam TS_UE_LIST e TS_QOE_PRED_REQ (docs/08 §4.3) */
static const char* TX_MSGS = "\"RIC_SUB_REQ\",\"RIC_SUB_DEL_REQ\",\"TS_UE_LIST\"";

static char* xapp_config_json(void)
{
  sb_t b = {0};
  sb_printf(&b,
            "{\"name\":\"%s\",\"version\":\"%s\",\"containers\":[{\"name\":\"%s\"}],\"messaging\":{\"ports\":["
            "{\"name\":\"http\",\"container\":\"%s\",\"port\":%d,\"description\":\"http\"},"
            "{\"name\":\"rmr-data\",\"container\":\"%s\",\"port\":%d,\"rxMessages\":[%s],\"txMessages\":[%s],"
            "\"policies\":[],\"description\":\"rmr data\"},"
            "{\"name\":\"rmr-route\",\"container\":\"%s\",\"port\":4561,\"description\":\"rmr route\"}]},"
            "\"rmr\":{\"protPort\":\"tcp:%d\",\"maxSize\":65536,\"numWorkers\":1,\"rxMessages\":[%s],\"txMessages\":[%s],"
            "\"policies\":[]}}",
            C.name, C.version, C.name, C.name, C.http_port, C.name, C.rmr_port, RX_MSGS, TX_MSGS, C.name,
            C.rmr_port, RX_MSGS, TX_MSGS);
  return b.s;
}

static void appmgr_register(void)
{
  char* cfg = xapp_config_json();
  sb_t b = {0};
  sb_printf(&b,
            "{\"appName\":\"%s\",\"appVersion\":\"%s\",\"configPath\":\"\",\"appInstanceName\":\"%s\","
            "\"httpEndpoint\":\"%s:%d\",\"rmrEndpoint\":\"%s:%d\",\"config\":",
            C.name, C.version, C.name, C.http_host, C.http_port, C.rmr_host, C.rmr_port);
  sb_jstr(&b, cfg);
  sb_put(&b, "}");
  char url[512];
  snprintf(url, sizeof(url), "%s/ric/v1/register", C.appmgr);
  int delay = 2;
  while (!g_stop) {
    char* resp = NULL;
    long st = http_req("POST", url, b.s, &resp, 5000);
    ev("appmgr_register", "\"status\":%ld", st);
    free(resp);
    if (st >= 200 && st < 300) break;
    sleep((unsigned)delay);
    delay = delay * 2 > 30 ? 30 : delay * 2;
  }
  free(b.s);
  free(cfg);
}

static void appmgr_deregister(void)
{
  char url[512], body[512], *resp = NULL;
  snprintf(url, sizeof(url), "%s/ric/v1/deregister", C.appmgr);
  snprintf(body, sizeof(body), "{\"appName\":\"%s\",\"appInstanceName\":\"%s\"}", C.name, C.name);
  long st = http_req("POST", url, body, &resp, 3000);
  ev("appmgr_deregister", "\"status\":%ld", st);
  free(resp);
}

/* ============================================================================ SubMgr */
static int subscribe_e2(int h)
{
  sub_t* s = &g_subs[h];
  node_t* n = &g_nodes[s->node];
  sb_t b = {0};
  s->xapp_event_instance = g_next_instance++;
  s->e2_instance = -1;
  sb_printf(&b,
            "{\"SubscriptionId\":\"\",\"ClientEndpoint\":{\"Host\":\"%s\",\"HTTPPort\":%d,\"RMRPort\":%d},"
            "\"Meid\":\"%s\",\"RANFunctionID\":%d,\"SubscriptionDetails\":[{\"XappEventInstanceId\":%d,"
            "\"EventTriggers\":[",
            C.http_host, C.http_port, C.rmr_port, n->meid, C.kpm_rf, s->xapp_event_instance);
  for (size_t i = 0; i < s->trigger.len; ++i) sb_printf(&b, "%s%u", i ? "," : "", s->trigger.buf[i]);
  sb_put(&b, "],\"ActionToBeSetupList\":[{\"ActionID\":1,\"ActionType\":\"report\",\"ActionDefinition\":[");
  for (size_t i = 0; i < s->action.len; ++i) sb_printf(&b, "%s%u", i ? "," : "", s->action.buf[i]);
  sb_put(&b, "],\"SubsequentAction\":{\"SubsequentActionType\":\"continue\",\"TimeToWait\":\"zero\"}}]}]}");
  char url[512], *resp = NULL;
  snprintf(url, sizeof(url), "%s/ric/v1/subscriptions", C.submgr);
  long st = -1;
  for (int attempt = 0; attempt < 10 && !g_stop; ++attempt) {
    free(resp);
    resp = NULL;
    st = http_req("POST", url, b.s, &resp, 10000);
    if (st >= 200 && st < 300) break;
    sleep(2);
  }
  char tsha[65], asha[65];
  sha256_hex(s->trigger.buf, s->trigger.len, tsha);
  sha256_hex(s->action.buf, s->action.len, asha);
  jv_t root = {0};
  const char* p = resp;
  const char* sid = NULL;
  int parsed = resp && j_parse(&p, &root) == 0;
  if (parsed) sid = j_str(&root, "SubscriptionId");
  sb_t f = {0};
  sb_printf(&f, "\"meid\":\"%s\",\"ran_function_id\":%d,\"xapp_event_instance_id\":%d,\"status\":%ld,", n->meid,
            C.kpm_rf, s->xapp_event_instance, st);
  sb_put(&f, "\"event_trigger_hex\":\"");
  sb_hex(&f, s->trigger.buf, s->trigger.len);
  sb_printf(&f, "\",\"event_trigger_sha256\":\"%s\",\"action_definition_hex\":\"", tsha);
  sb_hex(&f, s->action.buf, s->action.len);
  sb_printf(&f, "\",\"action_definition_sha256\":\"%s\",\"codec\":\"FlexRIC kpm_enc_*_asn (E2SM-KPM v3.00)\",", asha);
  sb_put(&f, "\"subscription_id\":");
  sb_jstr(&f, sid ? sid : "");
  ev_emit("subscription_request", f.s);
  free(f.s);
  if (sid) snprintf(s->sub_id, sizeof(s->sub_id), "%s", sid);
  j_free(&root);
  free(resp);
  free(b.s);
  s->active = st >= 200 && st < 300;
  return s->active;
}

static void delete_e2(int h)
{
  sub_t* s = &g_subs[h];
  if (!s->sub_id[0]) {
    s->active = 0;
    return;
  }
  char url[512], *resp = NULL;
  snprintf(url, sizeof(url), "%s/ric/v1/subscriptions/%s", C.submgr, s->sub_id);
  long st = http_req("DELETE", url, NULL, &resp, 10000);
  ev("subscription_delete", "\"meid\":\"%s\",\"subscription_id\":\"%s\",\"status\":%ld", g_nodes[s->node].meid,
     s->sub_id, st);
  free(resp);
  s->active = 0;
  s->sub_id[0] = '\0';
  s->e2_instance = -1;
}

/* notificação do SubMgr: {"SubscriptionId":..,"SubscriptionInstances":[{"E2EventInstanceId":..,"XappEventInstanceId":..}]} */
static void on_submgr_notification(const char* body)
{
  jv_t root;
  const char* p = body;
  if (!body || j_parse(&p, &root) != 0) return;
  jv_t* inst = j_get(&root, "SubscriptionInstances");
  for (size_t i = 0; inst && inst->t == J_ARR && i < inst->n; ++i) {
    jv_t* e2 = j_get(&inst->kids[i], "E2EventInstanceId");
    jv_t* xi = j_get(&inst->kids[i], "XappEventInstanceId");
    if (!e2 || !xi) continue;
    pthread_mutex_lock(&g_mu);
    for (int h = 0; h < MAX_SUBS; ++h)
      if (g_subs[h].used && g_subs[h].xapp_event_instance == (int)xi->num) g_subs[h].e2_instance = (long)e2->num;
    pthread_mutex_unlock(&g_mu);
  }
  j_free(&root);
}

/* ============================================================================ HTTP servidor (saúde e SubMgr) */
static void* http_main(void* arg)
{
  (void)arg;
  int fd = socket(AF_INET, SOCK_STREAM, 0);
  int one = 1;
  setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof(one));
  struct sockaddr_in a = {.sin_family = AF_INET, .sin_port = htons((uint16_t)C.http_port), .sin_addr.s_addr = INADDR_ANY};
  if (bind(fd, (struct sockaddr*)&a, sizeof(a)) != 0 || listen(fd, 16) != 0) {
    ev("http_error", "\"port\":%d,\"errno\":%d", C.http_port, errno);
    return NULL;
  }
  while (!g_stop) {
    int c = accept(fd, NULL, NULL);
    if (c < 0) continue;
    struct timeval tv = {.tv_sec = 5};
    setsockopt(c, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    sb_t req = {0};
    sb_put(&req, "");
    char buf[4096];
    char* hdr_end = NULL;
    while (!(hdr_end = strstr(req.s, "\r\n\r\n"))) {
      ssize_t r = recv(c, buf, sizeof(buf), 0);
      if (r <= 0) break;
      sb_putn(&req, buf, (size_t)r);
    }
    if (hdr_end) {
      size_t hdr_len = (size_t)(hdr_end - req.s) + 4;
      long clen = 0;
      const char* cl = strcasestr(req.s, "Content-Length:");
      if (cl && cl < hdr_end) clen = strtol(cl + 15, NULL, 10);
      while ((long)(req.n - hdr_len) < clen) {
        ssize_t r = recv(c, buf, sizeof(buf), 0);
        if (r <= 0) break;
        sb_putn(&req, buf, (size_t)r);
      }
      char method[8] = {0}, path[512] = {0};
      sscanf(req.s, "%7s %511s", method, path);
      const char* body = req.s + hdr_len;
      int code = 200;
      char* out = NULL;
      if (!strcmp(method, "GET") && !strcmp(path, "/ric/v1/health/alive")) {
        out = strdup("{}");
      } else if (!strcmp(method, "GET") && !strcmp(path, "/ric/v1/health/ready")) {
        code = g_rmr_ready ? 200 : 503;
        out = strdup("{}");
      } else if (!strcmp(method, "GET") && !strncmp(path, "/ric/v1/config", 14)) {
        char* cfg = xapp_config_json();
        if (asprintf(&out, "[%s]", cfg) < 0) out = NULL;
        free(cfg);
      } else if (!strcmp(method, "POST")) {
        sb_t f = {0};
        sb_put(&f, "\"path\":");
        sb_jstr(&f, path);
        sb_put(&f, ",\"body\":");
        sb_jstr(&f, body);
        ev_emit("submgr_notification", f.s);
        free(f.s);
        on_submgr_notification(body);
        out = strdup("{}");
      } else {
        code = 404;
        out = strdup("{}");
      }
      char head[256];
      int k = snprintf(head, sizeof(head),
                       "HTTP/1.1 %d %s\r\nContent-Type: application/json\r\nContent-Length: %zu\r\nConnection: close\r\n\r\n",
                       code, code == 200 ? "OK" : code == 503 ? "Service Unavailable" : "Not Found",
                       out ? strlen(out) : 0);
      (void)!write(c, head, (size_t)k);
      if (out) (void)!write(c, out, strlen(out));
      free(out);
    }
    free(req.s);
    close(c);
  }
  close(fd);
  return NULL;
}

/* ============================================================================ E2AP: leitor APER mínimo do RICindication */
typedef struct {
  const uint8_t* d;
  size_t n, bit;
  int err;
} aper_t;

static unsigned aper_bits(aper_t* r, int k)
{
  unsigned v = 0;
  for (int i = 0; i < k; ++i) {
    if ((r->bit >> 3) >= r->n) {
      r->err = 1;
      return 0;
    }
    v = (v << 1) | ((r->d[r->bit >> 3] >> (7 - (r->bit & 7))) & 1u);
    r->bit++;
  }
  return v;
}

static void aper_align(aper_t* r) { r->bit = (r->bit + 7) & ~(size_t)7; }

static unsigned aper_u8(aper_t* r)
{
  aper_align(r);
  return aper_bits(r, 8);
}

static unsigned aper_u16(aper_t* r)
{
  aper_align(r);
  return aper_bits(r, 16);
}

/* bytes com determinante de comprimento (X.691 11.9; fragmentos de 16K concatenados) */
static byte_array_t aper_lenbytes(aper_t* r)
{
  byte_array_t out = {0};
  for (;;) {
    aper_align(r);
    unsigned b0 = aper_bits(r, 8);
    size_t len;
    int more = 0;
    if (!(b0 & 0x80)) {
      len = b0;
    } else if ((b0 & 0xC0) == 0x80) {
      len = ((b0 & 0x3F) << 8) | aper_bits(r, 8);
    } else {
      len = (size_t)(b0 & 0x3F) * 16384;
      more = 1;
    }
    if (r->err || (r->bit >> 3) + len > r->n) {
      r->err = 1;
      free(out.buf);
      return (byte_array_t){0};
    }
    out.buf = realloc(out.buf, out.len + len + 1);
    memcpy(out.buf + out.len, r->d + (r->bit >> 3), len);
    out.len += len;
    r->bit += len * 8;
    if (!more) break;
  }
  return out;
}

typedef struct {
  int ok;
  int requestor, instance, ran_function, action, sn;
  byte_array_t hdr, msg;
} ric_ind_t;

static ric_ind_t parse_ric_indication(const uint8_t* d, size_t n)
{
  ric_ind_t o = {.requestor = -1, .instance = -1, .ran_function = -1, .action = -1, .sn = -1};
  aper_t r = {.d = d, .n = n};
  if (aper_bits(&r, 1) != 0 || aper_bits(&r, 2) != 0) return o; /* E2AP-PDU: initiatingMessage */
  if (aper_u8(&r) != 5) return o;                               /* procedureCode 5: RICindication */
  aper_bits(&r, 2);                                              /* criticality */
  byte_array_t val = aper_lenbytes(&r);
  if (r.err) return o;
  aper_t b = {.d = val.buf, .n = val.len};
  aper_bits(&b, 1); /* extensão do SEQUENCE */
  unsigned n_ies = aper_u16(&b);
  for (unsigned i = 0; i < n_ies && !b.err; ++i) {
    unsigned id = aper_u16(&b);
    aper_bits(&b, 2);
    byte_array_t ie = aper_lenbytes(&b);
    if (b.err) break;
    aper_t v = {.d = ie.buf, .n = ie.len};
    switch (id) {
      case 29: /* RICrequestID */
        aper_bits(&v, 1);
        o.requestor = (int)aper_u16(&v);
        o.instance = (int)aper_u16(&v);
        break;
      case 5: o.ran_function = (int)aper_u16(&v); break; /* RANfunctionID 0..4095 */
      case 15: o.action = (int)aper_u8(&v); break;       /* RICactionID 0..255 */
      case 27: o.sn = (int)aper_u16(&v); break;          /* RICindicationSN */
      case 25: o.hdr = aper_lenbytes(&v); break;         /* RICindicationHeader */
      case 26: o.msg = aper_lenbytes(&v); break;         /* RICindicationMessage */
      default: break;
    }
    free(ie.buf);
  }
  free(val.buf);
  o.ok = !b.err && o.hdr.len > 0 && o.msg.len > 0;
  return o;
}

/* ============================================================================ Indications -> callback */
static int ind_format_of(kpm_act_def_t const* a)
{
  switch (a->type) {
    case FORMAT_1_ACTION_DEFINITION: return FORMAT_1_INDICATION_MESSAGE;
    case FORMAT_2_ACTION_DEFINITION: return FORMAT_1_INDICATION_MESSAGE;
    case FORMAT_3_ACTION_DEFINITION: return FORMAT_2_INDICATION_MESSAGE;
    case FORMAT_4_ACTION_DEFINITION:
    case FORMAT_5_ACTION_DEFINITION: return FORMAT_3_INDICATION_MESSAGE;
    default: return -1;
  }
}

static void on_indication(const char* meid, int rmr_sub_id, const uint8_t* d, size_t n)
{
  char sha[65];
  sha256_hex(d, n, sha);
  ric_ind_t ind = parse_ric_indication(d, n);
  if (!ind.ok) {
    ev("indication_decode_error", "\"meid\":\"%s\",\"sha256\":\"%s\",\"length\":%zu,\"stage\":\"E2AP\"", meid, sha, n);
    free(ind.hdr.buf);
    free(ind.msg.buf);
    return;
  }
  /* subscrição da xApp neste nó: pelo E2EventInstanceId (= ricInstanceID = subid RMR) ou, antes da notificação,
   * pelo nó e pela RAN Function */
  int h = -1;
  pthread_mutex_lock(&g_mu);
  for (int k = 0; k < MAX_SUBS; ++k) {
    sub_t* s = &g_subs[k];
    if (!s->used || s->local_only || !s->active || strcmp(g_nodes[s->node].meid, meid) != 0) continue;
    if (s->e2_instance >= 0 && s->e2_instance != ind.instance) continue;
    h = k;
    break;
  }
  sub_t snap = {0};
  if (h >= 0) snap = g_subs[h];
  pthread_mutex_unlock(&g_mu);
  if (h < 0) {
    ev("indication_unmatched", "\"meid\":\"%s\",\"sub_id\":%d,\"ric_instance_id\":%d,\"sha256\":\"%s\"", meid,
       rmr_sub_id, ind.instance, sha);
    free(ind.hdr.buf);
    free(ind.msg.buf);
    return;
  }
  sm_ag_if_rd_t rd = {0};
  rd.type = INDICATION_MSG_AGENT_IF_ANS_V0;
  rd.ind.type = KPM_STATS_V3_0;
  rd.ind.kpm.ind.hdr = kpm_dec_ind_hdr_asn(ind.hdr.len, ind.hdr.buf);
  rd.ind.kpm.ind.msg = kpm_dec_ind_msg_asn(ind.msg.len, ind.msg.buf);
  rd.ind.kpm.act_def = snap.has_act_def ? &g_subs[h].act_def : NULL;
  int fmt = (int)rd.ind.kpm.ind.msg.type;
  size_t n_ues = fmt == FORMAT_3_INDICATION_MESSAGE ? rd.ind.kpm.ind.msg.frm_3.ue_meas_report_lst_len : 0;
  int deliver = fmt == snap.ind_format;
  ev("indication",
     "\"meid\":\"%s\",\"sub_id\":%d,\"ric_requestor_id\":%d,\"ric_instance_id\":%d,\"ran_function_id\":%d,"
     "\"indication_sn\":%d,\"kpm_format\":%d,\"n_ues\":%zu,\"sha256\":\"%s\",\"length\":%zu,\"delivered\":%s,"
     "\"codec\":\"FlexRIC kpm_dec_ind_*_asn (E2SM-KPM v3.00)\"",
     meid, rmr_sub_id, ind.requestor, ind.instance, ind.ran_function, ind.sn, fmt + 1, n_ues, sha, n,
     deliver ? "true" : "false");
  if (deliver) snap.cb(&rd);
  pthread_mutex_lock(&g_mu);
  if (deliver)
    g_subs[h].n_ind++;
  else
    g_subs[h].n_other_format++;
  pthread_mutex_unlock(&g_mu);
  free_kpm_ind_data(&rd.ind.kpm.ind);
  free(ind.hdr.buf);
  free(ind.msg.buf);
}

/* ============================================================================ thread RMR */
static void* rmr_main(void* arg)
{
  (void)arg;
  char port[16];
  snprintf(port, sizeof(port), "%d", C.rmr_port);
  g_rmr = rmr_init(port, RMR_MAX_RCV_BYTES, RMRFL_NONE);
  if (!g_rmr) {
    ev("rmr_error", "\"detail\":\"rmr_init falhou\"");
    return NULL;
  }
  for (int i = 0; i < 600 && !g_stop && !rmr_ready(g_rmr); ++i) usleep(100000);
  g_rmr_ready = rmr_ready(g_rmr);
  ev("rmr_ready", "\"ready\":%s,\"port\":%d", g_rmr_ready ? "true" : "false", C.rmr_port);
  while (!g_rmr_ready && !g_stop) {
    usleep(500000);
    g_rmr_ready = rmr_ready(g_rmr);
  }
  rmr_mbuf_t* mb = rmr_alloc_msg(g_rmr, 4096);
  while (!g_stop) {
    /* 1) propostas pendentes (30000) */
    pthread_mutex_lock(&g_out_mu);
    out_msg_t* q = g_out_head;
    g_out_head = NULL;
    g_out_tail = &g_out_head;
    pthread_mutex_unlock(&g_out_mu);
    while (q) {
      out_msg_t* nx = q->next;
      size_t len = strlen(q->payload);
      rmr_mbuf_t* s = rmr_alloc_msg(g_rmr, (int)len + 1);
      s->mtype = q->mtype;
      s->sub_id = RMR_VOID_SUBID;
      memcpy(s->payload, q->payload, len);
      s->len = (int)len;
      if (q->meid[0]) rmr_str2meid(s, (unsigned char*)q->meid);
      int state = -1;
      for (int i = 0; i < 20; ++i) {
        s = rmr_send_msg(g_rmr, s);
        state = s ? s->state : -1;
        if (state != RMR_ERR_RETRY) break;
        usleep(50000);
      }
      char sha[65];
      sha256_hex((const uint8_t*)q->payload, len, sha);
      ev("proposal_sent", "\"mtype\":%d,\"meid\":\"%s\",\"rmr_ok\":%s,\"rmr_state\":%d,\"sha256\":\"%s\",\"length\":%zu",
         q->mtype, q->meid, state == RMR_OK ? "true" : "false", state, sha, len);
      if (s) rmr_free_msg(s);
      free(q->payload);
      free(q);
      q = nx;
    }
    /* 2) recepção */
    mb = rmr_torcv_msg(g_rmr, mb, 100);
    if (!mb) {
      mb = rmr_alloc_msg(g_rmr, 4096);
      continue;
    }
    if (mb->state != RMR_OK) continue;
    unsigned char meid[RMR_MAX_MEID + 1] = {0};
    rmr_get_meid(mb, meid);
    if (mb->mtype == RIC_INDICATION) {
      on_indication((const char*)meid, mb->sub_id, mb->payload, (size_t)mb->len);
    } else if (mb->mtype == RDL_ACTION_RESULT) {
      sb_t f = {0};
      sb_put(&f, "\"body\":");
      char* txt = strndup((const char*)mb->payload, (size_t)mb->len);
      sb_jstr(&f, txt);
      free(txt);
      ev_emit("rdl_action_result", f.s);
      free(f.s);
    } else {
      ev("rmr_message", "\"mtype\":%d,\"sub_id\":%d,\"meid\":\"%s\",\"length\":%d", mb->mtype, mb->sub_id, meid,
         mb->len);
    }
  }
  if (mb) rmr_free_msg(mb);
  rmr_close(g_rmr);
  return NULL;
}

/* ============================================================================ monitor (nós, término) */
static void on_signal(int sig)
{
  (void)sig;
  g_stop = 1;
}

static void shutdown_and_exit(void)
{
  for (int h = 0; h < MAX_SUBS; ++h)
    if (g_subs[h].used && g_subs[h].active) delete_e2(h);
  appmgr_deregister();
  ev("stop", NULL);
  _exit(0);
}

static void* monitor_main(void* arg)
{
  (void)arg;
  int tick = 0;
  while (1) {
    if (g_stop) shutdown_and_exit();
    usleep(200000);
    if (++tick % 5 == 0) poll_nodes();
  }
  return NULL;
}

/* ============================================================================ API E42 */
void init_xapp_api(fr_args_t const* args)
{
  (void)args;
  C.name = env_or("XAPP_NAME", "flexric-xapp");
  C.version = env_or("XAPP_VERSION", "0.1.0");
  C.http_host = env_or("XAPP_HTTP_HOST", "127.0.0.1");
  C.rmr_host = env_or("XAPP_RMR_HOST", "127.0.0.1");
  C.http_port = atoi(env_or("RDL_SHIM_HTTP_PORT", "8080"));
  C.rmr_port = atoi(env_or("RDL_SHIM_RMR_PORT", "4560"));
  C.e2mgr = env_or("E2MGR_URL", "http://service-ricplt-e2mgr-http.ricplt:3800");
  C.submgr = env_or("SUBMGR_URL", "http://service-ricplt-submgr-http.ricplt:8088");
  C.appmgr = env_or("APPMGR_URL", "http://service-ricplt-appmgr-http.ricplt:8080");
  C.events_path = env_or("RDL_SHIM_EVENTS", "shim_events.jsonl");
  C.kpm_rf = atoi(env_or("RDL_SHIM_KPM_RF_ID", "200"));
  C.rc_rf = atoi(env_or("RDL_SHIM_RC_RF_ID", "300"));
  C.profile = env_or("RDL_SHIM_PROFILE", "es");
  C.xapp_id = env_or("RDL_SHIM_XAPP_ID", strcmp(C.profile, "xslice") == 0 ? "xslice" : "energy_saving");
  C.priority = atoi(env_or("RDL_SHIM_PRIORITY", "50"));
  C.decision_source = env_or("RDL_SHIM_DECISION_SOURCE", "XAPP_ORIGINAL");
  C.wait_nodes = atoi(env_or("RDL_SHIM_WAIT_NODES", "1"));
  C.slice_index = atoi(env_or("RDL_SHIM_SLICE_INDEX", "0"));
  C.dedicated_param = atoi(env_or("RDL_SHIM_DEDICATED_PARAM_ID", "12"));
  char styles[64];
  snprintf(styles, sizeof(styles), "%s", env_or("RDL_SHIM_KPM_STYLES", "4"));
  for (char* t = strtok(styles, ","); t && C.n_styles < MAX_STYLES; t = strtok(NULL, ",")) C.styles[C.n_styles++] = atoi(t);
  g_events = fopen(C.events_path, "a");
  curl_global_init(CURL_GLOBAL_DEFAULT);
  struct sigaction sa = {.sa_handler = on_signal};
  sigaction(SIGTERM, &sa, NULL);
  sigaction(SIGINT, &sa, NULL);
  ev("start",
     "\"name\":\"%s\",\"profile\":\"%s\",\"xapp_id\":\"%s\",\"kpm_ran_function_id\":%d,\"rc_ran_function_id\":%d,"
     "\"kpm_styles\":\"%s\",\"decision_source\":\"%s\",\"e2sm_kpm\":\"v03.00 (FlexRIC KPM_V3_00)\"",
     C.name, C.profile, C.xapp_id, C.kpm_rf, C.rc_rf, env_or("RDL_SHIM_KPM_STYLES", "4"), C.decision_source);
  pthread_t th;
  pthread_create(&th, NULL, http_main, NULL);
  pthread_detach(th);
  pthread_create(&th, NULL, rmr_main, NULL);
  pthread_detach(th);
  appmgr_register();
  /* como o init do FlexRIC, só volta com o RIC acessível: espera os nós E2 com a função KPM */
  int ready = 0, logged = 0;
  while (!g_stop && (ready = poll_nodes()) < C.wait_nodes) {
    if (!logged++) ev("waiting_e2_nodes", "\"wanted\":%d,\"ready\":%d", C.wait_nodes, ready < 0 ? 0 : ready);
    sleep(1);
  }
  while (!g_stop && !g_rmr_ready) usleep(100000);
  ev("ready", "\"e2_nodes\":%d", ready);
  pthread_create(&th, NULL, monitor_main, NULL);
  pthread_detach(th);
}

bool try_stop_xapp_api(void) { return g_stop != 0; }

static int style_allowed(int style_enum)
{
  for (int i = 0; i < C.n_styles; ++i)
    if (C.styles[i] - 1 == style_enum) return 1;
  return 0;
}

e2_node_arr_xapp_t e2_nodes_xapp_api(void)
{
  e2_node_arr_xapp_t arr = {0};
  pthread_mutex_lock(&g_mu);
  int idx[MAX_NODES], m = 0;
  for (int i = 0; i < g_n_nodes; ++i)
    if (g_nodes[i].connected == 1 && g_nodes[i].has_kpm) idx[m++] = i;
  arr.len = (uint8_t)m;
  arr.n = calloc((size_t)(m ? m : 1), sizeof(e2_node_connected_xapp_t));
  for (int k = 0; k < m; ++k) {
    node_t* nd = &g_nodes[idx[k]];
    e2_node_connected_xapp_t* n = &arr.n[k];
    n->id = nd->id;
    n->id.cu_du_id = NULL;
    n->len_rf = nd->has_rc ? 2 : 1;
    n->rf = calloc(n->len_rf, sizeof(sm_ran_function_t));
    /* KPM: a definição do E2 Setup do nó, decodificada pelo FlexRIC; ID 2 = SM_KPM_ID */
    kpm_ran_function_def_t d = kpm_dec_func_def_asn(nd->kpm_def.len, nd->kpm_def.buf);
    size_t keep = 0;
    for (size_t s = 0; s < d.sz_ric_report_style_list; ++s) {
      if (style_allowed((int)d.ric_report_style_list[s].report_style_type)) {
        if (keep != s) {
          ric_report_style_item_t tmp = d.ric_report_style_list[keep];
          d.ric_report_style_list[keep] = d.ric_report_style_list[s];
          d.ric_report_style_list[s] = tmp;
        }
        keep++;
      }
    }
    /* os estilos descartados continuam alocados depois de 'keep' e são liberados aqui */
    for (size_t s = keep; s < d.sz_ric_report_style_list; ++s) free_ric_report_style_item(&d.ric_report_style_list[s]);
    d.sz_ric_report_style_list = keep;
    if (keep == 0) {
      free(d.ric_report_style_list);
      d.ric_report_style_list = NULL;
    }
    n->rf[0].id = 2;
    n->rf[0].rev = (uint16_t)nd->kpm_rev;
    n->rf[0].defn.type = KPM_RAN_FUNC_DEF_E;
    n->rf[0].defn.kpm = d;
    n->rf[0].oid = cp_str_to_ba(nd->kpm_oid);
    if (nd->has_rc) {
      /* RC: a xApp só usa o ID (SM_RC_ID = 3) para o controle; a definição E2SM-RC v3.01 do nó não é decodificada */
      n->rf[1].id = 3;
      n->rf[1].rev = 1;
      n->rf[1].defn.type = RC_RAN_FUNC_DEF_E;
      n->rf[1].defn.rc.name.name = cp_str_to_ba("ORAN-E2SM-RC");
      n->rf[1].defn.rc.name.oid = cp_str_to_ba(nd->rc_oid);
      n->rf[1].defn.rc.name.description = cp_str_to_ba("RAN Control");
      n->rf[1].oid = cp_str_to_ba(nd->rc_oid);
    }
    ev("e2_node_presented", "\"meid\":\"%s\",\"nb_id\":%u,\"report_styles\":%zu,\"kpm_definition_bytes\":%zu", nd->meid,
       nd->id.nb_id.nb_id, keep, nd->kpm_def.len);
  }
  pthread_mutex_unlock(&g_mu);
  return arr;
}

static int node_of_id(global_e2_node_id_t const* id)
{
  for (int i = 0; i < g_n_nodes; ++i)
    if (g_nodes[i].id.nb_id.nb_id == id->nb_id.nb_id && g_nodes[i].id.plmn.mcc == id->plmn.mcc &&
        g_nodes[i].id.plmn.mnc == id->plmn.mnc)
      return i;
  return -1;
}

sm_ans_xapp_t report_sm_xapp_api(global_e2_node_id_t* id, uint32_t rf_id, void* data, sm_cb handler)
{
  sm_ans_xapp_t ans = {0};
  pthread_mutex_lock(&g_mu);
  int node = node_of_id(id);
  int h = -1;
  for (int k = 0; k < MAX_SUBS; ++k)
    if (!g_subs[k].used) {
      h = k;
      break;
    }
  if (node < 0 || h < 0) {
    pthread_mutex_unlock(&g_mu);
    ans.success = false;
    ans.u.reason = "shim osc: nó desconhecido ou limite de subscrições";
    return ans;
  }
  sub_t* s = &g_subs[h];
  memset(s, 0, sizeof(*s));
  s->used = 1;
  s->node = node;
  s->rf_xapp = rf_id;
  s->cb = handler;
  s->e2_instance = -1;
  pthread_mutex_unlock(&g_mu);
  if (rf_id != 2) {
    /* MAC/RLC/PDCP/GTP do FlexRIC: o nó não anuncia; aceita só no shim, sem Indications */
    s->local_only = 1;
    ev("subscription_local_only",
       "\"meid\":\"%s\",\"ran_function_id\":%u,\"reason\":\"RAN Function não anunciada pelo nó E2; sem subscrição E2 e "
       "sem Indications\"",
       g_nodes[node].meid, rf_id);
    ans.success = true;
    ans.u.handle = h + 1;
    return ans;
  }
  kpm_sub_data_t const* sd = (kpm_sub_data_t const*)data;
  assert(sd != NULL && sd->sz_ad >= 1);
  s->trigger = kpm_enc_event_trigger_asn(&sd->ev_trg_def);
  s->action = kpm_enc_action_def_asn(&sd->ad[0]);
  /* cópia própria da Action Definition (o callback recebe um ponteiro para ela, como no FlexRIC) */
  s->act_def = kpm_dec_action_def_asn(s->action.len, s->action.buf);
  s->has_act_def = 1;
  s->ind_format = ind_format_of(&sd->ad[0]);
  if (!subscribe_e2(h)) {
    ans.success = false;
    ans.u.reason = "shim osc: SubMgr recusou a subscrição";
    return ans;
  }
  ans.success = true;
  ans.u.handle = h + 1;
  return ans;
}

void rm_report_sm_xapp_api(int const handle)
{
  int h = handle - 1;
  if (h < 0 || h >= MAX_SUBS || !g_subs[h].used) return;
  if (g_subs[h].active) delete_e2(h);
  g_subs[h].used = 0;
}

/* folhas da árvore de RAN Parameters: " id/id/...=tipo:valor" (mesmo formato do backend ns-3, e42_shim.c) */
static void walk_param(seq_ran_param_t const* p, const char* prefix, sb_t* out, int* n);

static void walk_val(ran_param_val_type_t const* v, const char* path, sb_t* out, int* n)
{
  ran_parameter_value_t const* leaf = NULL;
  switch (v->type) {
    case ELEMENT_KEY_FLAG_TRUE_RAN_PARAMETER_VAL_TYPE: leaf = v->flag_true; break;
    case ELEMENT_KEY_FLAG_FALSE_RAN_PARAMETER_VAL_TYPE: leaf = v->flag_false; break;
    case STRUCTURE_RAN_PARAMETER_VAL_TYPE:
      if (v->strct)
        for (size_t i = 0; i < v->strct->sz_ran_param_struct; ++i) walk_param(&v->strct->ran_param_struct[i], path, out, n);
      return;
    case LIST_RAN_PARAMETER_VAL_TYPE:
      if (v->lst)
        for (size_t i = 0; i < v->lst->sz_lst_ran_param; ++i) {
          char p2[200];
          snprintf(p2, sizeof(p2), "%s[%zu]", path, i);
          ran_param_struct_t const* s = &v->lst->lst_ran_param[i].ran_param_struct;
          for (size_t j = 0; j < s->sz_ran_param_struct; ++j) walk_param(&s->ran_param_struct[j], p2, out, n);
        }
      return;
    default: return;
  }
  if (leaf == NULL) return;
  switch (leaf->type) {
    case INTEGER_RAN_PARAMETER_VALUE: sb_printf(out, " %s=i:%ld", path, (long)leaf->int_ran); break;
    case REAL_RAN_PARAMETER_VALUE: sb_printf(out, " %s=r:%g", path, leaf->real_ran); break;
    case BOOLEAN_RAN_PARAMETER_VALUE: sb_printf(out, " %s=b:%d", path, (int)leaf->bool_ran); break;
    case OCTET_STRING_RAN_PARAMETER_VALUE:
    case PRINTABLESTRING_RAN_PARAMETER_VALUE:
    case BIT_STRING_RAN_PARAMETER_VALUE: {
      byte_array_t ba = leaf->type == OCTET_STRING_RAN_PARAMETER_VALUE ? leaf->octet_str_ran
                        : leaf->type == BIT_STRING_RAN_PARAMETER_VALUE ? leaf->bit_str_ran
                                                                        : leaf->printable_str_ran;
      sb_printf(out, " %s=s:", path);
      sb_hex(out, ba.buf, ba.len);
      break;
    }
    default: return;
  }
  (*n)++;
}

static void walk_param(seq_ran_param_t const* p, const char* prefix, sb_t* out, int* n)
{
  char path[200];
  snprintf(path, sizeof(path), "%s%s%u", prefix, prefix[0] ? "/" : "", p->ran_param_id);
  walk_val(&p->ran_param_val, path, out, n);
}

/* valor inteiro da k-ésima folha cujo último ID é 'param' (ordem da árvore) */
static int nth_int_leaf(const char* leaves, int param, int k, long* out)
{
  char suffix[32];
  snprintf(suffix, sizeof(suffix), "/%d=i:", param);
  int seen = 0;
  for (const char* p = strstr(leaves, suffix); p; p = strstr(p + 1, suffix)) {
    if (seen++ == k) {
      *out = strtol(p + strlen(suffix), NULL, 10);
      return 1;
    }
  }
  return 0;
}

/* primeira folha octet string de 1 caractere '1'..'9' (célula do ES Orange) */
static int cell_digit_leaf(const char* leaves)
{
  for (const char* p = strstr(leaves, "=s:"); p; p = strstr(p + 1, "=s:")) {
    const char* h = p + 3;
    if (isxdigit((unsigned char)h[0]) && isxdigit((unsigned char)h[1]) && (h[2] == ' ' || h[2] == '\0')) {
      int c = hexval(h[0]) << 4 | hexval(h[1]);
      if (c >= '1' && c <= '9') return c - '0';
    }
  }
  return -1;
}

/*
 * RC Control -> proposta da RDL (RMR 30000). Mapeamento igual ao do driver do backend ns-3
 * (scripts/closed_loop/flexric_driver.py, map_control):
 *   - xSlice, estilo 2 ação 6 (Slice-level PRB quota): PRB_QUOTA = PRB dedicado da fatia RDL_SHIM_SLICE_INDEX;
 *   - ES Orange, estilo 3 ação 1 (Handover Control): HANDOVER, valor = célula de destino, ue = ran_ue_id;
 *   - ES Orange, estilo ENERGY_STATE (300): CELL_STATE = 0 na célula indicada.
 * Os bytes E2SM-RC (cabeçalho e mensagem) codificados pelo FlexRIC vão na proposta (campo e2sm_rc).
 */
sm_ans_xapp_t control_sm_xapp_api(global_e2_node_id_t* id, uint32_t rf_id, void* wr)
{
  sm_ans_xapp_t ans = {.success = true};
  if (rf_id != 3 || wr == NULL) {
    ans.success = false;
    ans.u.reason = "shim osc: só RC (3) é encaminhado";
    return ans;
  }
  pthread_mutex_lock(&g_mu);
  int node = node_of_id(id);
  char meid[128];
  snprintf(meid, sizeof(meid), "%s", node >= 0 ? g_nodes[node].meid : "");
  pthread_mutex_unlock(&g_mu);
  rc_ctrl_req_data_t const* c = (rc_ctrl_req_data_t const*)wr;
  long style = -1, act = -1, ue = -1;
  if (c->hdr.format == FORMAT_1_E2SM_RC_CTRL_HDR) {
    style = c->hdr.frmt_1.ric_style_type;
    act = c->hdr.frmt_1.ctrl_act_id;
    if (c->hdr.frmt_1.ue_id.type == GNB_UE_ID_E2SM && c->hdr.frmt_1.ue_id.gnb.ran_ue_id)
      ue = (long)*c->hdr.frmt_1.ue_id.gnb.ran_ue_id;
  }
  byte_array_t hdr = rc_enc_ctrl_hdr_asn(&c->hdr);
  byte_array_t msg = rc_enc_ctrl_msg_asn(&c->msg);
  sb_t leaves = {0};
  sb_put(&leaves, "");
  int n_leaves = 0;
  if (c->msg.format == FORMAT_1_E2SM_RC_CTRL_MSG)
    for (size_t i = 0; i < c->msg.frmt_1.sz_ran_param; ++i) walk_param(&c->msg.frmt_1.ran_param[i], "", &leaves, &n_leaves);
  const char* parameter = NULL;
  double value = 0;
  char note[160] = "";
  if (!strcmp(C.profile, "xslice") && style == 2 && act == 6) {
    long ded;
    if (nth_int_leaf(leaves.s, C.dedicated_param, C.slice_index, &ded)) {
      parameter = "PRB_QUOTA";
      value = (double)ded;
      snprintf(note, sizeof(note), "fatia %d, PRB dedicado %ld", C.slice_index, ded);
    } else {
      snprintf(note, sizeof(note), "fatia %d ausente no controle", C.slice_index);
    }
  } else if (!strcmp(C.profile, "es")) {
    int cell = cell_digit_leaf(leaves.s);
    if (cell < 0) {
      snprintf(note, sizeof(note), "sem célula no controle");
    } else if (style == 3 && act == 1) {
      parameter = "HANDOVER";
      value = cell;
      snprintf(note, sizeof(note), "UE %ld para a célula %d", ue, cell);
    } else {
      parameter = "CELL_STATE";
      value = 0;
      snprintf(note, sizeof(note), "célula %d, estilo %ld ação %ld", cell, style, act);
    }
  } else {
    snprintf(note, sizeof(note), "controle sem mapeamento (estilo %ld, ação %ld)", style, act);
  }
  char hsha[65], msha[65];
  sha256_hex(hdr.buf, hdr.len, hsha);
  sha256_hex(msg.buf, msg.len, msha);
  sb_t e2 = {0};
  sb_printf(&e2,
            "{\"ran_function_id\":%d,\"codec\":\"FlexRIC rc_enc_ctrl_*_asn (E2SM-RC v1.03)\",\"style\":%ld,\"action\":%ld,"
            "\"ran_ue_id\":%ld,\"header_hex\":\"",
            C.rc_rf, style, act, ue);
  sb_hex(&e2, hdr.buf, hdr.len);
  sb_printf(&e2, "\",\"header_sha256\":\"%s\",\"message_hex\":\"", hsha);
  sb_hex(&e2, msg.buf, msg.len);
  sb_printf(&e2, "\",\"message_sha256\":\"%s\",\"leaves\":", msha);
  sb_jstr(&e2, leaves.s);
  sb_put(&e2, "}");
  if (parameter) {
    static long seq = 0;
    sb_t p = {0};
    sb_put(&p, "{\"xapp_id\":");
    sb_jstr(&p, C.xapp_id);
    sb_put(&p, ",\"node_id\":");
    sb_jstr(&p, meid);
    sb_printf(&p, ",\"parameter\":\"%s\",\"value\":%g,\"priority\":%d,\"ue\":%ld,\"xapp_impl\":\"original\","
                  "\"decision_source\":",
              parameter, value, C.priority, ue);
    sb_jstr(&p, C.decision_source);
    sb_printf(&p, ",\"id\":\"%s-%s-%ld\",\"transport\":\"libe42_shim/osc\",\"e2sm_rc\":%s}", C.xapp_id, parameter, ++seq,
              e2.s);
    outbox_push(RDL_ACTION_PROPOSAL, meid, p.s);
  }
  sb_t f = {0};
  sb_printf(&f, "\"meid\":\"%s\",\"parameter\":", meid);
  sb_jstr(&f, parameter ? parameter : "");
  sb_printf(&f, ",\"value\":%g,\"proposal\":%s,\"note\":", value, parameter ? "true" : "false");
  sb_jstr(&f, note);
  sb_printf(&f, ",\"e2sm_rc\":%s", e2.s);
  ev_emit("rc_control", f.s);
  free(f.s);
  free(e2.s);
  free(leaves.s);
  free_byte_array(hdr);
  free_byte_array(msg);
  return ans;
}
