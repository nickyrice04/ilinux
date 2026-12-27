/*
 * glmatrix.c -- OpenGL "state-shape coverage matrix" for driver qualification.
 *
 * Every scene exercises one hardware state shape (varying layout, stencil
 * export, polygon mode, MSAA, layered rendering, compute, ...) in its own
 * FBO, reads the result back as RGBA8 and prints exactly one JSON line with a
 * SHA-256 of the image (plus any scene-specific verified values).  Dumps can be
 * compared between drivers with compare.py.
 *
 * Context: EGL surfaceless platform, desktop OpenGL core profile 4.6..3.3,
 * no surface.  All GL entry points are loaded through eglGetProcAddress, so
 * the binary links only against libEGL (+libm) and works with any vendor.
 *
 * Build: see build.sh.  Usage: glmatrix --help.
 */
#define _POSIX_C_SOURCE 200809L
#define EGL_NO_X11 1
#define MESA_EGL_NO_X11_HEADERS 1

#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GL/glcorearb.h>

#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <poll.h>
#include <signal.h>
#include <stdarg.h>
#include <stdatomic.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define GLMATRIX_VERSION "1.0"
#define PI_F 3.14159265358979323846f

/* ------------------------------------------------------------------------ */
/* GL entry points (all loaded with eglGetProcAddress)                       */
/* ------------------------------------------------------------------------ */

#define GL_FUNCS_REQ(X) \
  X(PFNGLGETSTRINGPROC, glGetString) \
  X(PFNGLGETSTRINGIPROC, glGetStringi) \
  X(PFNGLGETINTEGERVPROC, glGetIntegerv) \
  X(PFNGLGETFLOATVPROC, glGetFloatv) \
  X(PFNGLGETERRORPROC, glGetError) \
  X(PFNGLFINISHPROC, glFinish) \
  X(PFNGLENABLEPROC, glEnable) \
  X(PFNGLDISABLEPROC, glDisable) \
  X(PFNGLVIEWPORTPROC, glViewport) \
  X(PFNGLSCISSORPROC, glScissor) \
  X(PFNGLCLEARPROC, glClear) \
  X(PFNGLCLEARCOLORPROC, glClearColor) \
  X(PFNGLCLEARDEPTHPROC, glClearDepth) \
  X(PFNGLCLEARSTENCILPROC, glClearStencil) \
  X(PFNGLCLEARBUFFERFVPROC, glClearBufferfv) \
  X(PFNGLCLEARBUFFERUIVPROC, glClearBufferuiv) \
  X(PFNGLCLEARBUFFERFIPROC, glClearBufferfi) \
  X(PFNGLREADPIXELSPROC, glReadPixels) \
  X(PFNGLREADBUFFERPROC, glReadBuffer) \
  X(PFNGLDRAWBUFFERSPROC, glDrawBuffers) \
  X(PFNGLPIXELSTOREIPROC, glPixelStorei) \
  X(PFNGLGENFRAMEBUFFERSPROC, glGenFramebuffers) \
  X(PFNGLDELETEFRAMEBUFFERSPROC, glDeleteFramebuffers) \
  X(PFNGLBINDFRAMEBUFFERPROC, glBindFramebuffer) \
  X(PFNGLFRAMEBUFFERTEXTURE2DPROC, glFramebufferTexture2D) \
  X(PFNGLFRAMEBUFFERTEXTUREPROC, glFramebufferTexture) \
  X(PFNGLFRAMEBUFFERTEXTURELAYERPROC, glFramebufferTextureLayer) \
  X(PFNGLFRAMEBUFFERRENDERBUFFERPROC, glFramebufferRenderbuffer) \
  X(PFNGLCHECKFRAMEBUFFERSTATUSPROC, glCheckFramebufferStatus) \
  X(PFNGLBLITFRAMEBUFFERPROC, glBlitFramebuffer) \
  X(PFNGLGENRENDERBUFFERSPROC, glGenRenderbuffers) \
  X(PFNGLDELETERENDERBUFFERSPROC, glDeleteRenderbuffers) \
  X(PFNGLBINDRENDERBUFFERPROC, glBindRenderbuffer) \
  X(PFNGLRENDERBUFFERSTORAGEPROC, glRenderbufferStorage) \
  X(PFNGLRENDERBUFFERSTORAGEMULTISAMPLEPROC, glRenderbufferStorageMultisample) \
  X(PFNGLGETRENDERBUFFERPARAMETERIVPROC, glGetRenderbufferParameteriv) \
  X(PFNGLGENTEXTURESPROC, glGenTextures) \
  X(PFNGLDELETETEXTURESPROC, glDeleteTextures) \
  X(PFNGLBINDTEXTUREPROC, glBindTexture) \
  X(PFNGLACTIVETEXTUREPROC, glActiveTexture) \
  X(PFNGLTEXIMAGE2DPROC, glTexImage2D) \
  X(PFNGLTEXIMAGE3DPROC, glTexImage3D) \
  X(PFNGLTEXSUBIMAGE2DPROC, glTexSubImage2D) \
  X(PFNGLTEXPARAMETERIPROC, glTexParameteri) \
  X(PFNGLGENERATEMIPMAPPROC, glGenerateMipmap) \
  X(PFNGLCOPYTEXSUBIMAGE2DPROC, glCopyTexSubImage2D) \
  X(PFNGLGETTEXIMAGEPROC, glGetTexImage) \
  X(PFNGLCREATESHADERPROC, glCreateShader) \
  X(PFNGLSHADERSOURCEPROC, glShaderSource) \
  X(PFNGLCOMPILESHADERPROC, glCompileShader) \
  X(PFNGLGETSHADERIVPROC, glGetShaderiv) \
  X(PFNGLGETSHADERINFOLOGPROC, glGetShaderInfoLog) \
  X(PFNGLDELETESHADERPROC, glDeleteShader) \
  X(PFNGLCREATEPROGRAMPROC, glCreateProgram) \
  X(PFNGLATTACHSHADERPROC, glAttachShader) \
  X(PFNGLLINKPROGRAMPROC, glLinkProgram) \
  X(PFNGLGETPROGRAMIVPROC, glGetProgramiv) \
  X(PFNGLGETPROGRAMINFOLOGPROC, glGetProgramInfoLog) \
  X(PFNGLUSEPROGRAMPROC, glUseProgram) \
  X(PFNGLDELETEPROGRAMPROC, glDeleteProgram) \
  X(PFNGLTRANSFORMFEEDBACKVARYINGSPROC, glTransformFeedbackVaryings) \
  X(PFNGLGETUNIFORMLOCATIONPROC, glGetUniformLocation) \
  X(PFNGLUNIFORM1IPROC, glUniform1i) \
  X(PFNGLUNIFORM1UIPROC, glUniform1ui) \
  X(PFNGLUNIFORM1FPROC, glUniform1f) \
  X(PFNGLUNIFORM2FPROC, glUniform2f) \
  X(PFNGLUNIFORM3FPROC, glUniform3f) \
  X(PFNGLUNIFORM4FPROC, glUniform4f) \
  X(PFNGLUNIFORM4FVPROC, glUniform4fv) \
  X(PFNGLUNIFORMMATRIX4FVPROC, glUniformMatrix4fv) \
  X(PFNGLGETUNIFORMBLOCKINDEXPROC, glGetUniformBlockIndex) \
  X(PFNGLUNIFORMBLOCKBINDINGPROC, glUniformBlockBinding) \
  X(PFNGLGENVERTEXARRAYSPROC, glGenVertexArrays) \
  X(PFNGLDELETEVERTEXARRAYSPROC, glDeleteVertexArrays) \
  X(PFNGLBINDVERTEXARRAYPROC, glBindVertexArray) \
  X(PFNGLGENBUFFERSPROC, glGenBuffers) \
  X(PFNGLDELETEBUFFERSPROC, glDeleteBuffers) \
  X(PFNGLBINDBUFFERPROC, glBindBuffer) \
  X(PFNGLBUFFERDATAPROC, glBufferData) \
  X(PFNGLGETBUFFERSUBDATAPROC, glGetBufferSubData) \
  X(PFNGLBINDBUFFERBASEPROC, glBindBufferBase) \
  X(PFNGLBINDBUFFERRANGEPROC, glBindBufferRange) \
  X(PFNGLVERTEXATTRIBPOINTERPROC, glVertexAttribPointer) \
  X(PFNGLVERTEXATTRIBIPOINTERPROC, glVertexAttribIPointer) \
  X(PFNGLENABLEVERTEXATTRIBARRAYPROC, glEnableVertexAttribArray) \
  X(PFNGLVERTEXATTRIBDIVISORPROC, glVertexAttribDivisor) \
  X(PFNGLDRAWARRAYSPROC, glDrawArrays) \
  X(PFNGLDRAWELEMENTSPROC, glDrawElements) \
  X(PFNGLDRAWARRAYSINSTANCEDPROC, glDrawArraysInstanced) \
  X(PFNGLPRIMITIVERESTARTINDEXPROC, glPrimitiveRestartIndex) \
  X(PFNGLBLENDFUNCPROC, glBlendFunc) \
  X(PFNGLBLENDFUNCSEPARATEPROC, glBlendFuncSeparate) \
  X(PFNGLBLENDEQUATIONPROC, glBlendEquation) \
  X(PFNGLBLENDEQUATIONSEPARATEPROC, glBlendEquationSeparate) \
  X(PFNGLBLENDCOLORPROC, glBlendColor) \
  X(PFNGLCOLORMASKPROC, glColorMask) \
  X(PFNGLLOGICOPPROC, glLogicOp) \
  X(PFNGLDEPTHFUNCPROC, glDepthFunc) \
  X(PFNGLDEPTHMASKPROC, glDepthMask) \
  X(PFNGLDEPTHRANGEPROC, glDepthRange) \
  X(PFNGLSTENCILFUNCPROC, glStencilFunc) \
  X(PFNGLSTENCILOPPROC, glStencilOp) \
  X(PFNGLSTENCILMASKPROC, glStencilMask) \
  X(PFNGLPOLYGONMODEPROC, glPolygonMode) \
  X(PFNGLPOLYGONOFFSETPROC, glPolygonOffset) \
  X(PFNGLLINEWIDTHPROC, glLineWidth) \
  X(PFNGLPOINTSIZEPROC, glPointSize) \
  X(PFNGLPOINTPARAMETERIPROC, glPointParameteri) \
  X(PFNGLCULLFACEPROC, glCullFace) \
  X(PFNGLFRONTFACEPROC, glFrontFace) \
  X(PFNGLPROVOKINGVERTEXPROC, glProvokingVertex) \
  X(PFNGLSAMPLECOVERAGEPROC, glSampleCoverage) \
  X(PFNGLGENQUERIESPROC, glGenQueries) \
  X(PFNGLDELETEQUERIESPROC, glDeleteQueries) \
  X(PFNGLBEGINQUERYPROC, glBeginQuery) \
  X(PFNGLENDQUERYPROC, glEndQuery) \
  X(PFNGLGETQUERYOBJECTUIVPROC, glGetQueryObjectuiv) \
  X(PFNGLBEGINTRANSFORMFEEDBACKPROC, glBeginTransformFeedback) \
  X(PFNGLENDTRANSFORMFEEDBACKPROC, glEndTransformFeedback) \
  X(PFNGLMAPBUFFERRANGEPROC, glMapBufferRange) \
  X(PFNGLUNMAPBUFFERPROC, glUnmapBuffer) \
  X(PFNGLCOPYBUFFERSUBDATAPROC, glCopyBufferSubData) \
  X(PFNGLFENCESYNCPROC, glFenceSync) \
  X(PFNGLCLIENTWAITSYNCPROC, glClientWaitSync) \
  X(PFNGLDELETESYNCPROC, glDeleteSync) \
  X(PFNGLGETQUERYOBJECTUI64VPROC, glGetQueryObjectui64v) \
  X(PFNGLCOMPRESSEDTEXIMAGE2DPROC, glCompressedTexImage2D) \
  X(PFNGLGETINTEGER64VPROC, glGetInteger64v) \
  X(PFNGLDRAWELEMENTSINSTANCEDPROC, glDrawElementsInstanced)

/* Newer than GL 3.3 core (or extension-only): may legitimately be absent.
 * Scenes gate on the context version before calling these. */
#define GL_FUNCS_OPT(X) \
  X(PFNGLMINSAMPLESHADINGPROC, glMinSampleShading) \
  X(PFNGLPATCHPARAMETERIPROC, glPatchParameteri) \
  X(PFNGLVIEWPORTINDEXEDFPROC, glViewportIndexedf) \
  X(PFNGLMULTIDRAWELEMENTSINDIRECTPROC, glMultiDrawElementsIndirect) \
  X(PFNGLDISPATCHCOMPUTEPROC, glDispatchCompute) \
  X(PFNGLMEMORYBARRIERPROC, glMemoryBarrier) \
  X(PFNGLBINDIMAGETEXTUREPROC, glBindImageTexture) \
  X(PFNGLTEXSTORAGE2DPROC, glTexStorage2D) \
  X(PFNGLDEBUGMESSAGECALLBACKPROC, glDebugMessageCallback) \
  X(PFNGLDEBUGMESSAGECONTROLPROC, glDebugMessageControl) \
  X(PFNGLCLEARBUFFERSUBDATAPROC, glClearBufferSubData) \
  X(PFNGLCOPYIMAGESUBDATAPROC, glCopyImageSubData) \
  X(PFNGLBUFFERSTORAGEPROC, glBufferStorage) \
  X(PFNGLMULTIDRAWARRAYSINDIRECTPROC, glMultiDrawArraysIndirect) \
  X(PFNGLTEXSTORAGE3DPROC, glTexStorage3D)

#define GL_DECL(type, name) static type name;
GL_FUNCS_REQ(GL_DECL)
GL_FUNCS_OPT(GL_DECL)
#undef GL_DECL

/* ------------------------------------------------------------------------ */
/* SHA-256 (straightforward FIPS 180-4 implementation)                       */
/* ------------------------------------------------------------------------ */

typedef struct { uint32_t h[8]; uint64_t len; uint8_t buf[64]; size_t n; } Sha256;

static const uint32_t SHA_K[64] = {
  0x428a2f98u, 0x71374491u, 0xb5c0fbcfu, 0xe9b5dba5u, 0x3956c25bu, 0x59f111f1u, 0x923f82a4u, 0xab1c5ed5u,
  0xd807aa98u, 0x12835b01u, 0x243185beu, 0x550c7dc3u, 0x72be5d74u, 0x80deb1feu, 0x9bdc06a7u, 0xc19bf174u,
  0xe49b69c1u, 0xefbe4786u, 0x0fc19dc6u, 0x240ca1ccu, 0x2de92c6fu, 0x4a7484aau, 0x5cb0a9dcu, 0x76f988dau,
  0x983e5152u, 0xa831c66du, 0xb00327c8u, 0xbf597fc7u, 0xc6e00bf3u, 0xd5a79147u, 0x06ca6351u, 0x14292967u,
  0x27b70a85u, 0x2e1b2138u, 0x4d2c6dfcu, 0x53380d13u, 0x650a7354u, 0x766a0abbu, 0x81c2c92eu, 0x92722c85u,
  0xa2bfe8a1u, 0xa81a664bu, 0xc24b8b70u, 0xc76c51a3u, 0xd192e819u, 0xd6990624u, 0xf40e3585u, 0x106aa070u,
  0x19a4c116u, 0x1e376c08u, 0x2748774cu, 0x34b0bcb5u, 0x391c0cb3u, 0x4ed8aa4au, 0x5b9cca4fu, 0x682e6ff3u,
  0x748f82eeu, 0x78a5636fu, 0x84c87814u, 0x8cc70208u, 0x90befffau, 0xa4506cebu, 0xbef9a3f7u, 0xc67178f2u};

#define ROR32(x, n) (((x) >> (n)) | ((x) << (32 - (n))))

static void sha_block(Sha256 *s, const uint8_t *p) {
  uint32_t w[64], a, b, c, d, e, f, g, h;
  for (int i = 0; i < 16; i++)
    w[i] = (uint32_t)p[4 * i] << 24 | (uint32_t)p[4 * i + 1] << 16 | (uint32_t)p[4 * i + 2] << 8 | p[4 * i + 3];
  for (int i = 16; i < 64; i++) {
    uint32_t s0 = ROR32(w[i - 15], 7) ^ ROR32(w[i - 15], 18) ^ (w[i - 15] >> 3);
    uint32_t s1 = ROR32(w[i - 2], 17) ^ ROR32(w[i - 2], 19) ^ (w[i - 2] >> 10);
    w[i] = w[i - 16] + s0 + w[i - 7] + s1;
  }
  a = s->h[0]; b = s->h[1]; c = s->h[2]; d = s->h[3];
  e = s->h[4]; f = s->h[5]; g = s->h[6]; h = s->h[7];
  for (int i = 0; i < 64; i++) {
    uint32_t S1 = ROR32(e, 6) ^ ROR32(e, 11) ^ ROR32(e, 25);
    uint32_t ch = (e & f) ^ (~e & g);
    uint32_t t1 = h + S1 + ch + SHA_K[i] + w[i];
    uint32_t S0 = ROR32(a, 2) ^ ROR32(a, 13) ^ ROR32(a, 22);
    uint32_t mj = (a & b) ^ (a & c) ^ (b & c);
    uint32_t t2 = S0 + mj;
    h = g; g = f; f = e; e = d + t1; d = c; c = b; b = a; a = t1 + t2;
  }
  s->h[0] += a; s->h[1] += b; s->h[2] += c; s->h[3] += d;
  s->h[4] += e; s->h[5] += f; s->h[6] += g; s->h[7] += h;
}

static void sha_init(Sha256 *s) {
  static const uint32_t iv[8] = {0x6a09e667u, 0xbb67ae85u, 0x3c6ef372u, 0xa54ff53au,
                                 0x510e527fu, 0x9b05688cu, 0x1f83d9abu, 0x5be0cd19u};
  memcpy(s->h, iv, sizeof iv);
  s->len = 0;
  s->n = 0;
}

static void sha_update(Sha256 *s, const void *data, size_t len) {
  const uint8_t *p = data;
  s->len += len;
  while (len) {
    size_t take = 64 - s->n;
    if (take > len) take = len;
    memcpy(s->buf + s->n, p, take);
    s->n += take; p += take; len -= take;
    if (s->n == 64) { sha_block(s, s->buf); s->n = 0; }
  }
}

static void sha_final_hex(Sha256 *s, char out[65]) {
  uint64_t bits = s->len * 8;
  uint8_t pad = 0x80, z = 0, lenb[8];
  sha_update(s, &pad, 1);
  while (s->n != 56) sha_update(s, &z, 1);
  for (int i = 0; i < 8; i++) lenb[i] = (uint8_t)(bits >> (56 - 8 * i));
  sha_update(s, lenb, 8);
  for (int i = 0; i < 8; i++) snprintf(out + 8 * i, 9, "%08x", s->h[i]);
  out[64] = 0;
}

/* ------------------------------------------------------------------------ */
/* Small growable string / JSON helpers                                      */
/* ------------------------------------------------------------------------ */

typedef struct { char *p; size_t n, cap; } Str;

static void s_reserve(Str *s, size_t add) {
  if (s->n + add + 1 <= s->cap) return;
  size_t nc = s->cap ? s->cap : 256;
  while (nc < s->n + add + 1) nc *= 2;
  char *np = realloc(s->p, nc);
  if (!np) { fputs("glmatrix: out of memory\n", stderr); _exit(70); }
  s->p = np;
  s->cap = nc;
}
static void s_putn(Str *s, const void *d, size_t n) {
  s_reserve(s, n);
  memcpy(s->p + s->n, d, n);
  s->n += n;
  s->p[s->n] = 0;
}
static void s_puts(Str *s, const char *d) { s_putn(s, d, strlen(d)); }
static void s_putc(Str *s, char c) { s_putn(s, &c, 1); }
static void s_printf(Str *s, const char *fmt, ...) __attribute__((format(printf, 2, 3)));
static void s_printf(Str *s, const char *fmt, ...) {
  va_list ap, ap2;
  va_start(ap, fmt);
  va_copy(ap2, ap);
  int n = vsnprintf(NULL, 0, fmt, ap);
  va_end(ap);
  if (n > 0) {
    s_reserve(s, (size_t)n);
    vsnprintf(s->p + s->n, (size_t)n + 1, fmt, ap2);
    s->n += (size_t)n;
  }
  va_end(ap2);
}
static const char *s_cstr(const Str *s) { return s->p ? s->p : ""; }
static void s_clear(Str *s) { s->n = 0; if (s->p) s->p[0] = 0; }
static void s_free(Str *s) { free(s->p); s->p = NULL; s->n = s->cap = 0; }

/* Quoted JSON string; bytes outside printable ASCII are escaped as \u00XX so
 * the output is always valid JSON whatever the driver prints. */
static void s_json(Str *s, const char *t) {
  if (!t) { s_puts(s, "null"); return; }
  s_putc(s, '"');
  for (const unsigned char *u = (const unsigned char *)t; *u; u++) {
    unsigned c = *u;
    if (c == '"' || c == '\\') { s_putc(s, '\\'); s_putc(s, (char)c); }
    else if (c == '\n') s_puts(s, "\\n");
    else if (c == '\t') s_puts(s, "\\t");
    else if (c == '\r') s_puts(s, "\\r");
    else if (c < 0x20 || c >= 0x7f) s_printf(s, "\\u%04x", c);
    else s_putc(s, (char)c);
  }
  s_putc(s, '"');
}

/* ------------------------------------------------------------------------ */
/* Global run / scene state                                                  */
/* ------------------------------------------------------------------------ */

enum { ST_OK = 0, ST_SKIP = 1, ST_FAIL = 2 };
enum { OT_TEX, OT_BUF, OT_FBO, OT_RB, OT_VAO, OT_PROG, OT_QUERY, OT_N };

#define MAX_ITERS 1000
#define MAX_ERRS 32
#define MAX_DBG 20
#define MAX_OBJS 512

typedef struct SceneDef {
  const char *name;
  void (*fn)(void);
  const char *desc;
} SceneDef;

static struct {
  /* configuration */
  int iters;
  int timeout_s;
  const char *dump_dir;
  const char *require_renderer;
  int debug_ctx;
  /* context info */
  int glver; /* major*10 + minor */
  int has_debug;
  char renderer[256], vendor[256], version[256], glsl[128], egl_vendor[128], egl_version[64];
  /* current scene */
  const SceneDef *sd;
  int status;
  Str reason;
  char errs[MAX_ERRS][96];
  int nerr, nerr_dropped;
  unsigned char *img;
  int img_w, img_h, last_y0, last_w, last_h;
  Str extra; /* "key":value,"key":value (no braces) */
  Str blob;  /* additional verified bytes folded into the SHA-256 */
  int content; /* 1 = non-flat content is expected */
  int checks_ok, checks_bad;
  double t0, setup_ms, ti, times[MAX_ITERS];
  int it, render_started;
  GLuint objs[OT_N][MAX_OBJS];
  int nobj[OT_N];
} C;

/* Debug-callback messages (callback may run on a driver thread). */
static atomic_flag g_dbg_lock = ATOMIC_FLAG_INIT;
static char g_dbg[MAX_DBG][480];
static int g_ndbg, g_dbg_total;

static EGLDisplay g_dpy = EGL_NO_DISPLAY;
static EGLContext g_ctx = EGL_NO_CONTEXT;

/* --corrupt (negative control): flip one byte at the centre of every captured block, so every
 * image-verified scene must fail.  Proves the checks are live. */
static int g_corrupt;

/* Pre-composed line written by the watchdog (SIGALRM) handler. */
static char g_timeout_line[512];
static volatile sig_atomic_t g_timeout_len;

static double now_ms(void) {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return (double)ts.tv_sec * 1e3 + (double)ts.tv_nsec / 1e6;
}

static void reason_add(const char *fmt, va_list ap) {
  char tmp[1200];
  vsnprintf(tmp, sizeof tmp, fmt, ap);
  if (C.reason.n >= 3000) return; /* keep the JSON line bounded */
  if (C.reason.n) s_puts(&C.reason, "; ");
  s_puts(&C.reason, tmp);
}

static void fail(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
static void fail(const char *fmt, ...) {
  va_list ap;
  va_start(ap, fmt);
  if (C.status == ST_SKIP) s_clear(&C.reason);
  C.status = ST_FAIL;
  reason_add(fmt, ap);
  va_end(ap);
}

static void skip(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
static void skip(const char *fmt, ...) {
  va_list ap;
  va_start(ap, fmt);
  if (C.status == ST_OK) {
    C.status = ST_SKIP;
    reason_add(fmt, ap);
  }
  va_end(ap);
}

static const char *glerr_name(GLenum e) {
  switch (e) {
    case GL_INVALID_ENUM: return "GL_INVALID_ENUM";
    case GL_INVALID_VALUE: return "GL_INVALID_VALUE";
    case GL_INVALID_OPERATION: return "GL_INVALID_OPERATION";
    case GL_INVALID_FRAMEBUFFER_OPERATION: return "GL_INVALID_FRAMEBUFFER_OPERATION";
    case GL_OUT_OF_MEMORY: return "GL_OUT_OF_MEMORY";
    case GL_STACK_UNDERFLOW: return "GL_STACK_UNDERFLOW";
    case GL_STACK_OVERFLOW: return "GL_STACK_OVERFLOW";
    case 0x0507: return "GL_CONTEXT_LOST";
    default: return "GL_UNKNOWN_ERROR";
  }
}

/* Drain glGetError (bounded), record "NAME@step"; returns 1 if clean. */
static int chk(const char *step) {
  int ok = 1;
  for (int i = 0; i < 16; i++) {
    GLenum e = glGetError();
    if (e == GL_NO_ERROR) break;
    if (ok) fail("GL error %s during %s", glerr_name(e), step);
    ok = 0;
    if (C.nerr < MAX_ERRS)
      snprintf(C.errs[C.nerr++], sizeof C.errs[0], "%s@%s", glerr_name(e), step);
    else
      C.nerr_dropped++;
    if (e == 0x0507) break; /* context lost: error repeats forever */
  }
  return ok;
}

static void drain_errors_silently(void) {
  for (int i = 0; i < 16; i++)
    if (glGetError() == GL_NO_ERROR) break;
}

static int has_ext(const char *name) {
  GLint n = 0;
  glGetIntegerv(GL_NUM_EXTENSIONS, &n);
  for (GLint i = 0; i < n; i++) {
    const char *e = (const char *)glGetStringi(GL_EXTENSIONS, (GLuint)i);
    if (e && !strcmp(e, name)) return 1;
  }
  return 0;
}

/* Returns 1 if the context is at least GL maj.min (or has the extension). */
static int need_gl(int ver, const char *ext) {
  if (C.glver >= ver) return 1;
  if (ext && has_ext(ext)) return 1;
  if (ext)
    skip("requires GL %d.%d or %s (context is %d.%d)", ver / 10, ver % 10, ext, C.glver / 10, C.glver % 10);
  else
    skip("requires GL %d.%d (context is %d.%d)", ver / 10, ver % 10, C.glver / 10, C.glver % 10);
  return 0;
}

static int geti(GLenum pname) {
  GLint v = 0;
  glGetIntegerv(pname, &v);
  return v;
}

/* --- scene-specific extra JSON values ------------------------------------ */

static void ex_key(const char *k) {
  if (C.extra.n) s_putc(&C.extra, ',');
  s_json(&C.extra, k);
  s_putc(&C.extra, ':');
}
static void ex_int(const char *k, long long v) { ex_key(k); s_printf(&C.extra, "%lld", v); }
static void ex_num(const char *k, double v) {
  ex_key(k);
  if (isfinite(v)) s_printf(&C.extra, "%.6g", v); else s_puts(&C.extra, "null");
}
static void ex_bool(const char *k, int v) { ex_key(k); s_puts(&C.extra, v ? "true" : "false"); }
static void ex_str(const char *k, const char *v) { ex_key(k); s_json(&C.extra, v); }
static void ex_raw(const char *k, const char *json) { ex_key(k); s_puts(&C.extra, json); }

static void blob_add(const void *p, size_t n) { s_putn(&C.blob, p, n); }

/* --- object tracking: everything a scene creates is deleted afterwards ---- */

static void track(int t, GLuint id) {
  if (C.nobj[t] < MAX_OBJS) C.objs[t][C.nobj[t]++] = id;
}
static GLuint tex_new(GLenum target) {
  GLuint t = 0;
  glGenTextures(1, &t);
  glBindTexture(target, t);
  track(OT_TEX, t);
  return t;
}
static GLuint buf_new(GLenum target, size_t size, const void *data, GLenum usage) {
  GLuint b = 0;
  glGenBuffers(1, &b);
  glBindBuffer(target, b);
  glBufferData(target, (GLsizeiptr)size, data, usage);
  track(OT_BUF, b);
  return b;
}
static GLuint fbo_new(void) {
  GLuint f = 0;
  glGenFramebuffers(1, &f);
  glBindFramebuffer(GL_FRAMEBUFFER, f);
  track(OT_FBO, f);
  return f;
}
static GLuint rb_new(GLenum ifmt, int samples, int w, int h) {
  GLuint r = 0;
  glGenRenderbuffers(1, &r);
  glBindRenderbuffer(GL_RENDERBUFFER, r);
  if (samples > 0)
    glRenderbufferStorageMultisample(GL_RENDERBUFFER, samples, ifmt, w, h);
  else
    glRenderbufferStorage(GL_RENDERBUFFER, ifmt, w, h);
  track(OT_RB, r);
  return r;
}
static GLuint vao_new(void) {
  GLuint v = 0;
  glGenVertexArrays(1, &v);
  glBindVertexArray(v);
  track(OT_VAO, v);
  return v;
}
static GLuint query_new(void) {
  GLuint q = 0;
  glGenQueries(1, &q);
  track(OT_QUERY, q);
  return q;
}

static void cleanup_objs(void) {
  for (int t = 0; t < OT_N; t++) {
    for (int i = 0; i < C.nobj[t]; i++) {
      GLuint id = C.objs[t][i];
      switch (t) {
        case OT_TEX: glDeleteTextures(1, &id); break;
        case OT_BUF: glDeleteBuffers(1, &id); break;
        case OT_FBO: glDeleteFramebuffers(1, &id); break;
        case OT_RB: glDeleteRenderbuffers(1, &id); break;
        case OT_VAO: glDeleteVertexArrays(1, &id); break;
        case OT_PROG: glDeleteProgram(id); break;
        case OT_QUERY: glDeleteQueries(1, &id); break;
        default: break;
      }
    }
    C.nobj[t] = 0;
  }
}

/* --- textures / framebuffers --------------------------------------------- */

static void fmt_for(GLenum ifmt, GLenum *fmt, GLenum *type) {
  switch (ifmt) {
    case GL_RGBA32UI: case GL_RGBA16UI: case GL_RGBA8UI: *fmt = GL_RGBA_INTEGER; *type = GL_UNSIGNED_INT; break;
    case GL_R32UI: *fmt = GL_RED_INTEGER; *type = GL_UNSIGNED_INT; break;
    case GL_R32I: *fmt = GL_RED_INTEGER; *type = GL_INT; break;
    case GL_RGBA16F: case GL_RGBA32F: *fmt = GL_RGBA; *type = GL_FLOAT; break;
    case GL_DEPTH_COMPONENT16: case GL_DEPTH_COMPONENT24: case GL_DEPTH_COMPONENT32F:
      *fmt = GL_DEPTH_COMPONENT; *type = GL_FLOAT; break;
    default: *fmt = GL_RGBA; *type = GL_UNSIGNED_BYTE; break;
  }
}

static GLuint tex2d(GLenum ifmt, int w, int h, GLenum fmt, GLenum type, const void *data, GLenum minf, GLenum magf) {
  GLuint t = tex_new(GL_TEXTURE_2D);
  glTexImage2D(GL_TEXTURE_2D, 0, (GLint)ifmt, w, h, 0, fmt, type, data);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, (GLint)minf);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, (GLint)magf);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
  return t;
}

static int fbo_ok(const char *what) {
  GLenum st = glCheckFramebufferStatus(GL_FRAMEBUFFER);
  if (st != GL_FRAMEBUFFER_COMPLETE) {
    fail("framebuffer '%s' incomplete (status 0x%04x)", what, (unsigned)st);
    return 0;
  }
  return 1;
}

/* FBO with one w x h colour texture (format ifmt) at COLOR0; left bound and
 * the viewport set.  Returns 0 (and fails the scene) if incomplete. */
static GLuint fbo_tex(GLenum ifmt, int w, int h, GLuint *tex_out) {
  GLenum fmt, type;
  fmt_for(ifmt, &fmt, &type);
  GLuint t = tex2d(ifmt, w, h, fmt, type, NULL, GL_NEAREST, GL_NEAREST);
  GLuint f = fbo_new();
  glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, t, 0);
  glViewport(0, 0, w, h);
  if (tex_out) *tex_out = t;
  if (!chk("fbo setup") || !fbo_ok("colour")) return 0;
  return f;
}

/* Attach a depth / depth-stencil renderbuffer to the bound FBO. */
static GLuint fbo_depth(GLenum ifmt, int w, int h, int samples) {
  GLuint r = rb_new(ifmt, samples, w, h);
  GLenum att = GL_DEPTH_ATTACHMENT;
  if (ifmt == GL_DEPTH24_STENCIL8 || ifmt == GL_DEPTH32F_STENCIL8) att = GL_DEPTH_STENCIL_ATTACHMENT;
  else if (ifmt == GL_STENCIL_INDEX8) att = GL_STENCIL_ATTACHMENT;
  glFramebufferRenderbuffer(GL_FRAMEBUFFER, att, GL_RENDERBUFFER, r);
  return r;
}

/* --- readback into the scene image ---------------------------------------- */

/* Stack a w x h RGBA8 block on top of the scene image (rows bottom-up, as
 * returned by glReadPixels).  Narrower blocks are zero padded. */
static void img_append(const unsigned char *rgba, int w, int h) {
  int nw = C.img_w > w ? C.img_w : w;
  int nh = C.img_h + h;
  unsigned char *n = calloc((size_t)nw * (size_t)nh * 4, 1);
  if (!n) { fail("out of memory for image"); return; }
  for (int y = 0; y < C.img_h; y++)
    memcpy(n + (size_t)y * nw * 4, C.img + (size_t)y * C.img_w * 4, (size_t)C.img_w * 4);
  for (int y = 0; y < h; y++)
    memcpy(n + (size_t)(C.img_h + y) * nw * 4, rgba + (size_t)y * w * 4, (size_t)w * 4);
  if (g_corrupt && w > 0 && h > 0) n[((size_t)(C.img_h + h / 2) * nw + (size_t)(w / 2)) * 4] ^= 0x40;
  free(C.img);
  C.img = n;
  C.last_y0 = C.img_h;
  C.last_w = w;
  C.last_h = h;
  C.img_w = nw;
  C.img_h = nh;
}

static unsigned char *read_rgba8(int x, int y, int w, int h) {
  unsigned char *p = calloc((size_t)w * (size_t)h * 4, 1);
  if (!p) { fail("out of memory"); return NULL; }
  glReadPixels(x, y, w, h, GL_RGBA, GL_UNSIGNED_BYTE, p);
  return p;
}

/* Read the current read framebuffer/read buffer as RGBA8 and append. */
static void grab(int w, int h) {
  unsigned char *p = read_rgba8(0, 0, w, h);
  if (!p) return;
  chk("readback");
  img_append(p, w, h);
  free(p);
}

static void grab_from(GLuint fbo, GLenum attachment, int w, int h) {
  glBindFramebuffer(GL_READ_FRAMEBUFFER, fbo);
  glReadBuffer(attachment);
  grab(w, h);
}

static unsigned char u8clamp(float v) {
  float r = floorf(v + 0.5f);
  if (!(r >= 0.0f)) return 0;
  if (r > 255.0f) return 255;
  return (unsigned char)r;
}

/* Depth buffer -> grey visualisation (d * 255). */
static void grab_depth(int w, int h) {
  size_t n = (size_t)w * (size_t)h;
  float *d = calloc(n, sizeof(float));
  unsigned char *p = calloc(n * 4, 1);
  if (!d || !p) { free(d); free(p); fail("out of memory"); return; }
  glReadPixels(0, 0, w, h, GL_DEPTH_COMPONENT, GL_FLOAT, d);
  chk("depth readback");
  for (size_t i = 0; i < n; i++) {
    unsigned char g = u8clamp(d[i] * 255.0f);
    p[4 * i] = p[4 * i + 1] = p[4 * i + 2] = g;
    p[4 * i + 3] = 255;
  }
  img_append(p, w, h);
  free(d);
  free(p);
}

/* Stencil buffer -> grey visualisation (s * mul); raw copy optional. */
static void grab_stencil(int w, int h, int mul, unsigned char *raw_out) {
  size_t n = (size_t)w * (size_t)h;
  unsigned char *s = calloc(n, 1), *p = calloc(n * 4, 1);
  if (!s || !p) { free(s); free(p); fail("out of memory"); return; }
  glReadPixels(0, 0, w, h, GL_STENCIL_INDEX, GL_UNSIGNED_BYTE, s);
  chk("stencil readback");
  for (size_t i = 0; i < n; i++) {
    int g = s[i] * mul;
    p[4 * i] = p[4 * i + 1] = p[4 * i + 2] = (unsigned char)(g > 255 ? 255 : g);
    p[4 * i + 3] = 255;
  }
  if (raw_out) memcpy(raw_out, s, n);
  img_append(p, w, h);
  free(s);
  free(p);
}

/* Float colour buffer -> RGBA8 visualisation (v * scale, rounded, clamped).
 * The raw floats are folded into the hash; optional copy to raw_out. */
static void grab_float(int w, int h, float scale, float *raw_out) {
  size_t n = (size_t)w * (size_t)h;
  float *f = calloc(n * 4, sizeof(float));
  unsigned char *p = calloc(n * 4, 1);
  if (!f || !p) { free(f); free(p); fail("out of memory"); return; }
  glReadPixels(0, 0, w, h, GL_RGBA, GL_FLOAT, f);
  chk("float readback");
  for (size_t i = 0; i < n * 4; i++) p[i] = u8clamp(f[i] * scale);
  blob_add(f, n * 4 * sizeof(float));
  if (raw_out) memcpy(raw_out, f, n * 4 * sizeof(float));
  img_append(p, w, h);
  free(f);
  free(p);
}

/* XOR-fold of the four bytes of a 32-bit value: any bit error is visible. */
static unsigned char fold32(uint32_t v) { return (unsigned char)(v ^ (v >> 8) ^ (v >> 16) ^ (v >> 24)); }

/* Unsigned integer colour buffer (ncomp = 1 or 4) -> folded RGBA8. */
static void grab_uint(int w, int h, int ncomp, uint32_t *raw_out) {
  size_t n = (size_t)w * (size_t)h;
  uint32_t *u = calloc(n * (size_t)ncomp, sizeof(uint32_t));
  unsigned char *p = calloc(n * 4, 1);
  if (!u || !p) { free(u); free(p); fail("out of memory"); return; }
  glReadPixels(0, 0, w, h, ncomp == 4 ? GL_RGBA_INTEGER : GL_RED_INTEGER, GL_UNSIGNED_INT, u);
  chk("integer readback");
  for (size_t i = 0; i < n; i++) {
    if (ncomp == 4) {
      for (int c = 0; c < 4; c++) p[4 * i + (size_t)c] = fold32(u[4 * i + (size_t)c]);
    } else {
      p[4 * i] = fold32(u[i]);
      p[4 * i + 1] = (unsigned char)(u[i] >> 8);
      p[4 * i + 2] = (unsigned char)u[i];
      p[4 * i + 3] = 255;
    }
  }
  blob_add(u, n * (size_t)ncomp * sizeof(uint32_t));
  if (raw_out) memcpy(raw_out, u, n * (size_t)ncomp * sizeof(uint32_t));
  img_append(p, w, h);
  free(u);
  free(p);
}

/* --- verification helpers -------------------------------------------------- */

/* Pixel (x, y) of the most recently appended block (y counted from bottom). */
static const unsigned char *px_at(int x, int y) {
  return C.img + ((size_t)(C.last_y0 + y) * (size_t)C.img_w + (size_t)x) * 4;
}

/* Expect an RGBA8 value (a < 0: ignore alpha) within +-tol. */
static int px_check(int x, int y, int r, int g, int b, int a, int tol, const char *what) {
  if (!C.img || x < 0 || y < 0 || x >= C.last_w || y >= C.last_h) {
    fail("%s: probe (%d,%d) outside image", what, x, y);
    C.checks_bad++;
    return 0;
  }
  const unsigned char *p = px_at(x, y);
  int d = abs(p[0] - r);
  if (abs(p[1] - g) > d) d = abs(p[1] - g);
  if (abs(p[2] - b) > d) d = abs(p[2] - b);
  if (a >= 0 && abs(p[3] - a) > d) d = abs(p[3] - a);
  if (d > tol) {
    fail("%s: pixel (%d,%d) = (%d,%d,%d,%d), expected (%d,%d,%d,%d) +-%d", what, x, y, p[0], p[1], p[2], p[3], r, g,
         b, a, tol);
    C.checks_bad++;
    return 0;
  }
  C.checks_ok++;
  return 1;
}

static int B8(float f) { return (int)u8clamp(f * 255.0f); }

static int px_checkf(int x, int y, float r, float g, float b, float a, int tol, const char *what) {
  return px_check(x, y, B8(r), B8(g), B8(b), a < 0.0f ? -1 : B8(a), tol, what);
}

/* --- timed render loop ------------------------------------------------------ */
/* RENDER { ...draw... } runs the body C.iters times; each iteration is timed
 * (CPU wall time around the draws + glFinish).  Everything before the first
 * iteration counts as setup.  Each iteration must fully redraw its target. */

static void render_begin(void) {
  if (!C.render_started) {
    C.setup_ms = now_ms() - C.t0;
    C.render_started = 1;
  }
  C.it = 0;
  chk("setup");
}
static int iter_begin(void) {
  /* After a failed check, still draw once (no further timing iterations), so each later check in the
   * scene compares its own rendering instead of whatever an earlier skipped draw left behind. */
  if (C.it >= C.iters || (C.status == ST_FAIL && C.it >= 1)) return 0;
  C.ti = now_ms();
  return 1;
}
static void iter_end(void) {
  glFinish();
  C.times[C.it++] = now_ms() - C.ti;
}
#define RENDER for (render_begin(); iter_begin(); iter_end())

/* ------------------------------------------------------------------------ */
/* Shaders, programs, geometry                                               */
/* ------------------------------------------------------------------------ */

#define V330 "#version 330 core\n"
#define V400 "#version 400 core\n"
#define V410 "#version 410 core\n"
#define V420 "#version 420 core\n"
#define V430 "#version 430 core\n"

static const char *stage_name(GLenum t) {
  switch (t) {
    case GL_VERTEX_SHADER: return "vertex";
    case GL_TESS_CONTROL_SHADER: return "tess-control";
    case GL_TESS_EVALUATION_SHADER: return "tess-eval";
    case GL_GEOMETRY_SHADER: return "geometry";
    case GL_FRAGMENT_SHADER: return "fragment";
    case GL_COMPUTE_SHADER: return "compute";
    default: return "?";
  }
}

static GLuint sh_compile(GLenum type, const char *src) {
  GLuint s = glCreateShader(type);
  if (!s) { fail("glCreateShader(%s) returned 0", stage_name(type)); return 0; }
  glShaderSource(s, 1, &src, NULL);
  glCompileShader(s);
  GLint ok = 0;
  glGetShaderiv(s, GL_COMPILE_STATUS, &ok);
  if (!ok) {
    char log[1600] = {0};
    glGetShaderInfoLog(s, (GLsizei)sizeof log - 1, NULL, log);
    fail("%s shader compile failed: %s", stage_name(type), log);
    glDeleteShader(s);
    return 0;
  }
  return s;
}

/* Build a program from the given (optional) stages.  xfb: interleaved
 * transform-feedback varyings.  Returns 0 and fails the scene on error. */
static GLuint prog_make(const char *vs, const char *tcs, const char *tes, const char *gs, const char *fs,
                        const char *cs, const char *const *xfb, int nxfb) {
  const char *src[6] = {vs, tcs, tes, gs, fs, cs};
  static const GLenum ty[6] = {GL_VERTEX_SHADER,   GL_TESS_CONTROL_SHADER, GL_TESS_EVALUATION_SHADER,
                               GL_GEOMETRY_SHADER, GL_FRAGMENT_SHADER,     GL_COMPUTE_SHADER};
  GLuint sh[6] = {0};
  GLuint p = glCreateProgram();
  if (!p) { fail("glCreateProgram returned 0"); return 0; }
  track(OT_PROG, p);
  int ok = 1;
  for (int i = 0; i < 6 && ok; i++) {
    if (!src[i]) continue;
    sh[i] = sh_compile(ty[i], src[i]);
    if (!sh[i]) ok = 0;
    else glAttachShader(p, sh[i]);
  }
  if (ok) {
    if (xfb) glTransformFeedbackVaryings(p, nxfb, xfb, GL_INTERLEAVED_ATTRIBS);
    glLinkProgram(p);
    GLint linked = 0;
    glGetProgramiv(p, GL_LINK_STATUS, &linked);
    if (!linked) {
      char log[1600] = {0};
      glGetProgramInfoLog(p, (GLsizei)sizeof log - 1, NULL, log);
      fail("program link failed: %s", log);
      ok = 0;
    }
  }
  for (int i = 0; i < 6; i++)
    if (sh[i]) glDeleteShader(sh[i]);
  if (!ok) return 0;
  if (!chk("program build")) return 0;
  return p;
}
#define PROG(vs, fs) prog_make((vs), NULL, NULL, NULL, (fs), NULL, NULL, 0)
#define PROG_GS(vs, gs, fs) prog_make((vs), NULL, NULL, (gs), (fs), NULL, NULL, 0)

static GLint uloc(GLuint p, const char *name) { return glGetUniformLocation(p, name); }

/* VAO + interleaved float VBO.  layout: one digit per attribute location
 * (component count), e.g. "24" = location 0 vec2, location 1 vec4. */
static GLuint mesh(const float *v, int nverts, const char *layout) {
  GLuint vao = vao_new();
  int stride = 0;
  for (const char *c = layout; *c; c++) stride += *c - '0';
  buf_new(GL_ARRAY_BUFFER, (size_t)nverts * (size_t)stride * sizeof(float), v, GL_STATIC_DRAW);
  int off = 0, loc = 0;
  for (const char *c = layout; *c; c++, loc++) {
    int n = *c - '0';
    glVertexAttribPointer((GLuint)loc, n, GL_FLOAT, GL_FALSE, stride * (GLsizei)sizeof(float),
                          (const void *)(uintptr_t)((size_t)off * sizeof(float)));
    glEnableVertexAttribArray((GLuint)loc);
    off += n;
  }
  return vao;
}

/* Common shaders. */
static const char *VS_P2 = V330
  "layout(location=0) in vec2 a_pos;\n"
  "void main(){ gl_Position = vec4(a_pos, 0.0, 1.0); }\n";

static const char *VS_P3 = V330
  "layout(location=0) in vec3 a_pos;\n"
  "void main(){ gl_Position = vec4(a_pos, 1.0); }\n";

static const char *VS_P2C4 = V330
  "layout(location=0) in vec2 a_pos;\n"
  "layout(location=1) in vec4 a_col;\n"
  "out vec4 v_col;\n"
  "void main(){ v_col = a_col; gl_Position = vec4(a_pos, 0.0, 1.0); }\n";

static const char *VS_P3C4 = V330
  "layout(location=0) in vec3 a_pos;\n"
  "layout(location=1) in vec4 a_col;\n"
  "out vec4 v_col;\n"
  "void main(){ v_col = a_col; gl_Position = vec4(a_pos, 1.0); }\n";

static const char *VS_P4C4 = V330
  "layout(location=0) in vec4 a_pos;\n"
  "layout(location=1) in vec4 a_col;\n"
  "out vec4 v_col;\n"
  "void main(){ v_col = a_col; gl_Position = a_pos; }\n";

static const char *FS_VCOL = V330
  "in vec4 v_col;\n"
  "out vec4 o;\n"
  "void main(){ o = v_col; }\n";

static const char *FS_UCOL = V330
  "uniform vec4 u_col;\n"
  "out vec4 o;\n"
  "void main(){ o = u_col; }\n";

/* Attribute-less full-screen triangle with uv (draw 3 vertices). */
static const char *VS_FST = V330
  "out vec2 v_uv;\n"
  "void main(){\n"
  "  vec2 p = vec2(gl_VertexID == 1 ? 3.0 : -1.0, gl_VertexID == 2 ? 3.0 : -1.0);\n"
  "  v_uv = p * 0.5 + 0.5;\n"
  "  gl_Position = vec4(p, 0.0, 1.0);\n"
  "}\n";

/* Attribute-less full-screen triangle at depth u_z with NDC position. */
static const char *VS_FSP = V330
  "uniform float u_z;\n"
  "out vec2 v_p;\n"
  "void main(){\n"
  "  vec2 p = vec2(gl_VertexID == 1 ? 3.0 : -1.0, gl_VertexID == 2 ? 3.0 : -1.0);\n"
  "  v_p = p;\n"
  "  gl_Position = vec4(p, u_z, 1.0);\n"
  "}\n";

/* Pixel-aligned rectangle (6 vertices, attribute-less): u_rect = x0,y0,x1,y1
 * in pixels of a u_vp sized viewport.  Integer corners give exact coverage. */
static const char *VS_RECT = V330
  "uniform vec4 u_rect;\n"
  "uniform vec2 u_vp;\n"
  "uniform float u_z;\n"
  "out vec2 v_t;\n"
  "void main(){\n"
  "  int i = gl_VertexID;\n"
  "  int c = (i < 3) ? i : ((i == 3) ? 2 : ((i == 4) ? 1 : 3));\n"
  "  vec2 t = vec2(float(c & 1), float(c >> 1));\n"
  "  v_t = t;\n"
  "  vec2 px = vec2(t.x > 0.5 ? u_rect.z : u_rect.x, t.y > 0.5 ? u_rect.w : u_rect.y);\n"
  "  gl_Position = vec4(px / u_vp * 2.0 - 1.0, u_z, 1.0);\n"
  "}\n";

static const char *FS_RECT = V330
  "uniform vec4 u_col, u_gx, u_gy;\n"
  "in vec2 v_t;\n"
  "out vec4 o;\n"
  "void main(){ o = u_col + u_gx * v_t.x + u_gy * v_t.y; }\n";

typedef struct {
  GLuint prog, vao;
  GLint rect, vp, z, col, gx, gy;
} Rect;

static int rect_init_fs(Rect *r, const char *fs, int vw, int vh) {
  memset(r, 0, sizeof *r);
  r->prog = PROG(VS_RECT, fs);
  if (!r->prog) return 0;
  r->vao = vao_new();
  r->rect = uloc(r->prog, "u_rect");
  r->vp = uloc(r->prog, "u_vp");
  r->z = uloc(r->prog, "u_z");
  r->col = uloc(r->prog, "u_col");
  r->gx = uloc(r->prog, "u_gx");
  r->gy = uloc(r->prog, "u_gy");
  glUseProgram(r->prog);
  glUniform2f(r->vp, (float)vw, (float)vh);
  glUniform1f(r->z, 0.0f);
  glUniform4f(r->gx, 0, 0, 0, 0);
  glUniform4f(r->gy, 0, 0, 0, 0);
  return chk("rect program");
}
static int rect_init(Rect *r, int vw, int vh) { return rect_init_fs(r, FS_RECT, vw, vh); }
static void rect_use(const Rect *r) {
  glUseProgram(r->prog);
  glBindVertexArray(r->vao);
}
static void rect_grad(const Rect *r, const float gx[4], const float gy[4]) {
  glUniform4fv(r->gx, 1, gx);
  glUniform4fv(r->gy, 1, gy);
}
static void rect_draw(const Rect *r, float x0, float y0, float x1, float y1, float cr, float cg, float cb, float ca) {
  glUniform4f(r->rect, x0, y0, x1, y1);
  glUniform4f(r->col, cr, cg, cb, ca);
  glDrawArrays(GL_TRIANGLES, 0, 6);
}

/* Deterministic palette with byte-exact components. */
static void pal(int i, float c[4]) {
  c[0] = (float)((i * 97 + 40) % 256) / 255.0f;
  c[1] = (float)((i * 57 + 90) % 256) / 255.0f;
  c[2] = (float)((i * 151 + 20) % 256) / 255.0f;
  c[3] = 1.0f;
}

static uint32_t lcg(uint32_t *s) {
  *s = *s * 1664525u + 1013904223u;
  return *s >> 8;
}

/* Column-major 4x4 matrices. */
static void m4_identity(float *m) {
  memset(m, 0, 16 * sizeof(float));
  m[0] = m[5] = m[10] = m[15] = 1.0f;
}
static void m4_mul(float *r, const float *a, const float *b) {
  float t[16];
  for (int c = 0; c < 4; c++)
    for (int rr = 0; rr < 4; rr++) {
      float s = 0;
      for (int k = 0; k < 4; k++) s += a[k * 4 + rr] * b[c * 4 + k];
      t[c * 4 + rr] = s;
    }
  memcpy(r, t, sizeof t);
}
static void m4_perspective(float *m, float fovy, float aspect, float n, float f) {
  float t = 1.0f / tanf(fovy * 0.5f);
  memset(m, 0, 16 * sizeof(float));
  m[0] = t / aspect;
  m[5] = t;
  m[10] = (f + n) / (n - f);
  m[11] = -1.0f;
  m[14] = 2.0f * f * n / (n - f);
}
static void m4_translate(float *m, float x, float y, float z) {
  m4_identity(m);
  m[12] = x;
  m[13] = y;
  m[14] = z;
}
static void m4_rot_x(float *m, float a) {
  m4_identity(m);
  m[5] = cosf(a); m[6] = sinf(a);
  m[9] = -sinf(a); m[10] = cosf(a);
}
static void m4_rot_y(float *m, float a) {
  m4_identity(m);
  m[0] = cosf(a); m[2] = -sinf(a);
  m[8] = sinf(a); m[10] = cosf(a);
}

/* --- CPU references -------------------------------------------------------- */

typedef struct {
  float p[3][2]; /* NDC positions (w = 1) */
  float c[3][4]; /* per-vertex colours */
} RefTri;

/* Check smooth-shaded triangles (drawn in order, later wins) rendered into
 * viewport (vx,vy,vw,vh) of the last appended block against CPU barycentric
 * interpolation.  Pixels within 0.3 px of any edge are skipped; pixels
 * outside every triangle must equal bg. */
static int tri_ref_check(const RefTri *t, int n, int vx, int vy, int vw, int vh, const float bg[4], int tol,
                         const char *key) {
  int bad = 0, fx = -1, fy = -1;
  float fe[4] = {0};
  for (int py = vy; py < vy + vh; py++)
    for (int px = vx; px < vx + vw; px++) {
      float sx = (float)(px - vx) + 0.5f, sy = (float)(py - vy) + 0.5f;
      int state = 0;
      float e[4] = {bg[0], bg[1], bg[2], bg[3]};
      for (int i = 0; i < n; i++) {
        float ax = (t[i].p[0][0] + 1.0f) * 0.5f * (float)vw, ay = (t[i].p[0][1] + 1.0f) * 0.5f * (float)vh;
        float bx = (t[i].p[1][0] + 1.0f) * 0.5f * (float)vw, by = (t[i].p[1][1] + 1.0f) * 0.5f * (float)vh;
        float cx = (t[i].p[2][0] + 1.0f) * 0.5f * (float)vw, cy = (t[i].p[2][1] + 1.0f) * 0.5f * (float)vh;
        float D = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy);
        if (fabsf(D) < 1e-6f) continue;
        float wa = ((by - cy) * (sx - cx) + (cx - bx) * (sy - cy)) / D;
        float wb = ((cy - ay) * (sx - cx) + (ax - cx) * (sy - cy)) / D;
        float wc = 1.0f - wa - wb;
        float la = hypotf(cx - bx, cy - by), lb = hypotf(ax - cx, ay - cy), lc = hypotf(bx - ax, by - ay);
        float m = fminf(wa * fabsf(D) / la, fminf(wb * fabsf(D) / lb, wc * fabsf(D) / lc));
        if (m > 0.3f) {
          state = 1;
          for (int k = 0; k < 4; k++) e[k] = wa * t[i].c[0][k] + wb * t[i].c[1][k] + wc * t[i].c[2][k];
        } else if (m > -0.3f) {
          state = 2;
        }
      }
      if (state == 2) continue;
      const unsigned char *p = px_at(px, py);
      int d = 0;
      for (int k = 0; k < 4; k++) {
        int dd = abs(p[k] - B8(e[k]));
        if (dd > d) d = dd;
      }
      if (d > tol) {
        if (!bad) { fx = px; fy = py; memcpy(fe, e, sizeof fe); }
        bad++;
      }
    }
  ex_int(key, bad);
  if (bad) C.checks_bad++; else C.checks_ok++;
  if (bad) {
    const unsigned char *p = px_at(fx, fy);
    fail("%s: %d pixels differ from CPU interpolation by more than %d (first at %d,%d: got %d,%d,%d,%d want %d,%d,%d,%d)",
         key, bad, tol, fx, fy, p[0], p[1], p[2], p[3], B8(fe[0]), B8(fe[1]), B8(fe[2]), B8(fe[3]));
  }
  return bad;
}

/* Compare a sub-rectangle of the last block against a full-size reference. */
static int ref_compare_rect(const unsigned char *ref, int x0, int y0, int x1, int y1, int tol, const char *key) {
  int bad = 0, fx = -1, fy = -1;
  for (int y = y0; y < y1; y++)
    for (int x = x0; x < x1; x++) {
      const unsigned char *p = px_at(x, y), *q = ref + ((size_t)y * (size_t)C.last_w + (size_t)x) * 4;
      for (int c = 0; c < 4; c++)
        if (abs(p[c] - q[c]) > tol) {
          if (!bad) { fx = x; fy = y; }
          bad++;
          break;
        }
    }
  ex_int(key, bad);
  if (bad) C.checks_bad++; else C.checks_ok++;
  if (bad) {
    const unsigned char *p = px_at(fx, fy), *q = ref + ((size_t)fy * (size_t)C.last_w + (size_t)fx) * 4;
    fail("%s: %d pixels differ from CPU reference by more than %d (first at %d,%d: got %d,%d,%d,%d want %d,%d,%d,%d)",
         key, bad, tol, fx, fy, p[0], p[1], p[2], p[3], q[0], q[1], q[2], q[3]);
  }
  return bad;
}
static int ref_compare(const unsigned char *ref, int tol, const char *key) {
  return ref_compare_rect(ref, 0, 0, C.last_w, C.last_h, tol, key);
}

static void put_px(unsigned char *img, int w, int x, int y, const float c[4]) {
  unsigned char *p = img + ((size_t)y * (size_t)w + (size_t)x) * 4;
  for (int k = 0; k < 4; k++) p[k] = (unsigned char)B8(c[k]);
}

static int px_is(int x, int y, int r, int g, int b) {
  const unsigned char *p = px_at(x, y);
  return p[0] == r && p[1] == g && p[2] == b;
}
/* Expect a pixel to differ from the given background (i.e. something drew). */
static int px_drawn(int x, int y, int r, int g, int b, const char *what) {
  if (px_is(x, y, r, g, b)) {
    fail("%s: pixel (%d,%d) still has the background colour", what, x, y);
    C.checks_bad++;
    return 0;
  }
  C.checks_ok++;
  return 1;
}

/* ------------------------------------------------------------------------ */
/* Scenes, part 1: basic rasterisation, varyings, textures                   */
/* ------------------------------------------------------------------------ */

#define W 64
#define H 64
static const float BGC[4] = {0.0f, 0.0f, 0.0f, 1.0f};

static void clear_to(const float c[4]) {
  glClearColor(c[0], c[1], c[2], c[3]);
  glClear(GL_COLOR_BUFFER_BIT);
}
static float ndc(float px, float size) { return px / size * 2.0f - 1.0f; }

static unsigned char *ref_new(int w, int h, const float c[4]) {
  unsigned char *r = malloc((size_t)w * (size_t)h * 4);
  if (!r) { fail("out of memory"); return NULL; }
  for (int i = 0; i < w * h; i++) put_px(r, w, i % w, i / w, c);
  return r;
}
static void ref_rect(unsigned char *r, int w, int x0, int y0, int x1, int y1, const float c[4]) {
  for (int y = y0; y < y1; y++)
    for (int x = x0; x < x1; x++) put_px(r, w, x, y, c);
}
static void colb(float c[4], int r, int g, int b, int a) {
  c[0] = (float)r / 255.0f; c[1] = (float)g / 255.0f; c[2] = (float)b / 255.0f; c[3] = (float)a / 255.0f;
}

/* glClear with scissor rectangles, glClearBuffer and a colour write mask. */
static void sc_clear_scissor(void) {
  if (!fbo_tex(GL_RGBA8, W, H, NULL)) return;
  float c1[4], c2[4], white[4] = {1, 1, 1, 1}, band[4] = {1, 0, 0, 1};
  pal(1, c1);
  pal(2, c2);
  RENDER {
    glDisable(GL_SCISSOR_TEST);
    clear_to(BGC);
    glEnable(GL_SCISSOR_TEST);
    glScissor(8, 8, 24, 16);
    clear_to(c1);
    glScissor(40, 30, 16, 24);
    glClearBufferfv(GL_COLOR, 0, c2);
    glScissor(0, 56, 64, 8);
    glColorMask(GL_TRUE, GL_FALSE, GL_FALSE, GL_FALSE);
    clear_to(white);
    glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
    glDisable(GL_SCISSOR_TEST);
  }
  grab(W, H);
  unsigned char *ref = ref_new(W, H, BGC);
  if (!ref) return;
  ref_rect(ref, W, 8, 8, 32, 24, c1);
  ref_rect(ref, W, 40, 30, 56, 54, c2);
  ref_rect(ref, W, 0, 56, 64, 64, band);
  ref_compare(ref, 0, "diff");
  free(ref);
}

/* Smooth-shaded, overlapping triangles against CPU barycentric interpolation. */
static void sc_tri_smooth(void) {
  if (!fbo_tex(GL_RGBA8, W, H, NULL)) return;
  RefTri t[2] = {
    {{{-0.9f, -0.8f}, {0.8f, -0.6f}, {-0.2f, 0.9f}}, {{1, 0, 0, 1}, {0, 1, 0, 1}, {0, 0, 1, 1}}},
    {{{0.1f, -0.2f}, {0.95f, 0.7f}, {-0.5f, 0.6f}}, {{1, 1, 0, 1}, {0, 1, 1, 1}, {1, 0, 1, 0.5f}}},
  };
  float v[36];
  for (int i = 0; i < 2; i++)
    for (int k = 0; k < 3; k++) {
      float *p = v + (i * 3 + k) * 6;
      p[0] = t[i].p[k][0];
      p[1] = t[i].p[k][1];
      memcpy(p + 2, t[i].c[k], 4 * sizeof(float));
    }
  GLuint pr = PROG(VS_P2C4, FS_VCOL);
  if (!pr) return;
  mesh(v, 6, "24");
  glUseProgram(pr);
  RENDER {
    clear_to(BGC);
    glDrawArrays(GL_TRIANGLES, 0, 6);
  }
  grab(W, H);
  tri_ref_check(t, 2, 0, 0, W, H, BGC, 3, "diff");
}

/* N vec4 varyings per vertex, each checked in the fragment shader. */
static void varyings_run(int n) {
  int vout = geti(GL_MAX_VERTEX_OUTPUT_COMPONENTS), fin = geti(GL_MAX_FRAGMENT_INPUT_COMPONENTS);
  int lim = (vout < fin ? vout : fin) / 4;
  ex_int("vec4s", n);
  ex_int("components", n * 4);
  ex_int("max_vertex_output_components", vout);
  if (n > lim) {
    skip("%d vec4 varyings exceed the advertised limit (%d components)", n, lim * 4);
    return;
  }
  if (!fbo_tex(GL_RGBA8, W, H, NULL)) return;
  char vs[1400], fs[1400];
  snprintf(vs, sizeof vs,
           V330 "layout(location=0) in vec2 a_pos;\nlayout(location=1) in float a_one;\nout vec4 v[%d];\n"
                "void main(){ for(int i=0;i<%d;i++){ float k=float(i+1); v[i]=a_one*vec4(k,2.0*k,3.0*k,4.0*k)/256.0; }\n"
                " gl_Position=vec4(a_pos,0.0,1.0); }\n",
           n, n);
  snprintf(fs, sizeof fs,
           V330 "in vec4 v[%d];\nout vec4 o;\n"
                "void main(){ int bad=-1; for(int i=0;i<%d;i++){ float k=float(i+1); vec4 e=vec4(k,2.0*k,3.0*k,4.0*k)/256.0;\n"
                " if(any(greaterThan(abs(v[i]-e),vec4(1e-3))) && bad<0) bad=i; }\n"
                " o = bad<0 ? vec4(0.0,1.0,0.0,1.0) : vec4(1.0,float(bad)/255.0,0.0,1.0); }\n",
           n, n);
  GLuint pr = PROG(vs, fs);
  if (!pr) return;
  static const float q[18] = {-1, -1, 1, 1, -1, 1, -1, 1, 1, -1, 1, 1, 1, -1, 1, 1, 1, 1};
  mesh(q, 6, "21");
  glUseProgram(pr);
  RENDER {
    clear_to(BGC);
    glDrawArrays(GL_TRIANGLES, 0, 6);
  }
  grab(W, H);
  float green[4] = {0, 1, 0, 1};
  unsigned char *ref = ref_new(W, H, green);
  if (!ref) return;
  if (ref_compare(ref, 0, "diff") && px_at(W / 2, H / 2)[0] == 255)
    ex_int("first_bad_varying", px_at(W / 2, H / 2)[1]);
  free(ref);
}
static void sc_varyings_8(void) { varyings_run(8); }
static void sc_varyings_16(void) { varyings_run(16); }
static void sc_varyings_24(void) { varyings_run(24); }

/* smooth + flat + noperspective + centroid in one draw; both provoking-vertex conventions. */
static void sc_interp_mix(void) {
  if (!fbo_tex(GL_RGBA8, W, H, NULL)) return;
  static const char *vs = V330
    "layout(location=0) in vec2 a_pos;\nlayout(location=1) in vec4 a_flat;\nlayout(location=2) in float a_k;\n"
    "smooth out float s;\nflat out vec4 f;\nnoperspective out float n;\ncentroid out float c;\n"
    "void main(){ s=a_k; f=a_flat; n=a_k*2.0; c=a_k*3.0; gl_Position=vec4(a_pos,0.0,1.0); }\n";
  static const char *fs = V330
    "smooth in float s;\nflat in vec4 f;\nnoperspective in float n;\ncentroid in float c;\nout vec4 o;\n"
    "void main(){ o=vec4(f.x,s,n,c); }\n";
  GLuint pr = PROG(vs, fs);
  if (!pr) return;
  static const float P[6][2] = {{-1, -1}, {1, -1}, {-1, 1}, {-1, 1}, {1, -1}, {1, 1}};
  float v[6 * 7];
  for (int i = 0; i < 6; i++) {
    float *p = v + i * 7;
    p[0] = P[i][0];
    p[1] = P[i][1];
    p[2] = (float)(10 * (i + 1)) / 255.0f;
    p[3] = p[4] = p[5] = 0.0f;
    p[6] = 51.0f / 255.0f;
  }
  mesh(v, 6, "241");
  glUseProgram(pr);
  for (int conv = 0; conv < 2 && C.status != ST_FAIL; conv++) {
    glProvokingVertex(conv ? GL_FIRST_VERTEX_CONVENTION : GL_LAST_VERTEX_CONVENTION);
    RENDER {
      clear_to(BGC);
      glDrawArrays(GL_TRIANGLES, 0, 6);
    }
    grab(W, H);
    RefTri t[2];
    for (int k = 0; k < 2; k++) {
      int pv = conv ? k * 3 : k * 3 + 2;
      for (int j = 0; j < 3; j++) {
        t[k].p[j][0] = P[k * 3 + j][0];
        t[k].p[j][1] = P[k * 3 + j][1];
        colb(t[k].c[j], 10 * (pv + 1), 51, 102, 153);
      }
    }
    tri_ref_check(t, 2, 0, 0, W, H, BGC, 1, conv ? "diff_first_vertex" : "diff_last_vertex");
  }
  glProvokingVertex(GL_LAST_VERTEX_CONVENTION);
}

/* Indexed triangle strips with primitive restart (index and fixed-index forms). */
static void sc_indexed_restart(void) {
  if (!fbo_tex(GL_RGBA8, W, H, NULL)) return;
  float ca[4], cb[4];
  pal(3, ca);
  pal(4, cb);
  const float R[2][4] = {{4, 4, 28, 60}, {36, 4, 60, 60}};
  float v[8 * 6];
  for (int r = 0; r < 2; r++)
    for (int k = 0; k < 4; k++) {
      float *p = v + (r * 4 + k) * 6;
      p[0] = ndc((k & 1) ? R[r][2] : R[r][0], W);
      p[1] = ndc((k & 2) ? R[r][3] : R[r][1], H);
      memcpy(p + 2, r ? cb : ca, 4 * sizeof(float));
    }
  GLuint pr = PROG(VS_P2C4, FS_VCOL);
  if (!pr) return;
  mesh(v, 8, "24");
  static const GLushort idx[9] = {0, 1, 2, 3, 0xFFFF, 4, 5, 6, 7};
  buf_new(GL_ELEMENT_ARRAY_BUFFER, sizeof idx, idx, GL_STATIC_DRAW);
  glUseProgram(pr);
  unsigned char *ref = ref_new(W, H, BGC);
  if (!ref) return;
  ref_rect(ref, W, 4, 4, 28, 60, ca);
  ref_rect(ref, W, 36, 4, 60, 60, cb);
  glEnable(GL_PRIMITIVE_RESTART);
  glPrimitiveRestartIndex(0xFFFF);
  RENDER {
    clear_to(BGC);
    glDrawElements(GL_TRIANGLE_STRIP, 9, GL_UNSIGNED_SHORT, NULL);
  }
  glDisable(GL_PRIMITIVE_RESTART);
  grab(W, H);
  ref_compare(ref, 0, "diff_restart_index");
  if (C.glver >= 43) {
    glEnable(GL_PRIMITIVE_RESTART_FIXED_INDEX);
    clear_to(BGC);
    glDrawElements(GL_TRIANGLE_STRIP, 9, GL_UNSIGNED_SHORT, NULL);
    glDisable(GL_PRIMITIVE_RESTART_FIXED_INDEX);
    chk("fixed-index restart");
    grab(W, H);
    ref_compare(ref, 0, "diff_fixed_index");
  }
  free(ref);
}

/* Instanced rectangles: per-instance colour (divisor 1) and gl_InstanceID placement. */
static void sc_instanced(void) {
  if (!fbo_tex(GL_RGBA8, W, H, NULL)) return;
  static const char *vs = V330
    "layout(location=0) in vec2 a_q;\nlayout(location=1) in vec4 a_col;\nuniform vec2 u_vp;\nout vec4 v_col;\n"
    "void main(){ vec2 cell=vec2(float(gl_InstanceID%4), float(gl_InstanceID/4));\n"
    " vec2 px=cell*16.0+2.0+a_q*12.0; v_col=a_col; gl_Position=vec4(px/u_vp*2.0-1.0,0.0,1.0); }\n";
  GLuint pr = PROG(vs, FS_VCOL);
  if (!pr) return;
  static const float q[12] = {0, 0, 1, 0, 0, 1, 0, 1, 1, 0, 1, 1};
  float cols[16 * 4];
  for (int i = 0; i < 16; i++) pal(10 + i, cols + i * 4);
  vao_new();
  buf_new(GL_ARRAY_BUFFER, sizeof q, q, GL_STATIC_DRAW);
  glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 0, NULL);
  glEnableVertexAttribArray(0);
  buf_new(GL_ARRAY_BUFFER, sizeof cols, cols, GL_STATIC_DRAW);
  glVertexAttribPointer(1, 4, GL_FLOAT, GL_FALSE, 0, NULL);
  glEnableVertexAttribArray(1);
  glVertexAttribDivisor(1, 1);
  glUseProgram(pr);
  glUniform2f(uloc(pr, "u_vp"), (float)W, (float)H);
  RENDER {
    clear_to(BGC);
    glDrawArraysInstanced(GL_TRIANGLES, 0, 6, 16);
  }
  grab(W, H);
  unsigned char *ref = ref_new(W, H, BGC);
  if (!ref) return;
  for (int i = 0; i < 16; i++) {
    int cx = i % 4, cy = i / 4;
    ref_rect(ref, W, cx * 16 + 2, cy * 16 + 2, cx * 16 + 14, cy * 16 + 14, cols + i * 4);
  }
  ref_compare(ref, 0, "diff");
  free(ref);
}

/* 4x4 RGBA8 texture: nearest, bilinear, repeat, mirrored repeat and texelFetch. */
static void sc_tex_sample(void) {
  if (!fbo_tex(GL_RGBA8, W, H, NULL)) return;
  unsigned char tx[16 * 4];
  float c[4];
  for (int i = 0; i < 16; i++) {
    pal(20 + i, c);
    for (int k = 0; k < 4; k++) tx[i * 4 + k] = (unsigned char)B8(c[k]);
  }
  static const char *fs = V330
    "uniform sampler2D t;\nuniform float u_scale;\nin vec2 v_uv;\nout vec4 o;\n"
    "void main(){ o=texture(t, v_uv*u_scale); }\n";
  static const char *fs_fetch = V330
    "uniform sampler2D t;\nout vec4 o;\n"
    "void main(){ o=texelFetch(t, ivec2(gl_FragCoord.xy)/16, 0); }\n";
  GLuint pr = PROG(VS_FST, fs), pf = PROG(VS_FST, fs_fetch);
  if (!pr || !pf) return;
  vao_new();
  GLuint fb = 0;
  glGetIntegerv(GL_FRAMEBUFFER_BINDING, (GLint *)&fb);
  tex2d(GL_RGBA8, 4, 4, GL_RGBA, GL_UNSIGNED_BYTE, tx, GL_NEAREST, GL_NEAREST);
  unsigned char *ref = ref_new(W, H, BGC);
  if (!ref) return;
  static const struct { const char *key; GLenum filt, wrap; float scale; int tol; } P[4] = {
    {"diff_nearest", GL_NEAREST, GL_CLAMP_TO_EDGE, 1.0f, 0},
    {"diff_bilinear", GL_LINEAR, GL_CLAMP_TO_EDGE, 1.0f, 2},
    {"diff_repeat", GL_NEAREST, GL_REPEAT, 2.5f, 0},
    {"diff_mirrored", GL_NEAREST, GL_MIRRORED_REPEAT, 2.5f, 0},
  };
  glUseProgram(pr);
  glUniform1i(uloc(pr, "t"), 0);
  for (int m = 0; m < 4; m++) {
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, (GLint)P[m].filt);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, (GLint)P[m].filt);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, (GLint)P[m].wrap);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, (GLint)P[m].wrap);
    glUniform1f(uloc(pr, "u_scale"), P[m].scale);
    RENDER {
      clear_to(BGC);
      glDrawArrays(GL_TRIANGLES, 0, 3);
    }
    grab(W, H);
    for (int y = 0; y < H; y++)
      for (int x = 0; x < W; x++) {
        float u = ((float)x + 0.5f) / (float)W * P[m].scale, vv = ((float)y + 0.5f) / (float)H * P[m].scale;
        float e[4];
        if (P[m].filt == GL_NEAREST) {
          float fu = u, fv = vv;
          if (P[m].wrap == GL_REPEAT) { fu = u - floorf(u); fv = vv - floorf(vv); }
          if (P[m].wrap == GL_MIRRORED_REPEAT) {
            float iu = floorf(u), iv = floorf(vv);
            fu = u - iu; fv = vv - iv;
            if ((int)iu & 1) fu = 1.0f - fu;
            if ((int)iv & 1) fv = 1.0f - fv;
          }
          int i = (int)floorf(fu * 4.0f), j = (int)floorf(fv * 4.0f);
          i = i < 0 ? 0 : i > 3 ? 3 : i;
          j = j < 0 ? 0 : j > 3 ? 3 : j;
          for (int k = 0; k < 4; k++) e[k] = (float)tx[(j * 4 + i) * 4 + k] / 255.0f;
        } else {
          float tu = u * 4.0f - 0.5f, tv = vv * 4.0f - 0.5f;
          int i0 = (int)floorf(tu), j0 = (int)floorf(tv);
          float fu = tu - (float)i0, fv = tv - (float)j0;
          for (int k = 0; k < 4; k++) {
            float s = 0.0f;
            for (int dj = 0; dj < 2; dj++)
              for (int di = 0; di < 2; di++) {
                int ii = i0 + di, jj = j0 + dj;
                ii = ii < 0 ? 0 : ii > 3 ? 3 : ii;
                jj = jj < 0 ? 0 : jj > 3 ? 3 : jj;
                float wgt = (di ? fu : 1.0f - fu) * (dj ? fv : 1.0f - fv);
                s += wgt * (float)tx[(jj * 4 + ii) * 4 + k] / 255.0f;
              }
            e[k] = s;
          }
        }
        put_px(ref, W, x, y, e);
      }
    ref_compare(ref, P[m].tol, P[m].key);
  }
  glUseProgram(pf);
  glUniform1i(uloc(pf, "t"), 0);
  clear_to(BGC);
  glDrawArrays(GL_TRIANGLES, 0, 3);
  chk("texelFetch draw");
  grab(W, H);
  for (int y = 0; y < H; y++)
    for (int x = 0; x < W; x++) {
      float e[4];
      for (int k = 0; k < 4; k++) e[k] = (float)tx[((y / 16) * 4 + x / 16) * 4 + k] / 255.0f;
      put_px(ref, W, x, y, e);
    }
  ref_compare(ref, 0, "diff_texelfetch");
  (void)fb;
  free(ref);
}

/* ------------------------------------------------------------------------ */
/* Scenes, part 2: mipmaps, sRGB, formats, MRT, blending, depth, stencil, MSAA */
/* ------------------------------------------------------------------------ */

static void count_check(int bad, const char *key, const char *what) {
  ex_int(key, bad);
  if (bad) {
    C.checks_bad++;
    fail("%s: %d values wrong", what, bad);
  } else {
    C.checks_ok++;
  }
}

/* glGenerateMipmap chain (textureLod 1, 2, 4) and explicitly uploaded levels. */
static void sc_tex_mipmap(void) {
  if (!fbo_tex(GL_RGBA8, W, H, NULL)) return;
  static const char *fs = V330
    "uniform sampler2D t;\nuniform float u_lod;\nin vec2 v_uv;\nout vec4 o;\n"
    "void main(){ o=textureLod(t, v_uv, u_lod); }\n";
  static const char *fs_cols = V330
    "uniform sampler2D t;\nin vec2 v_uv;\nout vec4 o;\n"
    "void main(){ o=textureLod(t, v_uv, float(int(gl_FragCoord.x)/16)); }\n";
  GLuint pr = PROG(VS_FST, fs), pc = PROG(VS_FST, fs_cols);
  if (!pr || !pc) return;
  vao_new();
  unsigned char tx[16 * 16 * 4];
  for (int j = 0; j < 16; j++)
    for (int i = 0; i < 16; i++) {
      unsigned char *p = tx + (j * 16 + i) * 4;
      int red = ((i / 2 + j / 2) % 2) == 0;
      p[0] = red ? 255 : 0; p[1] = 0; p[2] = red ? 0 : 255; p[3] = 255;
    }
  tex2d(GL_RGBA8, 16, 16, GL_RGBA, GL_UNSIGNED_BYTE, tx, GL_NEAREST_MIPMAP_NEAREST, GL_NEAREST);
  glGenerateMipmap(GL_TEXTURE_2D);
  chk("glGenerateMipmap");
  glUseProgram(pr);
  glUniform1i(uloc(pr, "t"), 0);
  unsigned char *ref = ref_new(W, H, BGC);
  if (!ref) return;
  static const int lods[3] = {1, 2, 4};
  static const char *keys[3] = {"diff_generated_level1", "diff_generated_level2", "diff_generated_level4"};
  for (int m = 0; m < 3; m++) {
    glUniform1f(uloc(pr, "u_lod"), (float)lods[m]);
    RENDER {
      clear_to(BGC);
      glDrawArrays(GL_TRIANGLES, 0, 3);
    }
    grab(W, H);
    int lsz = 16 >> lods[m];
    for (int y = 0; y < H; y++)
      for (int x = 0; x < W; x++) {
        float e[4] = {0.5f, 0.0f, 0.5f, 1.0f};
        if (m == 0) {
          int red = ((x * lsz / W + y * lsz / H) % 2) == 0;
          e[0] = red ? 1.0f : 0.0f;
          e[2] = red ? 0.0f : 1.0f;
        }
        put_px(ref, W, x, y, e);
      }
    ref_compare(ref, m == 0 ? 0 : 1, keys[m]);
  }
  tex_new(GL_TEXTURE_2D);
  for (int l = 0; l < 5; l++) {
    int s = 16 >> l;
    float c[4];
    pal(40 + l, c);
    for (int i = 0; i < s * s; i++)
      for (int k = 0; k < 4; k++) tx[i * 4 + k] = (unsigned char)B8(c[k]);
    glTexImage2D(GL_TEXTURE_2D, l, GL_RGBA8, s, s, 0, GL_RGBA, GL_UNSIGNED_BYTE, tx);
  }
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST_MIPMAP_NEAREST);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAX_LEVEL, 4);
  glUseProgram(pc);
  glUniform1i(uloc(pc, "t"), 0);
  clear_to(BGC);
  glDrawArrays(GL_TRIANGLES, 0, 3);
  chk("uploaded levels draw");
  grab(W, H);
  for (int y = 0; y < H; y++)
    for (int x = 0; x < W; x++) {
      float c[4];
      pal(40 + x / 16, c);
      put_px(ref, W, x, y, c);
    }
  ref_compare(ref, 0, "diff_uploaded_levels");
  free(ref);
}

/* sRGB texture decode, GL_FRAMEBUFFER_SRGB encode, and an sRGB target with encoding off. */
static void sc_srgb(void) {
  static const char *fs_t = V330 "uniform sampler2D t;\nout vec4 o;\nvoid main(){ o=texelFetch(t, ivec2(0), 0); }\n";
  GLuint pt = PROG(VS_FST, fs_t), pu = PROG(VS_FST, FS_UCOL);
  if (!pt || !pu) return;
  vao_new();
  if (!fbo_tex(GL_RGBA8, 16, 16, NULL)) return;
  unsigned char texel[4] = {188, 188, 188, 255};
  tex2d(GL_SRGB8_ALPHA8, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, texel, GL_NEAREST, GL_NEAREST);
  glUseProgram(pt);
  glUniform1i(uloc(pt, "t"), 0);
  RENDER {
    clear_to(BGC);
    glDrawArrays(GL_TRIANGLES, 0, 3);
  }
  grab(16, 16);
  px_check(8, 8, 128, 128, 128, 255, 1, "sRGB texture decode (188 -> 128)");
  ex_int("decoded", px_at(8, 8)[0]);
  if (!fbo_tex(GL_SRGB8_ALPHA8, 16, 16, NULL)) return;
  glUseProgram(pu);
  glUniform4f(uloc(pu, "u_col"), 0.5f, 0.5f, 0.5f, 1.0f);
  glEnable(GL_FRAMEBUFFER_SRGB);
  clear_to(BGC);
  glDrawArrays(GL_TRIANGLES, 0, 3);
  glDisable(GL_FRAMEBUFFER_SRGB);
  chk("sRGB encode draw");
  grab(16, 16);
  px_check(8, 8, 188, 188, 188, 255, 1, "GL_FRAMEBUFFER_SRGB encode (0.5 -> 188)");
  ex_int("encoded", px_at(8, 8)[0]);
  clear_to(BGC);
  glDrawArrays(GL_TRIANGLES, 0, 3);
  chk("sRGB target, encoding off");
  grab(16, 16);
  px_check(8, 8, 128, 128, 128, 255, 1, "sRGB target with GL_FRAMEBUFFER_SRGB off (0.5 -> 128)");
}

/* Render-target formats written with a constant colour and read back as float; RGBA16F accumulation. */
static void sc_rt_formats(void) {
  static const struct { const char *name; GLenum f; float tol[4]; int nc; } F[] = {
    {"RGBA8", GL_RGBA8, {0.003f, 0.003f, 0.003f, 0.003f}, 4},
    {"RGB10_A2", GL_RGB10_A2, {0.0011f, 0.0011f, 0.0011f, 0.01f}, 4},
    {"RGBA16", GL_RGBA16, {1e-4f, 1e-4f, 1e-4f, 1e-4f}, 4},
    {"RGBA16F", GL_RGBA16F, {1e-3f, 1e-3f, 1e-3f, 1e-3f}, 4},
    {"RGBA32F", GL_RGBA32F, {1e-6f, 1e-6f, 1e-6f, 1e-6f}, 4},
    {"R11F_G11F_B10F", GL_R11F_G11F_B10F, {2e-3f, 2e-3f, 4e-3f, 0}, 3},
    {"RG16", GL_RG16, {1e-4f, 1e-4f, 0, 0}, 2},
    {"RG16F", GL_RG16F, {1e-3f, 1e-3f, 0, 0}, 2},
    {"R8", GL_R8, {0.003f, 0, 0, 0}, 1},
    {"R32F", GL_R32F, {1e-6f, 0, 0, 0}, 1},
  };
  GLuint pu = PROG(VS_FST, FS_UCOL);
  if (!pu) return;
  vao_new();
  glUseProgram(pu);
  const float val[4] = {0.25f, 0.5f, 0.75f, 1.0f};
  float raw[8 * 8 * 4];
  Str bad = {0};
  for (size_t i = 0; i < sizeof F / sizeof F[0]; i++) {
    GLuint t = tex_new(GL_TEXTURE_2D);
    glTexImage2D(GL_TEXTURE_2D, 0, (GLint)F[i].f, 8, 8, 0, GL_RGBA, GL_FLOAT, NULL);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    fbo_new();
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, t, 0);
    glViewport(0, 0, 8, 8);
    chk(F[i].name);
    if (glCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE) {
      fail("%s is not renderable", F[i].name);
      C.checks_bad++;
      continue;
    }
    glUniform4fv(uloc(pu, "u_col"), 1, val);
    clear_to(BGC);
    glDrawArrays(GL_TRIANGLES, 0, 3);
    grab_float(8, 8, 255.0f, raw);
    const float *p = raw + (4 * 8 + 4) * 4;
    int ok = 1;
    for (int k = 0; k < 4; k++) {
      float e = k < F[i].nc ? val[k] : (k == 3 ? 1.0f : 0.0f);
      if (fabsf(p[k] - e) > F[i].tol[k] + 1e-7f) ok = 0;
    }
    if (ok) C.checks_ok++;
    else {
      C.checks_bad++;
      fail("%s reads back (%g,%g,%g,%g)", F[i].name, p[0], p[1], p[2], p[3]);
      if (bad.n) s_putc(&bad, ' ');
      s_puts(&bad, F[i].name);
    }
  }
  ex_str("wrong_formats", s_cstr(&bad));
  s_free(&bad);
  GLuint t = tex_new(GL_TEXTURE_2D);
  glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA16F, 8, 8, 0, GL_RGBA, GL_FLOAT, NULL);
  fbo_new();
  glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, t, 0);
  glViewport(0, 0, 8, 8);
  if (!fbo_ok("RGBA16F accumulation")) return;
  const float zero[4] = {0, 0, 0, 0}, add[4] = {0.3f, 0.3f, 0.3f, 0.3f};
  glUniform4fv(uloc(pu, "u_col"), 1, add);
  RENDER {
    clear_to(zero);
    glEnable(GL_BLEND);
    glBlendFunc(GL_ONE, GL_ONE);
    for (int k = 0; k < 4; k++) glDrawArrays(GL_TRIANGLES, 0, 3);
    glDisable(GL_BLEND);
  }
  glBlendFunc(GL_ONE, GL_ZERO);
  grab_float(8, 8, 200.0f, raw);
  ex_num("hdr_accumulated", raw[(4 * 8 + 4) * 4]);
  if (fabsf(raw[(4 * 8 + 4) * 4] - 1.2f) > 0.004f) {
    fail("RGBA16F additive blending of 4 x 0.3 gives %g, expected 1.2", raw[(4 * 8 + 4) * 4]);
    C.checks_bad++;
  } else {
    C.checks_ok++;
  }
}

/* Four render targets of different types written in one pass. */
static void sc_mrt(void) {
  int maxdb = geti(GL_MAX_DRAW_BUFFERS);
  ex_int("max_draw_buffers", maxdb);
  if (maxdb < 4) { skip("fewer than 4 draw buffers"); return; }
  static const char *fs = V330
    "layout(location=0) out vec4 o0;\nlayout(location=1) out vec4 o1;\n"
    "layout(location=2) out uint o2;\nlayout(location=3) out vec2 o3;\n"
    "void main(){ ivec2 p=ivec2(gl_FragCoord.xy);\n"
    " o0=vec4(float(p.x*4)/255.0, float(p.y*4)/255.0, 51.0/255.0, 1.0);\n"
    " o1=vec4(float(p.x)*0.5, -float(p.y), 1000.0, 0.25);\n"
    " o2=uint(p.x)+uint(p.y)*1000u+0xABC00000u;\n"
    " o3=vec2(float(p.x)*1.25, float(p.y)+0.5); }\n";
  GLuint pr = PROG(VS_FST, fs);
  if (!pr) return;
  vao_new();
  fbo_new();
  const GLenum fmts[4] = {GL_RGBA8, GL_RGBA16F, GL_R32UI, GL_RG32F};
  for (int i = 0; i < 4; i++) {
    GLenum fm, ty;
    fmt_for(fmts[i], &fm, &ty);
    if (fmts[i] == GL_RG32F) { fm = GL_RG; ty = GL_FLOAT; }
    GLuint t = tex2d(fmts[i], W, H, fm, ty, NULL, GL_NEAREST, GL_NEAREST);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0 + (GLenum)i, GL_TEXTURE_2D, t, 0);
  }
  const GLenum bufs[4] = {GL_COLOR_ATTACHMENT0, GL_COLOR_ATTACHMENT1, GL_COLOR_ATTACHMENT2, GL_COLOR_ATTACHMENT3};
  glDrawBuffers(4, bufs);
  glViewport(0, 0, W, H);
  if (!chk("mrt setup") || !fbo_ok("4 attachments")) return;
  glUseProgram(pr);
  RENDER { glDrawArrays(GL_TRIANGLES, 0, 3); }
  glReadBuffer(GL_COLOR_ATTACHMENT0);
  grab(W, H);
  unsigned char *ref = ref_new(W, H, BGC);
  if (!ref) return;
  for (int y = 0; y < H; y++)
    for (int x = 0; x < W; x++) {
      float e[4];
      colb(e, x * 4, y * 4, 51, 255);
      put_px(ref, W, x, y, e);
    }
  ref_compare(ref, 0, "diff_rgba8");
  free(ref);
  float *fb = malloc((size_t)W * H * 4 * sizeof(float));
  uint32_t *ub = malloc((size_t)W * H * sizeof(uint32_t));
  if (!fb || !ub) { free(fb); free(ub); fail("out of memory"); return; }
  glReadBuffer(GL_COLOR_ATTACHMENT1);
  grab_float(W, H, 4.0f, fb);
  int bad = 0;
  for (int y = 0; y < H; y++)
    for (int x = 0; x < W; x++) {
      const float *p = fb + (y * W + x) * 4;
      if (p[0] != (float)x * 0.5f || p[1] != -(float)y || p[2] != 1000.0f || p[3] != 0.25f) bad++;
    }
  count_check(bad, "bad_rgba16f", "RGBA16F attachment");
  glReadBuffer(GL_COLOR_ATTACHMENT2);
  grab_uint(W, H, 1, ub);
  bad = 0;
  for (int y = 0; y < H; y++)
    for (int x = 0; x < W; x++)
      if (ub[y * W + x] != (uint32_t)x + (uint32_t)y * 1000u + 0xABC00000u) bad++;
  count_check(bad, "bad_r32ui", "R32UI attachment");
  glReadBuffer(GL_COLOR_ATTACHMENT3);
  grab_float(W, H, 4.0f, fb);
  bad = 0;
  for (int y = 0; y < H; y++)
    for (int x = 0; x < W; x++) {
      const float *p = fb + (y * W + x) * 4;
      if (p[0] != (float)x * 1.25f || p[1] != (float)y + 0.5f) bad++;
    }
  count_check(bad, "bad_rg32f", "RG32F attachment");
  free(fb);
  free(ub);
}

/* Eight blend states over a known background, against CPU blending. */
static void sc_blend(void) {
  if (!fbo_tex(GL_RGBA8, W, H, NULL)) return;
  Rect R;
  if (!rect_init(&R, W, H)) return;
  float bg[4], src[4], cc[4] = {0.25f, 0.5f, 0.75f, 1.0f};
  colb(bg, 40, 80, 120, 200);
  colb(src, 200, 100, 50, 128);
  RENDER {
    clear_to(bg);
    rect_use(&R);
    glEnable(GL_BLEND);
    for (int m = 0; m < 8; m++) {
      glBlendEquation(GL_FUNC_ADD);
      switch (m) {
        case 0: glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA); break;
        case 1: glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_ALPHA); break;
        case 2: glBlendFunc(GL_ONE, GL_ONE); break;
        case 3: glBlendEquation(GL_MIN); break;
        case 4: glBlendEquation(GL_MAX); break;
        case 5: glBlendEquation(GL_FUNC_SUBTRACT); glBlendFunc(GL_ONE, GL_ONE); break;
        case 6: glBlendEquation(GL_FUNC_REVERSE_SUBTRACT); glBlendFunc(GL_ONE, GL_ONE); break;
        default:
          glBlendColor(cc[0], cc[1], cc[2], cc[3]);
          glBlendFuncSeparate(GL_CONSTANT_COLOR, GL_ONE_MINUS_CONSTANT_COLOR, GL_ZERO, GL_ONE);
          break;
      }
      rect_draw(&R, (float)(m * 8), 0, (float)(m * 8 + 8), (float)H, src[0], src[1], src[2], src[3]);
    }
    glDisable(GL_BLEND);
    glBlendEquation(GL_FUNC_ADD);
    glBlendFunc(GL_ONE, GL_ZERO);
  }
  grab(W, H);
  unsigned char *ref = ref_new(W, H, bg);
  if (!ref) return;
  for (int m = 0; m < 8; m++) {
    float e[4];
    for (int k = 0; k < 4; k++) {
      float s = src[k], d = bg[k], sa = src[3], r;
      switch (m) {
        case 0: r = s * sa + d * (1.0f - sa); break;
        case 1: r = s + d * (1.0f - sa); break;
        case 2: r = s + d; break;
        case 3: r = fminf(s, d); break;
        case 4: r = fmaxf(s, d); break;
        case 5: r = s - d; break;
        case 6: r = d - s; break;
        default: r = k < 3 ? s * cc[k] + d * (1.0f - cc[k]) : d; break;
      }
      e[k] = r < 0.0f ? 0.0f : r > 1.0f ? 1.0f : r;
    }
    ref_rect(ref, W, m * 8, 0, m * 8 + 8, H, e);
  }
  ref_compare(ref, 1, "diff");
  free(ref);
}

/* Dual-source blending (SRC1_COLOR), as used by sub-pixel text renderers. */
static void sc_dual_source(void) {
  int n = geti(GL_MAX_DUAL_SOURCE_DRAW_BUFFERS);
  ex_int("max_dual_source_draw_buffers", n);
  if (n < 1) { skip("no dual-source draw buffers"); return; }
  if (!fbo_tex(GL_RGBA8, W, H, NULL)) return;
  static const char *fs = V330
    "layout(location=0, index=0) out vec4 c0;\nlayout(location=0, index=1) out vec4 c1;\n"
    "uniform vec4 u_a, u_b;\nvoid main(){ c0=u_a; c1=u_b; }\n";
  GLuint pr = PROG(VS_FST, fs);
  if (!pr) return;
  vao_new();
  glUseProgram(pr);
  float bg[4], a[4], b[4];
  colb(bg, 40, 80, 120, 200);
  colb(a, 200, 100, 50, 255);
  colb(b, 64, 128, 192, 255);
  glUniform4fv(uloc(pr, "u_a"), 1, a);
  glUniform4fv(uloc(pr, "u_b"), 1, b);
  RENDER {
    clear_to(bg);
    glEnable(GL_BLEND);
    glBlendFunc(GL_SRC1_COLOR, GL_ONE_MINUS_SRC1_COLOR);
    glDrawArrays(GL_TRIANGLES, 0, 3);
    glDisable(GL_BLEND);
  }
  glBlendFunc(GL_ONE, GL_ZERO);
  grab(W, H);
  float e[4];
  for (int k = 0; k < 4; k++) e[k] = a[k] * b[k] + bg[k] * (1.0f - b[k]);
  unsigned char *ref = ref_new(W, H, e);
  if (!ref) return;
  ref_compare(ref, 1, "diff");
  free(ref);
}

/* Depth test (LESS) with five depth formats; depth read-back of the nearest surface. */
static void sc_depth(void) {
  static const struct { const char *name; GLenum f; float tol; } F[] = {
    {"D16", GL_DEPTH_COMPONENT16, 1e-4f}, {"D24", GL_DEPTH_COMPONENT24, 1e-5f},
    {"D24S8", GL_DEPTH24_STENCIL8, 1e-5f}, {"D32F", GL_DEPTH_COMPONENT32F, 1e-6f},
    {"D32FS8", GL_DEPTH32F_STENCIL8, 1e-6f}};
  static const float RC[3][5] = {{4, 4, 44, 44, 0.5f}, {20, 20, 60, 60, -0.2f}, {12, 30, 52, 62, 0.1f}};
  float c[3][4];
  for (int r = 0; r < 3; r++) pal(50 + r, c[r]);
  unsigned char *ref = ref_new(W, H, BGC);
  if (!ref) return;
  for (int y = 0; y < H; y++)
    for (int x = 0; x < W; x++) {
      float best = 1.0f;
      const float *col = BGC;
      for (int r = 0; r < 3; r++)
        if (x >= RC[r][0] && x < RC[r][2] && y >= RC[r][1] && y < RC[r][3] && RC[r][4] * 0.5f + 0.5f < best) {
          best = RC[r][4] * 0.5f + 0.5f;
          col = c[r];
        }
      put_px(ref, W, x, y, col);
    }
  Rect R;
  int have_rect = 0;
  for (size_t i = 0; i < sizeof F / sizeof F[0]; i++) {
    if (!fbo_tex(GL_RGBA8, W, H, NULL)) break;
    fbo_depth(F[i].f, W, H, 0);
    if (!fbo_ok(F[i].name)) break;
    if (!have_rect) {
      if (!rect_init(&R, W, H)) break;
      have_rect = 1;
    }
    rect_use(&R);
    RENDER {
      glClearColor(BGC[0], BGC[1], BGC[2], BGC[3]);
      glClearDepth(1.0);
      glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT | GL_STENCIL_BUFFER_BIT);
      glEnable(GL_DEPTH_TEST);
      glDepthFunc(GL_LESS);
      for (int r = 0; r < 3; r++) {
        glUniform1f(R.z, RC[r][4]);
        rect_draw(&R, RC[r][0], RC[r][1], RC[r][2], RC[r][3], c[r][0], c[r][1], c[r][2], c[r][3]);
      }
      glDisable(GL_DEPTH_TEST);
    }
    glUniform1f(R.z, 0.0f);
    grab(W, H);
    char key[48];
    snprintf(key, sizeof key, "diff_%s", F[i].name);
    ref_compare(ref, 0, key);
    float d = -1.0f;
    glReadPixels(30, 30, 1, 1, GL_DEPTH_COMPONENT, GL_FLOAT, &d);
    chk("depth read-back");
    snprintf(key, sizeof key, "depth_%s", F[i].name);
    ex_num(key, d);
    if (fabsf(d - 0.4f) > F[i].tol) {
      fail("%s depth at (30,30) = %.6f, expected 0.4", F[i].name, d);
      C.checks_bad++;
    } else {
      C.checks_ok++;
    }
  }
  free(ref);
}

/* Stencil INCR counting of overlaps, then EQUAL-masked colour passes; stencil read-back. */
static void sc_stencil(void) {
  if (!fbo_tex(GL_RGBA8, W, H, NULL)) return;
  fbo_depth(GL_DEPTH24_STENCIL8, W, H, 0);
  if (!fbo_ok("depth-stencil")) return;
  Rect R;
  if (!rect_init(&R, W, H)) return;
  rect_use(&R);
  static const int RS[3][4] = {{4, 4, 40, 40}, {20, 20, 56, 56}, {12, 30, 48, 60}};
  float c[4][4];
  for (int k = 0; k < 4; k++) pal(60 + k, c[k]);
  RENDER {
    glClearColor(BGC[0], BGC[1], BGC[2], BGC[3]);
    glClearStencil(0);
    glClear(GL_COLOR_BUFFER_BIT | GL_STENCIL_BUFFER_BIT);
    glEnable(GL_STENCIL_TEST);
    glColorMask(GL_FALSE, GL_FALSE, GL_FALSE, GL_FALSE);
    glStencilFunc(GL_ALWAYS, 0, 0xFF);
    glStencilOp(GL_KEEP, GL_KEEP, GL_INCR);
    for (int r = 0; r < 3; r++) rect_draw(&R, (float)RS[r][0], (float)RS[r][1], (float)RS[r][2], (float)RS[r][3], 1, 1, 1, 1);
    glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
    glStencilOp(GL_KEEP, GL_KEEP, GL_KEEP);
    for (int k = 1; k <= 3; k++) {
      glStencilFunc(GL_EQUAL, k, 0xFF);
      rect_draw(&R, 0, 0, (float)W, (float)H, c[k][0], c[k][1], c[k][2], c[k][3]);
    }
    glDisable(GL_STENCIL_TEST);
  }
  grab(W, H);
  unsigned char *ref = ref_new(W, H, BGC), *raw = malloc((size_t)W * H);
  if (!ref || !raw) { free(ref); free(raw); return; }
  int cnt[H][W];
  for (int y = 0; y < H; y++)
    for (int x = 0; x < W; x++) {
      int n = 0;
      for (int r = 0; r < 3; r++) n += x >= RS[r][0] && x < RS[r][2] && y >= RS[r][1] && y < RS[r][3];
      cnt[y][x] = n;
      if (n) put_px(ref, W, x, y, c[n]);
    }
  ref_compare(ref, 0, "diff_colour");
  grab_stencil(W, H, 60, raw);
  int bad = 0;
  for (int y = 0; y < H; y++)
    for (int x = 0; x < W; x++) bad += raw[y * W + x] != cnt[y][x];
  count_check(bad, "bad_stencil", "stencil counts");
  free(ref);
  free(raw);
}

/* Fragment shader writes the stencil reference (ARB_shader_stencil_export). */
static void sc_stencil_export(void) {
  if (!has_ext("GL_ARB_shader_stencil_export")) { skip("GL_ARB_shader_stencil_export is not exposed"); return; }
  if (!fbo_tex(GL_RGBA8, W, H, NULL)) return;
  fbo_depth(GL_DEPTH24_STENCIL8, W, H, 0);
  if (!fbo_ok("depth-stencil")) return;
  static const char *fs = V330
    "#extension GL_ARB_shader_stencil_export : require\nout vec4 o;\n"
    "void main(){ gl_FragStencilRefARB = int(gl_FragCoord.x) / 8 + 1; o = vec4(0.0, 0.0, 1.0, 1.0); }\n";
  GLuint pr = PROG(VS_FST, fs);
  if (!pr) return;
  vao_new();
  glUseProgram(pr);
  RENDER {
    glClearColor(BGC[0], BGC[1], BGC[2], BGC[3]);
    glClearStencil(0);
    glClear(GL_COLOR_BUFFER_BIT | GL_STENCIL_BUFFER_BIT);
    glEnable(GL_STENCIL_TEST);
    glStencilFunc(GL_ALWAYS, 0, 0xFF);
    glStencilOp(GL_KEEP, GL_KEEP, GL_REPLACE);
    glDrawArrays(GL_TRIANGLES, 0, 3);
    glDisable(GL_STENCIL_TEST);
  }
  grab(W, H);
  float blue[4] = {0, 0, 1, 1};
  unsigned char *ref = ref_new(W, H, blue), *raw = malloc((size_t)W * H);
  if (!ref || !raw) { free(ref); free(raw); return; }
  ref_compare(ref, 0, "diff_colour");
  grab_stencil(W, H, 28, raw);
  int bad = 0;
  for (int y = 0; y < H; y++)
    for (int x = 0; x < W; x++) bad += raw[y * W + x] != x / 8 + 1;
  count_check(bad, "bad_stencil", "exported stencil values");
  free(ref);
  free(raw);
}

/* Multisampled colour (2, 4, 8 samples) resolved with glBlitFramebuffer. */
static void sc_msaa(void) {
  int maxs = geti(GL_MAX_SAMPLES);
  ex_int("max_samples", maxs);
  static const float T[3][2] = {{-0.8f, -0.9f}, {0.9f, -0.7f}, {-0.3f, 0.85f}};
  float v[18];
  for (int k = 0; k < 3; k++) {
    v[k * 6] = T[k][0];
    v[k * 6 + 1] = T[k][1];
    v[k * 6 + 2] = v[k * 6 + 3] = v[k * 6 + 4] = v[k * 6 + 5] = 1.0f;
  }
  GLuint pr = PROG(VS_P2C4, FS_VCOL);
  if (!pr) return;
  mesh(v, 3, "24");
  float wx[3], wy[3];
  for (int k = 0; k < 3; k++) {
    wx[k] = (T[k][0] + 1.0f) * 0.5f * W;
    wy[k] = (T[k][1] + 1.0f) * 0.5f * H;
  }
  float area = (wx[1] - wx[0]) * (wy[2] - wy[0]) - (wy[1] - wy[0]) * (wx[2] - wx[0]);
  float sgn = area > 0 ? 1.0f : -1.0f;
  static const int SAMP[3] = {2, 4, 8};
  for (int si = 0; si < 3 && C.status != ST_FAIL; si++) {
    int s = SAMP[si];
    char key[40];
    if (s > maxs) {
      snprintf(key, sizeof key, "samples_%d", s);
      ex_str(key, "unsupported");
      continue;
    }
    GLuint tss = 0;
    GLuint fss = fbo_tex(GL_RGBA8, W, H, &tss);
    if (!fss) return;
    GLuint fms = fbo_new();
    rb_new(GL_RGBA8, s, W, H);
    glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_RENDERBUFFER, C.objs[OT_RB][C.nobj[OT_RB] - 1]);
    GLint got = 0;
    glGetRenderbufferParameteriv(GL_RENDERBUFFER, GL_RENDERBUFFER_SAMPLES, &got);
    snprintf(key, sizeof key, "samples_%d", s);
    ex_int(key, got);
    if (!chk("msaa setup") || !fbo_ok("multisampled colour")) return;
    glUseProgram(pr);
    RENDER {
      glBindFramebuffer(GL_FRAMEBUFFER, fms);
      clear_to(BGC);
      glDrawArrays(GL_TRIANGLES, 0, 3);
      glBindFramebuffer(GL_READ_FRAMEBUFFER, fms);
      glBindFramebuffer(GL_DRAW_FRAMEBUFFER, fss);
      glBlitFramebuffer(0, 0, W, H, 0, 0, W, H, GL_COLOR_BUFFER_BIT, GL_NEAREST);
    }
    glBindFramebuffer(GL_FRAMEBUFFER, fss);
    grab(W, H);
    int bad_in = 0, bad_out = 0, partial = 0;
    for (int y = 0; y < H; y++)
      for (int x = 0; x < W; x++) {
        int all_in = 1, out_any = 0;
        for (int e = 0; e < 3; e++) {
          int a = e, b = (e + 1) % 3, n_out = 0;
          for (int cy = 0; cy < 2; cy++)
            for (int cx = 0; cx < 2; cx++) {
              float px = (float)(x + cx), py = (float)(y + cy);
              float ev = ((wx[b] - wx[a]) * (py - wy[a]) - (wy[b] - wy[a]) * (px - wx[a])) * sgn;
              if (ev < 0) { n_out++; all_in = 0; }
            }
          if (n_out == 4) out_any = 1;
        }
        int g = px_at(x, y)[0];
        if (all_in && g != 255) bad_in++;
        else if (out_any && g != 0) bad_out++;
        else if (!all_in && !out_any && g > 0 && g < 255) partial++;
      }
    snprintf(key, sizeof key, "partial_%d", s);
    ex_int(key, partial);
    if (bad_in || bad_out) {
      fail("%dx: %d covered pixels not white, %d uncovered pixels not black", s, bad_in, bad_out);
      C.checks_bad++;
    } else if (partial < 20) {
      fail("%dx: only %d edge pixels have partial coverage; the resolve looks single-sampled", s, partial);
      C.checks_bad++;
    } else {
      C.checks_ok++;
    }
  }
}

/* ------------------------------------------------------------------------ */
/* Scenes, part 3: uniform blocks, compute, xfb, GS/tess, raster modes, copies */
/* ------------------------------------------------------------------------ */

/* Solid fill of the pixel rectangles in `rects` (x0,y0,x1,y1) over BGC, colour c. */
static void expect_rects(const int (*rects)[4], int n, const float c[4], const char *key, int tol) {
  unsigned char *ref = ref_new(W, H, BGC);
  if (!ref) return;
  for (int i = 0; i < n; i++) ref_rect(ref, W, rects[i][0], rects[i][1], rects[i][2], rects[i][3], c);
  ref_compare(ref, tol, key);
  free(ref);
}

/* std140 uniform block with vec3 / mat4 / float[3] / ivec2 padding rules. */
static void sc_ubo_std140(void) {
  static const char *fs = V330
    "layout(std140) uniform U { float a; vec3 b; mat4 m; float arr[3]; ivec2 iv; vec4 last; };\nout vec4 o;\n"
    "void main(){ int c=int(gl_FragCoord.x)/8;\n"
    " if(c==0) o=vec4(a,b); else if(c==1) o=m[0]; else if(c==2) o=m[3];\n"
    " else if(c==3) o=vec4(arr[0],arr[1],arr[2],float(iv.x+iv.y)); else o=last; }\n";
  GLuint pr = PROG(VS_FST, fs);
  if (!pr) return;
  vao_new();
  GLuint t = 0;
  if (!fbo_tex(GL_RGBA32F, 40, 8, &t)) return;
  float u[44] = {0};
  u[0] = 1.5f;                                    /* a @0 */
  u[4] = 2.0f; u[5] = 3.0f; u[6] = 4.0f;          /* b @16 */
  for (int i = 0; i < 16; i++) u[8 + i] = 10.0f + (float)i;  /* m @32, columns of 16 bytes */
  u[24] = 30.0f; u[28] = 31.0f; u[32] = 32.0f;     /* arr @96, stride 16 */
  int32_t iv[2] = {7, 35};                         /* iv @144 */
  memcpy(&u[36], iv, sizeof iv);
  u[40] = -1.0f; u[41] = 0.5f; u[42] = 1e6f; u[43] = 0.125f; /* last @160 */
  buf_new(GL_UNIFORM_BUFFER, sizeof u, u, GL_STATIC_DRAW);
  glBindBufferBase(GL_UNIFORM_BUFFER, 0, C.objs[OT_BUF][C.nobj[OT_BUF] - 1]);
  GLuint bi = glGetUniformBlockIndex(pr, "U");
  if (bi == GL_INVALID_INDEX) { fail("uniform block U not found"); return; }
  glUniformBlockBinding(pr, bi, 0);
  glUseProgram(pr);
  RENDER { glDrawArrays(GL_TRIANGLES, 0, 3); }
  float raw[40 * 8 * 4];
  grab_float(40, 8, 20.0f, raw);
  const float E[5][4] = {{1.5f, 2, 3, 4}, {10, 11, 12, 13}, {22, 23, 24, 25}, {30, 31, 32, 42}, {-1, 0.5f, 1e6f, 0.125f}};
  int bad = 0;
  for (int c = 0; c < 5; c++)
    for (int k = 0; k < 4; k++)
      if (raw[(4 * 40 + c * 8 + 4) * 4 + k] != E[c][k]) {
        if (!bad) fail("std140 column %d component %d = %g, expected %g", c, k, raw[(4 * 40 + c * 8 + 4) * 4 + k], E[c][k]);
        bad++;
      }
  ex_int("bad_values", bad);
  if (bad) C.checks_bad++; else C.checks_ok++;
}

/* Compute shader with shared memory and barrier writing an SSBO (GL 4.3). */
static void sc_compute_ssbo(void) {
  if (!need_gl(43, "GL_ARB_compute_shader") || !glDispatchCompute) return;
  static const char *cs = V430
    "layout(local_size_x=64) in;\nlayout(std430, binding=0) buffer B { uint data[]; };\nshared uint s[64];\nuniform uint u_k;\n"
    "void main(){ uint i=gl_GlobalInvocationID.x, l=gl_LocalInvocationID.x; s[l]=i*i+u_k; barrier(); memoryBarrierShared();\n"
    " uint sum=0u; for(uint j=0u;j<64u;j++) sum+=s[j]; data[i]=s[(l+1u)%64u]^(sum<<1); }\n";
  GLuint pr = prog_make(NULL, NULL, NULL, NULL, NULL, cs, NULL, 0);
  if (!pr) return;
  enum { N = 4096 };
  buf_new(GL_SHADER_STORAGE_BUFFER, N * 4, NULL, GL_DYNAMIC_COPY);
  glBindBufferBase(GL_SHADER_STORAGE_BUFFER, 0, C.objs[OT_BUF][C.nobj[OT_BUF] - 1]);
  glUseProgram(pr);
  glUniform1ui(uloc(pr, "u_k"), 12345u);
  RENDER {
    glDispatchCompute(N / 64, 1, 1);
    glMemoryBarrier(GL_BUFFER_UPDATE_BARRIER_BIT);
  }
  uint32_t got[N];
  glGetBufferSubData(GL_SHADER_STORAGE_BUFFER, 0, sizeof got, got);
  chk("SSBO read-back");
  blob_add(got, sizeof got);
  int bad = 0;
  for (uint32_t g = 0; g < N / 64; g++) {
    uint32_t s[64], sum = 0;
    for (uint32_t l = 0; l < 64; l++) { uint32_t i = g * 64 + l; s[l] = i * i + 12345u; sum += s[l]; }
    for (uint32_t l = 0; l < 64; l++)
      if (got[g * 64 + l] != (s[(l + 1) % 64] ^ (sum << 1))) bad++;
  }
  count_check(bad, "bad_words", "compute SSBO words");
}

/* Compute shader imageStore into an RGBA8 texture, read back through an FBO. */
static void sc_compute_image(void) {
  if (!need_gl(43, "GL_ARB_compute_shader") || !glDispatchCompute || !glBindImageTexture || !glTexStorage2D) return;
  static const char *cs = V430
    "layout(local_size_x=8, local_size_y=8) in;\nlayout(rgba8, binding=0) writeonly uniform image2D img;\n"
    "void main(){ ivec2 p=ivec2(gl_GlobalInvocationID.xy);\n"
    " imageStore(img, p, vec4(float(p.x*4)/255.0, float(p.y*4)/255.0, float((p.x^p.y)&255)/255.0, 1.0)); }\n";
  GLuint pr = prog_make(NULL, NULL, NULL, NULL, NULL, cs, NULL, 0);
  if (!pr) return;
  GLuint t = tex_new(GL_TEXTURE_2D);
  glTexStorage2D(GL_TEXTURE_2D, 1, GL_RGBA8, W, H);
  glBindImageTexture(0, t, 0, GL_FALSE, 0, GL_WRITE_ONLY, GL_RGBA8);
  glUseProgram(pr);
  RENDER {
    glDispatchCompute(W / 8, H / 8, 1);
    glMemoryBarrier(GL_FRAMEBUFFER_BARRIER_BIT | GL_TEXTURE_FETCH_BARRIER_BIT);
  }
  fbo_new();
  glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, t, 0);
  if (!fbo_ok("image texture")) return;
  grab(W, H);
  unsigned char *ref = ref_new(W, H, BGC);
  if (!ref) return;
  for (int y = 0; y < H; y++)
    for (int x = 0; x < W; x++) {
      float e[4];
      colb(e, x * 4, y * 4, (x ^ y) & 255, 255);
      put_px(ref, W, x, y, e);
    }
  ref_compare(ref, 0, "diff");
  free(ref);
}

/* Transform feedback of vertex outputs with rasterizer discard and a primitives-written query. */
static void sc_xfb(void) {
  static const char *vs = V330
    "layout(location=0) in float a;\nout float o_a;\nout vec2 o_b;\n"
    "void main(){ o_a=a*2.0+1.0; o_b=vec2(a*a, a-3.0); gl_Position=vec4(0.0); }\n";
  static const char *const vars[2] = {"o_a", "o_b"};
  if (!fbo_tex(GL_RGBA8, 4, 4, NULL)) return; /* draws need a complete framebuffer even with discard */
  GLuint pr = prog_make(vs, NULL, NULL, NULL, NULL, NULL, vars, 2);
  if (!pr) return;
  enum { N = 64 };
  float in[N];
  for (int i = 0; i < N; i++) in[i] = (float)i * 0.5f - 7.0f;
  mesh(in, N, "1");
  GLuint ob = buf_new(GL_TRANSFORM_FEEDBACK_BUFFER, N * 3 * sizeof(float), NULL, GL_STREAM_READ);
  glBindBufferBase(GL_TRANSFORM_FEEDBACK_BUFFER, 0, ob);
  GLuint q = query_new();
  glUseProgram(pr);
  glEnable(GL_RASTERIZER_DISCARD);
  RENDER {
    glBeginQuery(GL_TRANSFORM_FEEDBACK_PRIMITIVES_WRITTEN, q);
    glBeginTransformFeedback(GL_POINTS);
    glDrawArrays(GL_POINTS, 0, N);
    glEndTransformFeedback();
    glEndQuery(GL_TRANSFORM_FEEDBACK_PRIMITIVES_WRITTEN);
  }
  glDisable(GL_RASTERIZER_DISCARD);
  GLuint written = 0;
  glGetQueryObjectuiv(q, GL_QUERY_RESULT, &written);
  float out[N * 3];
  glGetBufferSubData(GL_TRANSFORM_FEEDBACK_BUFFER, 0, sizeof out, out);
  chk("xfb read-back");
  blob_add(out, sizeof out);
  ex_int("primitives_written", written);
  int bad = written != N;
  for (int i = 0; i < N; i++)
    if (out[i * 3] != in[i] * 2.0f + 1.0f || out[i * 3 + 1] != in[i] * in[i] || out[i * 3 + 2] != in[i] - 3.0f) bad++;
  count_check(bad, "bad_values", "transform feedback values or count");
}

/* Geometry shader expands points into pixel-aligned 6x6 squares. */
static void sc_geometry(void) {
  if (!fbo_tex(GL_RGBA8, W, H, NULL)) return;
  static const char *vs = V330 "layout(location=0) in vec2 a_px;\nvoid main(){ gl_Position=vec4(a_px,0.0,1.0); }\n";
  static const char *gs = V330
    "layout(points) in;\nlayout(triangle_strip, max_vertices=4) out;\nuniform vec2 u_vp;\nout vec4 v_col;\n"
    "void main(){ vec2 c=gl_in[0].gl_Position.xy; v_col=vec4(c/64.0, 1.0-c.x/64.0, 1.0);\n"
    " for(int i=0;i<4;i++){ vec2 p=c+vec2((i&1)!=0?3.0:-3.0,(i&2)!=0?3.0:-3.0); gl_Position=vec4(p/u_vp*2.0-1.0,0.0,1.0); EmitVertex(); }\n"
    " EndPrimitive(); }\n";
  GLuint pr = PROG_GS(vs, gs, FS_VCOL);
  if (!pr) return;
  float pts[16 * 2];
  for (int i = 0; i < 16; i++) { pts[i * 2] = (float)(8 + (i % 4) * 16); pts[i * 2 + 1] = (float)(8 + (i / 4) * 16); }
  mesh(pts, 16, "2");
  glUseProgram(pr);
  glUniform2f(uloc(pr, "u_vp"), (float)W, (float)H);
  RENDER {
    clear_to(BGC);
    glDrawArrays(GL_POINTS, 0, 16);
  }
  grab(W, H);
  unsigned char *ref = ref_new(W, H, BGC);
  if (!ref) return;
  for (int i = 0; i < 16; i++) {
    float cx = pts[i * 2], cy = pts[i * 2 + 1], c[4] = {cx / 64.0f, cy / 64.0f, 1.0f - cx / 64.0f, 1.0f};
    ref_rect(ref, W, (int)cx - 3, (int)cy - 3, (int)cx + 3, (int)cy + 3, c);
  }
  ref_compare(ref, 1, "diff");
  free(ref);
}

/* Tessellated quad patch (GL 4.0) covering a pixel-aligned rectangle. */
static void sc_tessellation(void) {
  if (!need_gl(40, "GL_ARB_tessellation_shader") || !glPatchParameteri) return;
  if (!fbo_tex(GL_RGBA8, W, H, NULL)) return;
  static const char *vs = V400 "layout(location=0) in vec2 a_px;\nout vec2 c_px;\nvoid main(){ c_px=a_px; }\n";
  static const char *tcs = V400
    "layout(vertices=4) out;\nin vec2 c_px[];\nout vec2 e_px[];\n"
    "void main(){ e_px[gl_InvocationID]=c_px[gl_InvocationID];\n"
    " if(gl_InvocationID==0){ gl_TessLevelOuter[0]=4.0; gl_TessLevelOuter[1]=4.0; gl_TessLevelOuter[2]=4.0;\n"
    "  gl_TessLevelOuter[3]=4.0; gl_TessLevelInner[0]=4.0; gl_TessLevelInner[1]=4.0; } }\n";
  static const char *tes = V400
    "layout(quads, equal_spacing, ccw) in;\nin vec2 e_px[];\nout vec4 v_col;\n"
    "void main(){ vec2 a=mix(e_px[0],e_px[1],gl_TessCoord.x), b=mix(e_px[3],e_px[2],gl_TessCoord.x);\n"
    " vec2 p=mix(a,b,gl_TessCoord.y); v_col=vec4(0.2,0.6,1.0,1.0); gl_Position=vec4(p/32.0-1.0,0.0,1.0); }\n";
  static const char *fs = V400 "in vec4 v_col;\nout vec4 o;\nvoid main(){ o=v_col; }\n";
  GLuint pr = prog_make(vs, tcs, tes, NULL, fs, NULL, NULL, 0);
  if (!pr) return;
  static const float P[8] = {8, 12, 56, 12, 56, 52, 8, 52};
  mesh(P, 4, "2");
  glUseProgram(pr);
  glPatchParameteri(GL_PATCH_VERTICES, 4);
  RENDER {
    clear_to(BGC);
    glDrawArrays(GL_PATCHES, 0, 4);
  }
  grab(W, H);
  static const int R[1][4] = {{8, 12, 56, 52}};
  float c[4] = {0.2f, 0.6f, 1.0f, 1.0f};
  expect_rects(R, 1, c, "diff", 1);
}

/* Shadow-map style sampling: depth texture with GL_COMPARE_REF_TO_TEXTURE. */
static void sc_shadow(void) {
  if (!fbo_tex(GL_RGBA8, W, H, NULL)) return;
  static const char *fs = V330
    "uniform sampler2DShadow t;\nin vec2 v_uv;\nout vec4 o;\n"
    "void main(){ float s=texture(t, vec3(v_uv, 0.5)); o=vec4(s, s, s, 1.0); }\n";
  GLuint pr = PROG(VS_FST, fs);
  if (!pr) return;
  vao_new();
  float d[16];
  for (int i = 0; i < 16; i++) d[i] = ((float)i + 0.5f) / 16.0f;
  tex2d(GL_DEPTH_COMPONENT32F, 4, 4, GL_DEPTH_COMPONENT, GL_FLOAT, d, GL_NEAREST, GL_NEAREST);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_COMPARE_MODE, GL_COMPARE_REF_TO_TEXTURE);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_COMPARE_FUNC, GL_LEQUAL);
  glUseProgram(pr);
  glUniform1i(uloc(pr, "t"), 0);
  RENDER {
    clear_to(BGC);
    glDrawArrays(GL_TRIANGLES, 0, 3);
  }
  grab(W, H);
  unsigned char *ref = ref_new(W, H, BGC);
  if (!ref) return;
  for (int y = 0; y < H; y++)
    for (int x = 0; x < W; x++) {
      float s = 0.5f <= d[(y / 16) * 4 + x / 16] ? 1.0f : 0.0f, e[4] = {s, s, s, 1.0f};
      put_px(ref, W, x, y, e);
    }
  ref_compare(ref, 0, "diff");
  free(ref);
}

/* gl_ClipDistance clipping plus back-face culling. */
static void sc_clip_cull(void) {
  if (!fbo_tex(GL_RGBA8, W, H, NULL)) return;
  static const char *vs = V330
    "layout(location=0) in vec2 a_pos;\nlayout(location=1) in vec4 a_col;\nout vec4 v_col;\nuniform float u_clip;\n"
    "void main(){ v_col=a_col; gl_Position=vec4(a_pos,0.0,1.0); gl_ClipDistance[0]=u_clip>0.5?a_pos.x:1.0; }\n";
  GLuint pr = PROG(vs, FS_VCOL);
  if (!pr) return;
  float c[4];
  pal(70, c);
  /* full-screen quad (CCW) then a CW quad over the bottom half that culling must remove */
  static const float Q[12][2] = {{-1, -1}, {1, -1}, {-1, 1}, {-1, 1}, {1, -1}, {1, 1},
                                 {-1, -1}, {-1, 0}, {1, -1}, {1, -1}, {-1, 0}, {1, 0}};
  float v[12 * 6];
  for (int i = 0; i < 12; i++) {
    v[i * 6] = Q[i][0];
    v[i * 6 + 1] = Q[i][1];
    for (int k = 0; k < 4; k++) v[i * 6 + 2 + k] = i < 6 ? c[k] : 1.0f;
  }
  mesh(v, 12, "24");
  glUseProgram(pr);
  glUniform1f(uloc(pr, "u_clip"), 1.0f);
  glEnable(GL_CLIP_DISTANCE0);
  glEnable(GL_CULL_FACE);
  glCullFace(GL_BACK);
  RENDER {
    clear_to(BGC);
    glDrawArrays(GL_TRIANGLES, 0, 12);
  }
  glDisable(GL_CULL_FACE);
  glDisable(GL_CLIP_DISTANCE0);
  grab(W, H);
  static const int R[1][4] = {{32, 0, 64, 64}};
  expect_rects(R, 1, c, "diff", 0);
}

/* Points with gl_PointSize from the shader (GL_PROGRAM_POINT_SIZE). */
static void sc_points(void) {
  if (!fbo_tex(GL_RGBA8, W, H, NULL)) return;
  static const char *vs = V330
    "layout(location=0) in vec2 a_px;\nvoid main(){ gl_PointSize=4.0; gl_Position=vec4(a_px/32.0-1.0,0.0,1.0); }\n";
  GLuint pr = PROG(vs, FS_UCOL);
  if (!pr) return;
  float pts[9 * 2];
  for (int i = 0; i < 9; i++) { pts[i * 2] = (float)(10 + (i % 3) * 20); pts[i * 2 + 1] = (float)(10 + (i / 3) * 20); }
  mesh(pts, 9, "2");
  glUseProgram(pr);
  float c[4];
  pal(71, c);
  glUniform4fv(uloc(pr, "u_col"), 1, c);
  glEnable(GL_PROGRAM_POINT_SIZE);
  RENDER {
    clear_to(BGC);
    glDrawArrays(GL_POINTS, 0, 9);
  }
  glDisable(GL_PROGRAM_POINT_SIZE);
  grab(W, H);
  int R[9][4];
  for (int i = 0; i < 9; i++) {
    int x = (int)pts[i * 2], y = (int)pts[i * 2 + 1];
    R[i][0] = x - 2; R[i][1] = y - 2; R[i][2] = x + 2; R[i][3] = y + 2;
  }
  expect_rects((const int (*)[4])R, 9, c, "diff", 0);
}

/* One-pixel lines: horizontal and vertical lines through pixel centres. */
static void sc_lines(void) {
  if (!fbo_tex(GL_RGBA8, W, H, NULL)) return;
  GLuint pr = PROG(VS_P2, FS_UCOL);
  if (!pr) return;
  const float L[4][2] = {{4.0f, 40.5f}, {60.0f, 40.5f}, {20.5f, 4.0f}, {20.5f, 60.0f}};
  float v[8];
  for (int i = 0; i < 4; i++) { v[i * 2] = ndc(L[i][0], W); v[i * 2 + 1] = ndc(L[i][1], H); }
  mesh(v, 4, "2");
  glUseProgram(pr);
  float c[4];
  pal(72, c);
  glUniform4fv(uloc(pr, "u_col"), 1, c);
  RENDER {
    clear_to(BGC);
    glDrawArrays(GL_LINES, 0, 4);
  }
  grab(W, H);
  int bad = 0, cr = B8(c[0]);
  for (int x = 6; x < 58; x++)
    bad += px_at(x, 40)[0] != cr || (x != 20 && (px_at(x, 39)[0] != 0 || px_at(x, 41)[0] != 0));
  for (int y = 6; y < 58; y++)
    if (y != 40) bad += px_at(20, y)[0] != cr || px_at(19, y)[0] != 0 || px_at(21, y)[0] != 0;
  count_check(bad, "bad_pixels", "line pixels");
}

/* Wireframe: glPolygonMode(GL_LINE) on a rectangle; edges drawn, interior empty. */
static void sc_polygon_line(void) {
  if (!fbo_tex(GL_RGBA8, W, H, NULL)) return;
  GLuint pr = PROG(VS_P2, FS_UCOL);
  if (!pr) return;
  const float x0 = 8.5f, y0 = 8.5f, x1 = 55.5f, y1 = 55.5f;
  float v[12] = {ndc(x0, W), ndc(y0, H), ndc(x1, W), ndc(y0, H), ndc(x0, W), ndc(y1, H),
                 ndc(x0, W), ndc(y1, H), ndc(x1, W), ndc(y0, H), ndc(x1, W), ndc(y1, H)};
  mesh(v, 6, "2");
  glUseProgram(pr);
  float c[4] = {1, 1, 1, 1};
  glUniform4fv(uloc(pr, "u_col"), 1, c);
  glPolygonMode(GL_FRONT_AND_BACK, GL_LINE);
  RENDER {
    clear_to(BGC);
    glDrawArrays(GL_TRIANGLES, 0, 6);
  }
  glPolygonMode(GL_FRONT_AND_BACK, GL_FILL);
  grab(W, H);
  int edge = 0, inside = 0;
  for (int x = 12; x < 52; x++) edge += (px_at(x, 8)[0] == 255) + (px_at(x, 55)[0] == 255);
  for (int y = 12; y < 52; y++) edge += (px_at(8, y)[0] == 255) + (px_at(55, y)[0] == 255);
  for (int y = 14; y < 50; y++)
    for (int x = 14; x < 50; x++)
      if (abs(x + y - 63) > 2) inside += px_at(x, y)[0] != 0; /* skip the shared diagonal edge */
  ex_int("edge_pixels", edge);
  ex_int("filled_interior_pixels", inside);
  if (edge < 150 || inside) {
    fail("wireframe: %d of 160 edge pixels drawn, %d interior pixels filled", edge, inside);
    C.checks_bad++;
  } else {
    C.checks_ok++;
  }
}

/* Layered rendering: geometry shader routes one triangle per layer via gl_Layer. */
static void sc_layered(void) {
  static const char *gs = V330
    "layout(triangles) in;\nlayout(triangle_strip, max_vertices=12) out;\nout vec4 v_col;\n"
    "void main(){ for(int l=0;l<4;l++){ for(int i=0;i<3;i++){ gl_Layer=l;\n"
    "  v_col=vec4(float(l+1)*0.2, 1.0-float(l)*0.25, float(l)*60.0/255.0, 1.0);\n"
    "  gl_Position=gl_in[i].gl_Position; EmitVertex(); } EndPrimitive(); } }\n";
  static const char *vs = V330
    "void main(){ vec2 p=vec2(gl_VertexID==1?3.0:-1.0, gl_VertexID==2?3.0:-1.0); gl_Position=vec4(p,0.0,1.0); }\n";
  GLuint pr = PROG_GS(vs, gs, FS_VCOL);
  if (!pr) return;
  vao_new();
  GLuint t = tex_new(GL_TEXTURE_2D_ARRAY);
  glTexImage3D(GL_TEXTURE_2D_ARRAY, 0, GL_RGBA8, 32, 32, 4, 0, GL_RGBA, GL_UNSIGNED_BYTE, NULL);
  glTexParameteri(GL_TEXTURE_2D_ARRAY, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
  fbo_new();
  glFramebufferTexture(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, t, 0);
  glViewport(0, 0, 32, 32);
  if (!chk("layered setup") || !fbo_ok("layered 2D array")) return;
  glUseProgram(pr);
  RENDER {
    clear_to(BGC);
    glDrawArrays(GL_TRIANGLES, 0, 3);
  }
  GLuint rf = fbo_new();
  int bad = 0;
  for (int l = 0; l < 4; l++) {
    glBindFramebuffer(GL_FRAMEBUFFER, rf);
    glFramebufferTextureLayer(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, t, 0, l);
    grab(32, 32);
    float e[4] = {(float)(l + 1) * 0.2f, 1.0f - (float)l * 0.25f, (float)l * 60.0f / 255.0f, 1.0f};
    for (int y = 0; y < 32; y++)
      for (int x = 0; x < 32; x++) {
        const unsigned char *p = px_at(x, y);
        for (int k = 0; k < 4; k++)
          if (abs(p[k] - B8(e[k])) > 1) { bad++; break; }
      }
  }
  count_check(bad, "bad_pixels", "layered pixels");
}

/* GL_DEPTH_CLAMP keeps a rectangle beyond the far plane instead of clipping it. */
static void sc_depth_clamp(void) {
  if (!fbo_tex(GL_RGBA8, W, H, NULL)) return;
  fbo_depth(GL_DEPTH_COMPONENT32F, W, H, 0);
  if (!fbo_ok("depth")) return;
  Rect R;
  if (!rect_init(&R, W, H)) return;
  rect_use(&R);
  float c[4];
  pal(73, c);
  RENDER {
    glClearColor(BGC[0], BGC[1], BGC[2], BGC[3]);
    glClearDepth(1.0);
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
    glEnable(GL_DEPTH_TEST);
    glDepthFunc(GL_LEQUAL);
    glEnable(GL_DEPTH_CLAMP);
    glUniform1f(R.z, 1.5f);
    rect_draw(&R, 16, 16, 48, 48, c[0], c[1], c[2], c[3]);
    glDisable(GL_DEPTH_CLAMP);
    glDisable(GL_DEPTH_TEST);
  }
  grab(W, H);
  static const int Rr[1][4] = {{16, 16, 48, 48}};
  expect_rects(Rr, 1, c, "diff", 0);
}

/* Occlusion queries, timer query, fence sync and (GL 4.4) query results written to a buffer. */
static void sc_queries_sync(void) {
  if (!fbo_tex(GL_RGBA8, W, H, NULL)) return;
  Rect R;
  if (!rect_init(&R, W, H)) return;
  rect_use(&R);
  GLuint qs = query_new(), qa = query_new(), qt = query_new();
  RENDER {
    clear_to(BGC);
    glBeginQuery(GL_TIME_ELAPSED, qt);
    glBeginQuery(GL_SAMPLES_PASSED, qs);
    rect_draw(&R, 10, 10, 30, 50, 1, 1, 1, 1);
    glEndQuery(GL_SAMPLES_PASSED);
    glBeginQuery(GL_ANY_SAMPLES_PASSED, qa);
    rect_draw(&R, 100, 100, 120, 120, 1, 1, 1, 1);
    glEndQuery(GL_ANY_SAMPLES_PASSED);
    glEndQuery(GL_TIME_ELAPSED);
  }
  GLsync fence = glFenceSync(GL_SYNC_GPU_COMMANDS_COMPLETE, 0);
  GLenum w = glClientWaitSync(fence, GL_SYNC_FLUSH_COMMANDS_BIT, 2000000000ull);
  glDeleteSync(fence);
  GLuint samples = 0, any = 9;
  GLuint64 ns = 0;
  glGetQueryObjectuiv(qs, GL_QUERY_RESULT, &samples);
  glGetQueryObjectuiv(qa, GL_QUERY_RESULT, &any);
  glGetQueryObjectui64v(qt, GL_QUERY_RESULT, &ns);
  chk("query results");
  ex_int("samples_passed", samples);
  ex_int("any_samples_offscreen", any);
  ex_int("time_elapsed_ns", (long long)ns);
  ex_str("fence", w == GL_ALREADY_SIGNALED ? "already-signaled" : w == GL_CONDITION_SATISFIED ? "satisfied"
                  : w == GL_TIMEOUT_EXPIRED ? "timeout" : "failed");
  int bad = (samples != 800) + (any != 0) + (w != GL_ALREADY_SIGNALED && w != GL_CONDITION_SATISFIED) + (ns == 0);
  if (C.glver >= 44 || has_ext("GL_ARB_query_buffer_object")) {
    GLuint qb = buf_new(GL_QUERY_BUFFER, 16, NULL, GL_DYNAMIC_READ);
    glBindBuffer(GL_QUERY_BUFFER, qb);
    glGetQueryObjectuiv(qs, GL_QUERY_RESULT, (GLuint *)0);
    glMemoryBarrier(GL_QUERY_BUFFER_BARRIER_BIT);
    GLuint fromb = 0;
    glGetBufferSubData(GL_QUERY_BUFFER, 0, 4, &fromb);
    glBindBuffer(GL_QUERY_BUFFER, 0);
    chk("query buffer object");
    ex_int("samples_via_query_buffer", fromb);
    bad += fromb != 800;
  }
  count_check(bad, "bad_results", "query or fence results");
}

/* Copies: glCopyTexSubImage2D, scaled glBlitFramebuffer, glCopyBufferSubData, PBO pack/unpack,
 * and (GL 4.3) glClearBufferSubData and glCopyImageSubData. */
static void sc_copies(void) {
  GLuint ta = 0, tb = 0;
  GLuint fa = fbo_tex(GL_RGBA8, 32, 32, &ta);
  if (!fa) return;
  Rect R;
  if (!rect_init(&R, 32, 32)) return;
  rect_use(&R);
  float c1[4], c2[4];
  pal(80, c1);
  pal(81, c2);
  RENDER {
    clear_to(BGC);
    rect_draw(&R, 0, 0, 16, 32, c1[0], c1[1], c1[2], c1[3]);
    rect_draw(&R, 16, 0, 32, 16, c2[0], c2[1], c2[2], c2[3]);
  }
  unsigned char *ref = malloc(32 * 32 * 4);
  if (!ref) return;
  for (int y = 0; y < 32; y++)
    for (int x = 0; x < 32; x++) put_px(ref, 32, x, y, x < 16 ? c1 : y < 16 ? c2 : BGC);
  int bad = 0;
  /* 1: glCopyTexSubImage2D into a second texture */
  tex2d(GL_RGBA8, 32, 32, GL_RGBA, GL_UNSIGNED_BYTE, NULL, GL_NEAREST, GL_NEAREST);
  tb = C.objs[OT_TEX][C.nobj[OT_TEX] - 1];
  glCopyTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, 0, 0, 32, 32);
  GLuint fb = fbo_new();
  glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, tb, 0);
  grab(32, 32);
  bad += ref_compare(ref, 0, "diff_copytexsubimage") != 0;
  /* 2: scaled blit 32x32 -> 64x64 NEAREST */
  GLuint fc = fbo_tex(GL_RGBA8, 64, 64, NULL);
  if (!fc) { free(ref); return; }
  glBindFramebuffer(GL_READ_FRAMEBUFFER, fa);
  glBindFramebuffer(GL_DRAW_FRAMEBUFFER, fc);
  glBlitFramebuffer(0, 0, 32, 32, 0, 0, 64, 64, GL_COLOR_BUFFER_BIT, GL_NEAREST);
  glBindFramebuffer(GL_FRAMEBUFFER, fc);
  grab(64, 64);
  unsigned char *ref2 = malloc(64 * 64 * 4);
  if (!ref2) { free(ref); return; }
  for (int y = 0; y < 64; y++)
    for (int x = 0; x < 64; x++) memcpy(ref2 + (y * 64 + x) * 4, ref + ((y / 2) * 32 + x / 2) * 4, 4);
  bad += ref_compare(ref2, 0, "diff_blit_scaled") != 0;
  free(ref2);
  /* 3: PBO pack read-back must equal a direct read-back */
  glBindFramebuffer(GL_FRAMEBUFFER, fa);
  buf_new(GL_PIXEL_PACK_BUFFER, 32 * 32 * 4, NULL, GL_STREAM_READ);
  glReadPixels(0, 0, 32, 32, GL_RGBA, GL_UNSIGNED_BYTE, (void *)0);
  unsigned char pk[32 * 32 * 4];
  glGetBufferSubData(GL_PIXEL_PACK_BUFFER, 0, sizeof pk, pk);
  glBindBuffer(GL_PIXEL_PACK_BUFFER, 0);
  chk("PBO pack");
  int pbad = memcmp(pk, ref, sizeof pk) != 0;
  ex_bool("pbo_pack_ok", !pbad);
  if (pbad) fail("PBO pack: glReadPixels into a pixel pack buffer differs from the CPU reference");
  int vbad = pbad; /* value checks (PBO pack, buffer copy, buffer clear); the image compares count themselves */
  bad += pbad;
  /* 4: PBO unpack into a texture, sampled back through an FBO */
  buf_new(GL_PIXEL_UNPACK_BUFFER, sizeof pk, ref, GL_STREAM_DRAW);
  GLuint tu = tex2d(GL_RGBA8, 32, 32, GL_RGBA, GL_UNSIGNED_BYTE, (void *)0, GL_NEAREST, GL_NEAREST);
  glBindBuffer(GL_PIXEL_UNPACK_BUFFER, 0);
  fbo_new();
  glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, tu, 0);
  grab(32, 32);
  bad += ref_compare(ref, 0, "diff_pbo_unpack") != 0;
  /* 5: buffer copy and (4.3) buffer clear */
  uint32_t src[256], got[256];
  for (int i = 0; i < 256; i++) src[i] = 0x9E3779B9u * (uint32_t)(i + 1);
  GLuint b1 = buf_new(GL_COPY_READ_BUFFER, sizeof src, src, GL_STATIC_DRAW);
  GLuint b2 = buf_new(GL_COPY_WRITE_BUFFER, sizeof src, NULL, GL_STATIC_DRAW);
  glBindBuffer(GL_COPY_READ_BUFFER, b1);
  glBindBuffer(GL_COPY_WRITE_BUFFER, b2);
  glCopyBufferSubData(GL_COPY_READ_BUFFER, GL_COPY_WRITE_BUFFER, 0, 0, sizeof src);
  glGetBufferSubData(GL_COPY_WRITE_BUFFER, 0, sizeof got, got);
  int cb = memcmp(got, src, sizeof src) != 0;
  ex_bool("copy_buffer_ok", !cb);
  if (cb) fail("glCopyBufferSubData: destination differs from the source");
  vbad += cb;
  bad += cb;
  if (C.glver >= 43 && glClearBufferSubData) {
    uint32_t pat = 0xA5C3E10Fu;
    glClearBufferSubData(GL_COPY_WRITE_BUFFER, GL_R32UI, 256, 512, GL_RED_INTEGER, GL_UNSIGNED_INT, &pat);
    glGetBufferSubData(GL_COPY_WRITE_BUFFER, 0, sizeof got, got);
    int clb = 0;
    for (int i = 0; i < 256; i++) clb += got[i] != ((i >= 64 && i < 192) ? pat : src[i]);
    ex_int("clear_buffer_bad_words", clb);
    if (clb) fail("glClearBufferSubData: %d of 256 words wrong", clb);
    vbad += clb != 0;
    bad += clb != 0;
  }
  if (C.glver >= 43 && glCopyImageSubData) {
    GLuint td = tex2d(GL_RGBA8, 32, 32, GL_RGBA, GL_UNSIGNED_BYTE, NULL, GL_NEAREST, GL_NEAREST);
    glCopyImageSubData(ta, GL_TEXTURE_2D, 0, 0, 0, 0, td, GL_TEXTURE_2D, 0, 0, 0, 0, 32, 32, 1);
    fbo_new();
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, td, 0);
    grab(32, 32);
    bad += ref_compare(ref, 0, "diff_copy_image") != 0;
  }
  chk("copies");
  (void)fb;
  (void)bad;
  free(ref);
  /* Before 09:09 on 2026-12-21 this line was `if (!bad) C.checks_ok++;`: a failed value check was counted
   * nowhere and the scene still passed (native GL: clear_buffer_bad_words 128, status pass). */
  if (vbad) C.checks_bad++; else C.checks_ok++;
}

/* Persistent coherent mapped vertex buffer (GL 4.4) drawn with glMultiDrawArraysIndirect (GL 4.3). */
static void sc_persistent_mdi(void) {
  if (!need_gl(44, "GL_ARB_buffer_storage") || !glBufferStorage || !glMultiDrawArraysIndirect) return;
  if (C.glver < 43) { skip("glMultiDrawArraysIndirect needs GL 4.3"); return; }
  if (!fbo_tex(GL_RGBA8, W, H, NULL)) return;
  GLuint pr = PROG(VS_P2C4, FS_VCOL);
  if (!pr) return;
  vao_new();
  GLuint vb = 0;
  glGenBuffers(1, &vb);
  track(OT_BUF, vb);
  glBindBuffer(GL_ARRAY_BUFFER, vb);
  const GLbitfield fl = GL_MAP_WRITE_BIT | GL_MAP_PERSISTENT_BIT | GL_MAP_COHERENT_BIT;
  glBufferStorage(GL_ARRAY_BUFFER, 18 * 6 * sizeof(float), NULL, fl);
  float *m = glMapBufferRange(GL_ARRAY_BUFFER, 0, 18 * 6 * sizeof(float), fl);
  if (!m) { fail("persistent mapping failed"); chk("map"); return; }
  glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 6 * sizeof(float), NULL);
  glVertexAttribPointer(1, 4, GL_FLOAT, GL_FALSE, 6 * sizeof(float), (void *)(2 * sizeof(float)));
  glEnableVertexAttribArray(0);
  glEnableVertexAttribArray(1);
  static const int RR[3][4] = {{4, 4, 20, 60}, {24, 4, 40, 60}, {44, 4, 60, 60}};
  float cols[3][4];
  for (int r = 0; r < 3; r++) {
    pal(90 + r, cols[r]);
    static const int cx[6] = {0, 1, 0, 0, 1, 1}, cy[6] = {0, 0, 1, 1, 0, 1};
    for (int k = 0; k < 6; k++) {
      float *p = m + (r * 6 + k) * 6;
      p[0] = ndc((float)(cx[k] ? RR[r][2] : RR[r][0]), W);
      p[1] = ndc((float)(cy[k] ? RR[r][3] : RR[r][1]), H);
      memcpy(p + 2, cols[r], 4 * sizeof(float));
    }
  }
  const GLuint cmds[3][4] = {{6, 1, 0, 0}, {6, 1, 6, 0}, {6, 1, 12, 0}};
  buf_new(GL_DRAW_INDIRECT_BUFFER, sizeof cmds, cmds, GL_STATIC_DRAW);
  glUseProgram(pr);
  RENDER {
    clear_to(BGC);
    glMultiDrawArraysIndirect(GL_TRIANGLES, NULL, 3, 0);
  }
  grab(W, H);
  unsigned char *ref = ref_new(W, H, BGC);
  if (!ref) return;
  for (int r = 0; r < 3; r++) ref_rect(ref, W, RR[r][0], RR[r][1], RR[r][2], RR[r][3], cols[r]);
  ref_compare(ref, 0, "diff");
  free(ref);
  glBindBuffer(GL_ARRAY_BUFFER, vb);
  glUnmapBuffer(GL_ARRAY_BUFFER);
}

/* Cube map, 3D and 2D-array textures sampled in one pass (one column each). */
static void sc_tex_targets(void) {
  if (!fbo_tex(GL_RGBA8, 48, 16, NULL)) return;
  static const char *fs = V330
    "uniform samplerCube tc;\nuniform sampler3D t3;\nuniform sampler2DArray ta;\nout vec4 o;\n"
    "void main(){ ivec2 p=ivec2(gl_FragCoord.xy); int c=p.x/16, r=(p.x%16)/4 + 4*(p.y/4);\n"
    " if(c==0){ vec3 d[6]=vec3[6](vec3(1,0,0),vec3(-1,0,0),vec3(0,1,0),vec3(0,-1,0),vec3(0,0,1),vec3(0,0,-1));\n"
    "  o = r<6 ? texture(tc, d[r]) : vec4(0,0,0,1); }\n"
    " else if(c==1) o=texelFetch(t3, ivec3(r%4, 0, r/4), 0);\n"
    " else o=texelFetch(ta, ivec3(0, 0, r%4), 0); }\n";
  GLuint pr = PROG(VS_FST, fs);
  if (!pr) return;
  vao_new();
  unsigned char face[6][4], vol[4 * 1 * 4][4], lay[4][4];
  float c[4];
  glActiveTexture(GL_TEXTURE0);
  tex_new(GL_TEXTURE_CUBE_MAP);
  for (int f = 0; f < 6; f++) {
    pal(100 + f, c);
    for (int k = 0; k < 4; k++) face[f][k] = (unsigned char)B8(c[k]);
    glTexImage2D(GL_TEXTURE_CUBE_MAP_POSITIVE_X + (GLenum)f, 0, GL_RGBA8, 1, 1, 0, GL_RGBA, GL_UNSIGNED_BYTE, face[f]);
  }
  glTexParameteri(GL_TEXTURE_CUBE_MAP, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
  glTexParameteri(GL_TEXTURE_CUBE_MAP, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
  glActiveTexture(GL_TEXTURE1);
  tex_new(GL_TEXTURE_3D);
  for (int i = 0; i < 16; i++) {
    pal(110 + i, c);
    for (int k = 0; k < 4; k++) vol[i][k] = (unsigned char)B8(c[k]);
  }
  glTexImage3D(GL_TEXTURE_3D, 0, GL_RGBA8, 4, 1, 4, 0, GL_RGBA, GL_UNSIGNED_BYTE, vol);
  glTexParameteri(GL_TEXTURE_3D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
  glActiveTexture(GL_TEXTURE2);
  tex_new(GL_TEXTURE_2D_ARRAY);
  for (int i = 0; i < 4; i++) {
    pal(130 + i, c);
    for (int k = 0; k < 4; k++) lay[i][k] = (unsigned char)B8(c[k]);
  }
  glTexImage3D(GL_TEXTURE_2D_ARRAY, 0, GL_RGBA8, 1, 1, 4, 0, GL_RGBA, GL_UNSIGNED_BYTE, lay);
  glTexParameteri(GL_TEXTURE_2D_ARRAY, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
  glActiveTexture(GL_TEXTURE0);
  glUseProgram(pr);
  glUniform1i(uloc(pr, "tc"), 0);
  glUniform1i(uloc(pr, "t3"), 1);
  glUniform1i(uloc(pr, "ta"), 2);
  RENDER { glDrawArrays(GL_TRIANGLES, 0, 3); }
  grab(48, 16);
  unsigned char *ref = malloc(48 * 16 * 4);
  if (!ref) return;
  for (int y = 0; y < 16; y++)
    for (int x = 0; x < 48; x++) {
      int col = x / 16, r = (x % 16) / 4 + 4 * (y / 4);
      const unsigned char *e = col == 0 ? (r < 6 ? face[r] : (const unsigned char *)"\0\0\0\xff")
                               : col == 1 ? vol[r] : lay[r % 4];
      memcpy(ref + (y * 48 + x) * 4, e, 4);
    }
  ref_compare(ref, 0, "diff");
  free(ref);
}

/* Compressed textures: RGTC1 (core) and DXT1 (EXT_texture_compression_s3tc), against CPU decoders. */
static void sc_compressed(void) {
  if (!fbo_tex(GL_RGBA8, 8, 4, NULL)) return;
  static const char *fs = V330
    "uniform sampler2D t0, t1;\nout vec4 o;\n"
    "void main(){ ivec2 p=ivec2(gl_FragCoord.xy); o = p.x<4 ? vec4(texelFetch(t0,p,0).r,0.0,0.0,1.0)\n"
    " : texelFetch(t1, ivec2(p.x-4,p.y), 0); }\n";
  GLuint pr = PROG(VS_FST, fs);
  if (!pr) return;
  vao_new();
  /* RGTC1 block: r0=200 > r1=40 -> 8-value mode; 3-bit indices 0..7 repeated */
  unsigned char rg[8] = {200, 40, 0, 0, 0, 0, 0, 0};
  uint64_t bits = 0;
  for (int i = 0; i < 16; i++) bits |= (uint64_t)(i % 8) << (3 * i);
  for (int i = 0; i < 6; i++) rg[2 + i] = (unsigned char)(bits >> (8 * i));
  glActiveTexture(GL_TEXTURE0);
  tex_new(GL_TEXTURE_2D);
  glCompressedTexImage2D(GL_TEXTURE_2D, 0, GL_COMPRESSED_RED_RGTC1, 4, 4, 0, 8, rg);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
  int s3tc = has_ext("GL_EXT_texture_compression_s3tc");
  ex_bool("s3tc", s3tc);
  /* DXT1 block: c0=0xF800 (red) > c1=0x001F (blue) -> 4-colour mode; index = column */
  unsigned char dx[8] = {0x00, 0xF8, 0x1F, 0x00, 0, 0, 0, 0};
  for (int y = 0; y < 4; y++) dx[4 + y] = (unsigned char)(0 | 1 << 2 | 2 << 4 | 3 << 6);
  glActiveTexture(GL_TEXTURE1);
  tex_new(GL_TEXTURE_2D);
  if (s3tc) glCompressedTexImage2D(GL_TEXTURE_2D, 0, GL_COMPRESSED_RGB_S3TC_DXT1_EXT, 4, 4, 0, 8, dx);
  else glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, 4, 4, 0, GL_RGBA, GL_UNSIGNED_BYTE, NULL);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
  glActiveTexture(GL_TEXTURE0);
  glUseProgram(pr);
  glUniform1i(uloc(pr, "t0"), 0);
  glUniform1i(uloc(pr, "t1"), 1);
  chk("compressed upload");
  RENDER { glDrawArrays(GL_TRIANGLES, 0, 3); }
  grab(8, 4);
  int bad = 0;
  for (int y = 0; y < 4; y++)
    for (int x = 0; x < 4; x++) {
      int idx = (y * 4 + x) % 8, r0 = 200, r1 = 40;
      int e = idx == 0 ? r0 : idx == 1 ? r1 : ((8 - idx) * r0 + (idx - 1) * r1 + 3) / 7;
      bad += abs(px_at(x, y)[0] - e) > 1;
    }
  ex_int("bad_rgtc1", bad);
  int badd = 0;
  if (s3tc) {
    static const int ER[4] = {255, 0, 170, 85}, EB[4] = {0, 255, 85, 170};
    for (int y = 0; y < 4; y++)
      for (int x = 0; x < 4; x++) {
        const unsigned char *p = px_at(4 + x, y);
        badd += abs(p[0] - ER[x]) > 2 || p[1] > 2 || abs(p[2] - EB[x]) > 2 || p[3] != 255;
      }
    ex_int("bad_dxt1", badd);
  }
  count_check(bad + badd, "bad_texels", "compressed texels");
}

/* @@SCENES-END@@ */

/* ------------------------------------------------------------------------ */
/* Scene table                                                               */
/* ------------------------------------------------------------------------ */

static const SceneDef SCENES[] = {
  {"clear_scissor", sc_clear_scissor, "glClear/glClearBuffer with scissor rectangles and a colour mask"},
  {"tri_smooth", sc_tri_smooth, "smooth-shaded overlapping triangles vs CPU barycentric interpolation"},
  {"varyings_8", sc_varyings_8, "8 vec4 varyings (32 components)"},
  {"varyings_16", sc_varyings_16, "16 vec4 varyings (64 components)"},
  {"varyings_24", sc_varyings_24, "24 vec4 varyings (96 components)"},
  {"interp_mix", sc_interp_mix, "smooth+flat+noperspective+centroid in one draw, both provoking-vertex conventions"},
  {"indexed_restart", sc_indexed_restart, "indexed strips with primitive restart (index and fixed index)"},
  {"instanced", sc_instanced, "instanced draw with a divisor-1 attribute and gl_InstanceID"},
  {"tex_sample", sc_tex_sample, "RGBA8 texture: nearest, bilinear, repeat, mirrored repeat, texelFetch"},
  {"tex_mipmap", sc_tex_mipmap, "glGenerateMipmap chain (levels 1, 2, 4) and uploaded levels via textureLod"},
  {"srgb", sc_srgb, "sRGB texture decode, GL_FRAMEBUFFER_SRGB encode, sRGB target with encoding off"},
  {"rt_formats", sc_rt_formats, "10 render-target formats read back as float; RGBA16F additive accumulation"},
  {"mrt", sc_mrt, "4 render targets (RGBA8, RGBA16F, R32UI, RG32F) in one pass"},
  {"blend", sc_blend, "8 blend equations/factors including min/max, subtract and constant colour"},
  {"dual_source", sc_dual_source, "dual-source blending with SRC1_COLOR"},
  {"depth", sc_depth, "depth test with D16, D24, D24S8, D32F, D32FS8 and depth read-back"},
  {"stencil", sc_stencil, "stencil INCR overlap counting, EQUAL-masked passes, stencil read-back"},
  {"stencil_export", sc_stencil_export, "fragment shader writes stencil (ARB_shader_stencil_export)"},
  {"msaa", sc_msaa, "2x, 4x, 8x multisampled colour resolved with glBlitFramebuffer"},
  {"ubo_std140", sc_ubo_std140, "std140 uniform block (vec3, mat4, float[3], ivec2 padding)"},
  {"compute_ssbo", sc_compute_ssbo, "compute shader with shared memory + barrier writing an SSBO (GL 4.3)"},
  {"compute_image", sc_compute_image, "compute shader imageStore into an RGBA8 texture (GL 4.3)"},
  {"xfb", sc_xfb, "transform feedback with rasterizer discard and primitives-written query"},
  {"geometry", sc_geometry, "geometry shader expanding points into squares"},
  {"tessellation", sc_tessellation, "tessellated quad patch (GL 4.0)"},
  {"shadow", sc_shadow, "depth texture with GL_COMPARE_REF_TO_TEXTURE (shadow-map sampling)"},
  {"clip_cull", sc_clip_cull, "gl_ClipDistance plus back-face culling"},
  {"points", sc_points, "points sized by gl_PointSize (GL_PROGRAM_POINT_SIZE)"},
  {"lines", sc_lines, "one-pixel horizontal and vertical lines"},
  {"polygon_line", sc_polygon_line, "wireframe via glPolygonMode(GL_LINE)"},
  {"layered", sc_layered, "layered rendering into a 2D array via gl_Layer"},
  {"depth_clamp", sc_depth_clamp, "GL_DEPTH_CLAMP keeps geometry beyond the far plane"},
  {"queries_sync", sc_queries_sync, "occlusion/any-samples/timer queries, fence, query buffer object (4.4)"},
  {"copies", sc_copies, "CopyTexSubImage, scaled blit, PBO pack/unpack, CopyBufferSubData, ClearBufferSubData, CopyImageSubData"},
  {"persistent_mdi", sc_persistent_mdi, "persistent coherent mapped VBO + glMultiDrawArraysIndirect (GL 4.4)"},
  {"tex_targets", sc_tex_targets, "cube map, 3D and 2D-array textures"},
  {"compressed", sc_compressed, "RGTC1 and DXT1 compressed textures against CPU decoders"},
  /* @@TABLE-END@@ */
};
#define NSCENES ((int)(sizeof SCENES / sizeof SCENES[0]))

/* ------------------------------------------------------------------------ */
/* Loader, debug output, EGL, scene runner, isolation, main                  */
/* ------------------------------------------------------------------------ */

static FILE *g_out;
static int g_out_fd = 1;

static int load_gl(void) {
  int missing = 0;
#define GL_LOAD_REQ(type, name) \
  name = (type)eglGetProcAddress(#name); \
  if (!name) { fprintf(stderr, "glmatrix: missing %s\n", #name); missing++; }
#define GL_LOAD_OPT(type, name) name = (type)eglGetProcAddress(#name);
  GL_FUNCS_REQ(GL_LOAD_REQ)
  GL_FUNCS_OPT(GL_LOAD_OPT)
#undef GL_LOAD_REQ
#undef GL_LOAD_OPT
  return missing == 0;
}

static void APIENTRY dbg_cb(GLenum source, GLenum type, GLuint id, GLenum severity, GLsizei length, const GLchar *msg,
                            const void *user) {
  (void)source; (void)length; (void)user;
  if (severity == GL_DEBUG_SEVERITY_NOTIFICATION) return;
  while (atomic_flag_test_and_set(&g_dbg_lock)) {}
  g_dbg_total++;
  if (g_ndbg < MAX_DBG)
    snprintf(g_dbg[g_ndbg++], sizeof g_dbg[0], "%s#%u: %s",
             type == GL_DEBUG_TYPE_ERROR ? "error" : type == GL_DEBUG_TYPE_PERFORMANCE ? "perf"
             : type == GL_DEBUG_TYPE_UNDEFINED_BEHAVIOR ? "undefined" : "other", id, msg ? msg : "");
  atomic_flag_clear(&g_dbg_lock);
}

static void on_alarm(int sig) {
  (void)sig;
  if (g_timeout_len > 0) {
    ssize_t r = write(g_out_fd, g_timeout_line, (size_t)g_timeout_len);
    (void)r;
  }
  _exit(124);
}

static int g_want_gl = 46;

static int egl_init(void) {
  PFNEGLGETPLATFORMDISPLAYEXTPROC gpd = (PFNEGLGETPLATFORMDISPLAYEXTPROC)eglGetProcAddress("eglGetPlatformDisplayEXT");
  if (gpd) g_dpy = gpd(EGL_PLATFORM_SURFACELESS_MESA, EGL_DEFAULT_DISPLAY, NULL);
  if (g_dpy == EGL_NO_DISPLAY) { fprintf(stderr, "glmatrix: no surfaceless EGL display\n"); return 0; }
  EGLint maj = 0, min = 0;
  if (!eglInitialize(g_dpy, &maj, &min)) {
    fprintf(stderr, "glmatrix: eglInitialize failed (0x%x)\n", eglGetError());
    return 0;
  }
  snprintf(C.egl_version, sizeof C.egl_version, "%d.%d", maj, min);
  const char *ev = eglQueryString(g_dpy, EGL_VENDOR);
  snprintf(C.egl_vendor, sizeof C.egl_vendor, "%s", ev ? ev : "?");
  if (!eglBindAPI(EGL_OPENGL_API)) { fprintf(stderr, "glmatrix: no desktop OpenGL API\n"); return 0; }
  static const int vers[] = {46, 45, 44, 43, 42, 41, 40, 33};
  for (size_t i = 0; i < sizeof vers / sizeof vers[0] && g_ctx == EGL_NO_CONTEXT; i++) {
    if (vers[i] > g_want_gl) continue;
    EGLint attr[] = {EGL_CONTEXT_MAJOR_VERSION, vers[i] / 10, EGL_CONTEXT_MINOR_VERSION, vers[i] % 10,
                     EGL_CONTEXT_OPENGL_PROFILE_MASK, EGL_CONTEXT_OPENGL_CORE_PROFILE_BIT,
                     EGL_CONTEXT_OPENGL_DEBUG, C.debug_ctx ? EGL_TRUE : EGL_FALSE, EGL_NONE};
    g_ctx = eglCreateContext(g_dpy, EGL_NO_CONFIG_KHR, EGL_NO_CONTEXT, attr);
  }
  if (g_ctx == EGL_NO_CONTEXT) { fprintf(stderr, "glmatrix: no core context 3.3+ (0x%x)\n", eglGetError()); return 0; }
  if (!eglMakeCurrent(g_dpy, EGL_NO_SURFACE, EGL_NO_SURFACE, g_ctx)) {
    fprintf(stderr, "glmatrix: eglMakeCurrent failed (0x%x)\n", eglGetError());
    return 0;
  }
  if (!load_gl()) return 0;
  GLint a = 0, b = 0;
  glGetIntegerv(GL_MAJOR_VERSION, &a);
  glGetIntegerv(GL_MINOR_VERSION, &b);
  C.glver = a * 10 + b;
  const char *s;
  s = (const char *)glGetString(GL_RENDERER); snprintf(C.renderer, sizeof C.renderer, "%s", s ? s : "?");
  s = (const char *)glGetString(GL_VENDOR); snprintf(C.vendor, sizeof C.vendor, "%s", s ? s : "?");
  s = (const char *)glGetString(GL_VERSION); snprintf(C.version, sizeof C.version, "%s", s ? s : "?");
  s = (const char *)glGetString(GL_SHADING_LANGUAGE_VERSION); snprintf(C.glsl, sizeof C.glsl, "%s", s ? s : "?");
  if (C.require_renderer && !strstr(C.renderer, C.require_renderer)) {
    fprintf(stderr, "glmatrix: renderer \"%s\" does not contain \"%s\"\n", C.renderer, C.require_renderer);
    return 0;
  }
  if ((C.glver >= 43 || has_ext("GL_KHR_debug")) && glDebugMessageCallback) {
    glEnable(GL_DEBUG_OUTPUT);
    glEnable(GL_DEBUG_OUTPUT_SYNCHRONOUS);
    glDebugMessageCallback(dbg_cb, NULL);
    C.has_debug = 1;
  }
  drain_errors_silently();
  return 1;
}

static void print_info(void) {
  Str o = {0};
  s_printf(&o, "{\"glmatrix\":\"%s\",\"renderer\":", GLMATRIX_VERSION);
  s_json(&o, C.renderer);
  s_puts(&o, ",\"vendor\":"); s_json(&o, C.vendor);
  s_puts(&o, ",\"version\":"); s_json(&o, C.version);
  s_puts(&o, ",\"glsl\":"); s_json(&o, C.glsl);
  s_puts(&o, ",\"egl_vendor\":"); s_json(&o, C.egl_vendor);
  s_puts(&o, ",\"egl_version\":"); s_json(&o, C.egl_version);
  s_printf(&o, ",\"gl\":%d,\"extensions\":%d,\"max_samples\":%d,\"max_vertex_output_components\":%d"
               ",\"max_draw_buffers\":%d,\"max_texture_size\":%d,\"debug_output\":%s",
           C.glver, geti(GL_NUM_EXTENSIONS), geti(GL_MAX_SAMPLES), geti(GL_MAX_VERTEX_OUTPUT_COMPONENTS),
           geti(GL_MAX_DRAW_BUFFERS), geti(GL_MAX_TEXTURE_SIZE), C.has_debug ? "true" : "false");
  static const char *exts[] = {"GL_EXT_texture_compression_s3tc", "GL_ARB_shader_stencil_export",
                               "GL_ARB_buffer_storage", "GL_ARB_compute_shader", "GL_ARB_query_buffer_object",
                               "GL_EXT_texture_filter_anisotropic", "GL_ARB_gpu_shader5", "GL_KHR_debug"};
  s_puts(&o, ",\"has\":{");
  for (size_t i = 0; i < sizeof exts / sizeof exts[0]; i++)
    s_printf(&o, "%s\"%s\":%s", i ? "," : "", exts[i], has_ext(exts[i]) ? "true" : "false");
  s_puts(&o, "}}\n");
  drain_errors_silently();
  fwrite(o.p, 1, o.n, g_out);
  fflush(g_out);
  s_free(&o);
}

static void reset_state(void) {
  glBindFramebuffer(GL_FRAMEBUFFER, 0);
  glBindVertexArray(0);
  glUseProgram(0);
  static const GLenum caps[] = {GL_BLEND, GL_DEPTH_TEST, GL_STENCIL_TEST, GL_SCISSOR_TEST, GL_CULL_FACE,
                                GL_PRIMITIVE_RESTART, GL_RASTERIZER_DISCARD, GL_FRAMEBUFFER_SRGB,
                                GL_PROGRAM_POINT_SIZE, GL_DEPTH_CLAMP, GL_CLIP_DISTANCE0, GL_POLYGON_OFFSET_FILL,
                                GL_SAMPLE_ALPHA_TO_COVERAGE, GL_COLOR_LOGIC_OP};
  for (size_t i = 0; i < sizeof caps / sizeof caps[0]; i++) glDisable(caps[i]);
  if (C.glver >= 43) glDisable(GL_PRIMITIVE_RESTART_FIXED_INDEX);
  glEnable(GL_MULTISAMPLE);
  glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
  glDepthMask(GL_TRUE);
  glStencilMask(0xFF);
  glDepthFunc(GL_LESS);
  glBlendEquation(GL_FUNC_ADD);
  glBlendFunc(GL_ONE, GL_ZERO);
  glPolygonMode(GL_FRONT_AND_BACK, GL_FILL);
  glProvokingVertex(GL_LAST_VERTEX_CONVENTION);
  glPixelStorei(GL_PACK_ALIGNMENT, 1);
  glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
  glActiveTexture(GL_TEXTURE0);
  drain_errors_silently();
}

static void write_pam(const char *name) {
  char path[1024];
  snprintf(path, sizeof path, "%s/%s.pam", C.dump_dir, name);
  FILE *f = fopen(path, "wb");
  if (!f) return;
  fprintf(f, "P7\nWIDTH %d\nHEIGHT %d\nDEPTH 4\nMAXVAL 255\nTUPLTYPE RGB_ALPHA\nENDHDR\n", C.img_w, C.img_h);
  for (int y = C.img_h - 1; y >= 0; y--) fwrite(C.img + (size_t)y * (size_t)C.img_w * 4, 1, (size_t)C.img_w * 4, f);
  fclose(f);
}

static int cmp_d(const void *a, const void *b) {
  double x = *(const double *)a, y = *(const double *)b;
  return (x > y) - (x < y);
}

static int run_scene(const SceneDef *sd) {
  C.sd = sd;
  C.status = ST_OK;
  s_clear(&C.reason);
  C.nerr = C.nerr_dropped = 0;
  free(C.img);
  C.img = NULL;
  C.img_w = C.img_h = C.last_y0 = C.last_w = C.last_h = 0;
  s_clear(&C.extra);
  s_clear(&C.blob);
  C.checks_ok = C.checks_bad = 0;
  C.setup_ms = 0;
  C.it = 0;
  C.render_started = 0;
  while (atomic_flag_test_and_set(&g_dbg_lock)) {}
  g_ndbg = g_dbg_total = 0;
  atomic_flag_clear(&g_dbg_lock);
  int tl = snprintf(g_timeout_line, sizeof g_timeout_line,
                    "{\"scene\":\"%s\",\"status\":\"timeout\",\"reason\":\"no result within %d s\"}\n", sd->name,
                    C.timeout_s);
  g_timeout_len = tl > 0 && tl < (int)sizeof g_timeout_line ? tl : 0;
  /* marker for attributing driver messages on stderr to this scene (src/glmatrix/report.py) */
  fprintf(stderr, "glmatrix: begin %s\n", sd->name);
  fflush(stderr);
  reset_state();
  alarm((unsigned)C.timeout_s);
  C.t0 = now_ms();
  sd->fn();
  if (!C.render_started) C.setup_ms = now_ms() - C.t0;
  chk("end of scene");
  glFinish();
  double total = now_ms() - C.t0;
  alarm(0);
  cleanup_objs();
  reset_state();
  if (C.status == ST_OK && C.checks_ok == 0 && C.checks_bad == 0) fail("no verification ran");
  Sha256 sh;
  char hex[65];
  sha_init(&sh);
  if (C.img) sha_update(&sh, C.img, (size_t)C.img_w * (size_t)C.img_h * 4);
  if (C.blob.n) sha_update(&sh, C.blob.p, C.blob.n);
  sha_final_hex(&sh, hex);
  if (C.dump_dir && C.img) write_pam(sd->name);
  Str o = {0};
  s_puts(&o, "{\"scene\":");
  s_json(&o, sd->name);
  s_printf(&o, ",\"status\":\"%s\"", C.status == ST_OK ? "pass" : C.status == ST_SKIP ? "skip" : "fail");
  if (C.reason.n) { s_puts(&o, ",\"reason\":"); s_json(&o, C.reason.p); }
  s_printf(&o, ",\"checks\":[%d,%d]", C.checks_ok, C.checks_bad);
  if (C.img || C.blob.n) s_printf(&o, ",\"image\":[%d,%d],\"sha256\":\"%s\"", C.img_w, C.img_h, hex);
  if (C.nerr) {
    s_puts(&o, ",\"gl_errors\":[");
    for (int i = 0; i < C.nerr; i++) { if (i) s_putc(&o, ','); s_json(&o, C.errs[i]); }
    s_putc(&o, ']');
  }
  while (atomic_flag_test_and_set(&g_dbg_lock)) {}
  if (g_dbg_total) {
    s_printf(&o, ",\"debug_total\":%d,\"debug\":[", g_dbg_total);
    for (int i = 0; i < g_ndbg; i++) { if (i) s_putc(&o, ','); s_json(&o, g_dbg[i]); }
    s_putc(&o, ']');
  }
  atomic_flag_clear(&g_dbg_lock);
  s_printf(&o, ",\"setup_ms\":%.2f,\"total_ms\":%.2f", C.setup_ms, total);
  if (C.it > 0) {
    qsort(C.times, (size_t)C.it, sizeof(double), cmp_d);
    s_printf(&o, ",\"iters\":%d,\"ms_median\":%.3f,\"ms_max\":%.3f", C.it, C.times[C.it / 2], C.times[C.it - 1]);
  }
  if (C.extra.n) { s_putc(&o, ','); s_puts(&o, C.extra.p); }
  s_puts(&o, "}\n");
  fwrite(o.p, 1, o.n, g_out);
  fflush(g_out);
  s_free(&o);
  return C.status;
}

/* Run one scene (or the info line when sd == NULL) in a child process, so a
 * crash or hang costs only that scene.  Returns 1 if the scene failed. */
static int run_child(const SceneDef *sd) {
  int fd[2];
  if (pipe(fd)) { perror("pipe"); return 1; }
  fflush(stdout);
  pid_t pid = fork();
  if (pid < 0) { perror("fork"); return 1; }
  if (pid == 0) {
    close(fd[0]);
    g_out_fd = fd[1];
    g_out = fdopen(fd[1], "w");
    if (!g_out) _exit(71);
    dup2(2, 1); /* anything the driver prints goes to stderr */
    if (!egl_init()) {
      fprintf(g_out, "{\"scene\":\"%s\",\"status\":\"no-context\"}\n", sd ? sd->name : "_info");
      fflush(g_out);
      _exit(3);
    }
    if (!sd) { print_info(); _exit(0); }
    int st = run_scene(sd);
    fflush(g_out);
    _exit(st == ST_FAIL ? 1 : 0);
  }
  close(fd[1]);
  Str out = {0};
  double deadline = now_ms() + (C.timeout_s + 15) * 1000.0;
  int killed = 0;
  for (;;) {
    int left = (int)(deadline - now_ms());
    if (left <= 0) { kill(pid, SIGKILL); killed = 1; break; }
    struct pollfd p = {fd[0], POLLIN, 0};
    int r = poll(&p, 1, left);
    if (r < 0 && errno == EINTR) continue;
    if (r <= 0) continue;
    char buf[8192];
    ssize_t n = read(fd[0], buf, sizeof buf);
    if (n <= 0) break;
    s_putn(&out, buf, (size_t)n);
  }
  close(fd[0]);
  int st = 0;
  while (waitpid(pid, &st, 0) < 0 && errno == EINTR) {}
  int failed = 0;
  if (out.n && out.p[out.n - 1] == '\n') {
    fwrite(out.p, 1, out.n, stdout);
    if (!strstr(out.p, "\"status\":\"pass\"") && !strstr(out.p, "\"status\":\"skip\"") && !strstr(out.p, "\"glmatrix\""))
      failed = 1;
  } else {
    Str o = {0};
    s_puts(&o, "{\"scene\":");
    s_json(&o, sd ? sd->name : "_info");
    if (killed) s_puts(&o, ",\"status\":\"timeout\",\"reason\":\"killed by the parent\"");
    else if (WIFSIGNALED(st)) s_printf(&o, ",\"status\":\"crash\",\"signal\":%d", WTERMSIG(st));
    else s_printf(&o, ",\"status\":\"crash\",\"exit\":%d", WIFEXITED(st) ? WEXITSTATUS(st) : -1);
    if (out.n) { s_puts(&o, ",\"partial\":"); s_json(&o, out.p); }
    s_puts(&o, "}\n");
    fwrite(o.p, 1, o.n, stdout);
    s_free(&o);
    failed = 1;
  }
  fflush(stdout);
  s_free(&out);
  return failed;
}

static void usage(void) {
  puts("usage: glmatrix [--list] [--scene NAME[,NAME...]] [--iters N] [--timeout S] [--gl 46]\n"
       "                [--require-renderer TEXT] [--dump DIR] [--debug] [--no-isolate] [--corrupt]\n"
       "Runs OpenGL state-shape scenes offscreen (EGL surfaceless, core profile), verifies each\n"
       "against CPU references and prints one JSON line per scene (first line: context info).\n"
       "Each scene runs in its own process unless --no-isolate.  Exit 1 if any scene failed.");
}

int main(int argc, char **argv) {
  C.iters = 1;
  C.timeout_s = 20;
  g_out = stdout;
  int isolate = 1;
  const char *sel[64];
  int nsel = 0;
  for (int i = 1; i < argc; i++) {
    const char *a = argv[i];
    const char *v = i + 1 < argc ? argv[i + 1] : NULL;
    if (!strcmp(a, "--list")) {
      for (int k = 0; k < NSCENES; k++) printf("%-20s %s\n", SCENES[k].name, SCENES[k].desc);
      return 0;
    } else if (!strcmp(a, "--scene") && v) {
      char *dup = strdup(v);
      for (char *t = strtok(dup, ","); t && nsel < 64; t = strtok(NULL, ",")) sel[nsel++] = t;
      i++;
    } else if (!strcmp(a, "--iters") && v) {
      C.iters = atoi(v); i++;
      if (C.iters < 1) C.iters = 1;
      if (C.iters > MAX_ITERS) C.iters = MAX_ITERS;
    } else if (!strcmp(a, "--timeout") && v) {
      C.timeout_s = atoi(v); i++;
      if (C.timeout_s < 1) C.timeout_s = 1;
    } else if (!strcmp(a, "--gl") && v) {
      g_want_gl = atoi(v); i++;
    } else if (!strcmp(a, "--require-renderer") && v) {
      C.require_renderer = v; i++;
    } else if (!strcmp(a, "--dump") && v) {
      C.dump_dir = v; i++;
    } else if (!strcmp(a, "--debug")) {
      C.debug_ctx = 1;
    } else if (!strcmp(a, "--no-isolate")) {
      isolate = 0;
    } else if (!strcmp(a, "--corrupt")) {
      g_corrupt = 1;
    } else {
      usage();
      return 2;
    }
  }
  const SceneDef *run[NSCENES];
  int nrun = 0;
  if (nsel) {
    for (int j = 0; j < nsel; j++) {
      int found = 0;
      for (int k = 0; k < NSCENES; k++)
        if (!strcmp(SCENES[k].name, sel[j])) { run[nrun++] = &SCENES[k]; found = 1; break; }
      if (!found) { fprintf(stderr, "glmatrix: unknown scene %s\n", sel[j]); return 2; }
      if (nrun >= NSCENES) break;
    }
  } else {
    for (int k = 0; k < NSCENES; k++) run[nrun++] = &SCENES[k];
  }
  signal(SIGALRM, on_alarm);
  int failed = 0;
  if (!isolate) {
    if (!egl_init()) return 3;
    print_info();
    for (int k = 0; k < nrun; k++) failed += run_scene(run[k]) == ST_FAIL;
    return failed ? 1 : 0;
  }
  if (run_child(NULL)) return 3;
  for (int k = 0; k < nrun; k++) failed += run_child(run[k]);
  return failed ? 1 : 0;
}
