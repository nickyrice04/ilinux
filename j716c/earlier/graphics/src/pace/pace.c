/*
 * pace.c -- frame-pacing workload for OpenGL drivers.
 *
 * Renders a representative frame (instanced, textured, lit boxes into an FBO with depth, then a
 * multi-tap post pass) at the display rate for a fixed number of frames.  Every --event-every
 * frames it injects one "hitch" that real applications hit: a new shader program used for the
 * first time, a 4 MiB texture upload, a synchronous full-frame read-back, or a 16 MiB vertex
 * buffer re-allocation.  It reports presented, late and dropped frames, latency, CPU and GPU time,
 * and per-event attribution, and verifies the output (an exact test patch plus scene coverage).
 *
 *   --present wayland  xdg toplevel, FIFO eglSwapBuffers (interval 1), wp_presentation feedback:
 *                      dropped = refresh periods without a new frame between presented frames.
 *   --present none     EGL surfaceless FBO, frames paced to a virtual vblank at --hz, GPU
 *                      completion by fence: dropped = periods a frame overran its slot by.
 *
 * Output: JSON summary on stdout (one object), optional per-frame CSV (--csv FILE).
 * Build: src/pace/build.sh.  Frames use a fixed time step, so images are reproducible.
 */
#define _GNU_SOURCE
#include <EGL/egl.h>
#include <EGL/eglext.h>
#define GL_GLEXT_PROTOTYPES 1
#include <GL/glcorearb.h>
#include <wayland-client.h>
#include <wayland-egl.h>

#include "presentation-time-client-protocol.h"
#include "xdg-shell-client-protocol.h"

#include <math.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#define PACE_VERSION "1.0"
#define MAXF 20000

enum { EV_NONE = 0, EV_COMPILE, EV_UPLOAD, EV_READBACK, EV_ALLOC, EV_N };
static const char *EV_NAME[EV_N] = {"none", "compile", "upload", "readback", "alloc"};

typedef struct {
  int64_t start, submit, swap_ret, done, present; /* CLOCK_MONOTONIC ns; 0 = unknown */
  int64_t start_pc;                               /* frame start on the presentation clock (clock_id) */
  int64_t gpu_ns;                                 /* timer query, -1 = unavailable */
  uint64_t msc;
  int event, discarded, presented, zero_copy;
} Frame;

static struct {
  int frames, warmup, every, instances, taps, w, h, wayland, events[EV_N], nev;
  double hz;
  const char *csv, *require;
} O = {600, 30, 60, 4096, 9, 0, 0, -1, {0}, 0, 120.0, NULL, NULL};

static Frame F[MAXF];
static int64_t g_refresh_ns;
static uint32_t g_clock_id = CLOCK_MONOTONIC;

static int64_t now_ns(void) {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return (int64_t)ts.tv_sec * 1000000000LL + ts.tv_nsec;
}
static int64_t clock_ns(clockid_t c) {
  struct timespec ts;
  if (clock_gettime(c, &ts)) return 0;
  return (int64_t)ts.tv_sec * 1000000000LL + ts.tv_nsec;
}
static void sleep_until(int64_t t) {
  struct timespec ts = {(time_t)(t / 1000000000LL), (long)(t % 1000000000LL)};
  while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &ts, NULL)) {}
}
static void die(const char *m) {
  fprintf(stderr, "pace: %s\n", m);
  exit(3);
}

/* ---------------------------------------------------------------- Wayland */

static struct wl_display *wd;
static struct wl_compositor *wcomp;
static struct xdg_wm_base *wm;
static struct wp_presentation *pres;
static struct wl_surface *wsurf;
static struct xdg_surface *xsurf;
static struct xdg_toplevel *xtop;
static int configured, cfg_w, cfg_h, closed;

static void wm_ping(void *d, struct xdg_wm_base *b, uint32_t serial) { (void)d; xdg_wm_base_pong(b, serial); }
static const struct xdg_wm_base_listener wm_l = {wm_ping};
static void pres_clock(void *d, struct wp_presentation *p, uint32_t clk) { (void)d; (void)p; g_clock_id = clk; }
static const struct wp_presentation_listener pres_l = {pres_clock};

static void reg_global(void *d, struct wl_registry *r, uint32_t name, const char *iface, uint32_t ver) {
  (void)d;
  if (!strcmp(iface, wl_compositor_interface.name)) wcomp = wl_registry_bind(r, name, &wl_compositor_interface, ver < 4 ? ver : 4);
  else if (!strcmp(iface, xdg_wm_base_interface.name)) {
    wm = wl_registry_bind(r, name, &xdg_wm_base_interface, 1);
    xdg_wm_base_add_listener(wm, &wm_l, NULL);
  } else if (!strcmp(iface, wp_presentation_interface.name)) {
    pres = wl_registry_bind(r, name, &wp_presentation_interface, 1);
    wp_presentation_add_listener(pres, &pres_l, NULL);
  }
}
static void reg_remove(void *d, struct wl_registry *r, uint32_t name) { (void)d; (void)r; (void)name; }
static const struct wl_registry_listener reg_l = {reg_global, reg_remove};

static void xs_configure(void *d, struct xdg_surface *s, uint32_t serial) {
  (void)d;
  xdg_surface_ack_configure(s, serial);
  configured = 1;
}
static const struct xdg_surface_listener xs_l = {xs_configure};
static void top_configure(void *d, struct xdg_toplevel *t, int32_t w, int32_t h, struct wl_array *st) {
  (void)d; (void)t; (void)st;
  if (w > 0 && h > 0) { cfg_w = w; cfg_h = h; }
}
static void top_close(void *d, struct xdg_toplevel *t) { (void)d; (void)t; closed = 1; }
static void top_bounds(void *d, struct xdg_toplevel *t, int32_t w, int32_t h) { (void)d; (void)t; (void)w; (void)h; }
static void top_caps(void *d, struct xdg_toplevel *t, struct wl_array *c) { (void)d; (void)t; (void)c; }
static const struct xdg_toplevel_listener top_l = {top_configure, top_close, top_bounds, top_caps};

static void fb_sync(void *d, struct wp_presentation_feedback *f, struct wl_output *o) { (void)d; (void)f; (void)o; }
static void fb_presented(void *d, struct wp_presentation_feedback *f, uint32_t sh, uint32_t sl, uint32_t nsec,
                         uint32_t refresh, uint32_t mh, uint32_t ml, uint32_t flags) {
  Frame *fr = d;
  fr->present = (int64_t)(((uint64_t)sh << 32) | sl) * 1000000000LL + nsec;
  fr->msc = ((uint64_t)mh << 32) | ml;
  fr->presented = 1;
  fr->zero_copy = (flags & WP_PRESENTATION_FEEDBACK_KIND_ZERO_COPY) != 0;
  if (refresh) g_refresh_ns = refresh;
  wp_presentation_feedback_destroy(f);
}
static void fb_discarded(void *d, struct wp_presentation_feedback *f) {
  Frame *fr = d;
  fr->discarded = 1;
  wp_presentation_feedback_destroy(f);
}
static const struct wp_presentation_feedback_listener fb_l = {fb_sync, fb_presented, fb_discarded};

/* ---------------------------------------------------------------- EGL / GL */

static EGLDisplay ed;
static EGLContext ec;
static EGLSurface es = EGL_NO_SURFACE;
static struct wl_egl_window *ewin;

static void egl_setup(void) {
  PFNEGLGETPLATFORMDISPLAYEXTPROC gpd = (PFNEGLGETPLATFORMDISPLAYEXTPROC)eglGetProcAddress("eglGetPlatformDisplayEXT");
  if (!gpd) die("no eglGetPlatformDisplayEXT");
  ed = O.wayland ? gpd(EGL_PLATFORM_WAYLAND_KHR, wd, NULL) : gpd(EGL_PLATFORM_SURFACELESS_MESA, EGL_DEFAULT_DISPLAY, NULL);
  if (ed == EGL_NO_DISPLAY || !eglInitialize(ed, NULL, NULL)) die("eglInitialize failed");
  if (!eglBindAPI(EGL_OPENGL_API)) die("no desktop GL");
  EGLConfig cfg = NULL;
  if (O.wayland) {
    EGLint ca[] = {EGL_SURFACE_TYPE, EGL_WINDOW_BIT, EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8,
                   EGL_ALPHA_SIZE, 0, EGL_RENDERABLE_TYPE, EGL_OPENGL_BIT, EGL_NONE};
    EGLint n = 0;
    if (!eglChooseConfig(ed, ca, &cfg, 1, &n) || n < 1) die("no EGL window config");
  }
  static const int vers[] = {46, 45, 44, 43, 42, 41, 40, 33};
  for (size_t i = 0; i < sizeof vers / sizeof vers[0] && !ec; i++) {
    EGLint a[] = {EGL_CONTEXT_MAJOR_VERSION, vers[i] / 10, EGL_CONTEXT_MINOR_VERSION, vers[i] % 10,
                  EGL_CONTEXT_OPENGL_PROFILE_MASK, EGL_CONTEXT_OPENGL_CORE_PROFILE_BIT, EGL_NONE};
    ec = eglCreateContext(ed, O.wayland ? cfg : EGL_NO_CONFIG_KHR, EGL_NO_CONTEXT, a);
  }
  if (!ec) die("no GL 3.3+ core context");
  if (O.wayland) {
    ewin = wl_egl_window_create(wsurf, O.w, O.h);
    es = eglCreateWindowSurface(ed, cfg, (EGLNativeWindowType)ewin, NULL);
    if (es == EGL_NO_SURFACE) die("eglCreateWindowSurface failed");
  }
  if (!eglMakeCurrent(ed, es, es, ec)) die("eglMakeCurrent failed");
  if (O.wayland && !eglSwapInterval(ed, 1)) die("eglSwapInterval(1) failed");
}

static GLuint compile(GLenum t, const char *src) {
  GLuint s = glCreateShader(t);
  glShaderSource(s, 1, &src, NULL);
  glCompileShader(s);
  GLint ok = 0;
  glGetShaderiv(s, GL_COMPILE_STATUS, &ok);
  if (!ok) {
    char log[2000] = {0};
    glGetShaderInfoLog(s, sizeof log - 1, NULL, log);
    fprintf(stderr, "pace: shader compile failed: %s\n", log);
    exit(4);
  }
  return s;
}
static GLuint program(const char *vs, const char *fs) {
  GLuint p = glCreateProgram(), a = compile(GL_VERTEX_SHADER, vs), b = compile(GL_FRAGMENT_SHADER, fs);
  glAttachShader(p, a);
  glAttachShader(p, b);
  glLinkProgram(p);
  glDeleteShader(a);
  glDeleteShader(b);
  GLint ok = 0;
  glGetProgramiv(p, GL_LINK_STATUS, &ok);
  if (!ok) die("program link failed");
  return p;
}

static const char *VS_SCENE =
  "#version 330 core\n"
  "layout(location=0) in vec3 a_pos;\nlayout(location=1) in vec3 a_nrm;\n"
  "uniform mat4 u_vp;\nuniform float u_t;\nuniform int u_grid;\n"
  "out vec3 v_n;\nout vec3 v_c;\nout vec2 v_uv;\n"
  "void main(){ int i=gl_InstanceID; int g=u_grid;\n"
  " vec3 c=vec3(float(i%g), float(i/(g*g)), float((i/g)%g)) - float(g)*0.5;\n"
  " float a=u_t+float(i)*0.37; mat3 r=mat3(cos(a),0.0,-sin(a), 0.0,1.0,0.0, sin(a),0.0,cos(a));\n"
  " v_n=r*a_nrm; v_c=0.5+0.5*sin(vec3(float(i))*vec3(0.11,0.23,0.37)); v_uv=a_pos.xy+a_pos.z;\n"
  " gl_Position=u_vp*vec4(r*(a_pos*0.35)+c*1.1, 1.0); }\n";
static const char *FS_SCENE_FMT =
  "#version 330 core\n#define VARIANT %d\n"
  "uniform sampler2D u_tex;\nin vec3 v_n;\nin vec3 v_c;\nin vec2 v_uv;\nout vec4 o;\n"
  "void main(){ vec3 l=normalize(vec3(0.4,0.8,0.45)); float d=max(dot(normalize(v_n),l),0.0);\n"
  " vec3 c=v_c*texture(u_tex, v_uv).rgb*(0.25+0.75*d);\n"
  " for(int k=0;k<VARIANT%%4;k++) c=c*0.999+0.0005*sin(c*float(k+VARIANT));\n"
  " o=vec4(c,1.0); }\n";
static const char *VS_POST =
  "#version 330 core\nout vec2 v_uv;\n"
  "void main(){ vec2 p=vec2(gl_VertexID==1?3.0:-1.0, gl_VertexID==2?3.0:-1.0); v_uv=p*0.5+0.5; gl_Position=vec4(p,0.0,1.0); }\n";
static const char *FS_POST =
  "#version 330 core\nuniform sampler2D u_src;\nuniform sampler2D u_stream;\nuniform vec2 u_px;\nuniform int u_taps;\nuniform float u_mix;\n"
  "in vec2 v_uv;\nout vec4 o;\n"
  "void main(){ vec3 c=vec3(0.0); for(int i=0;i<u_taps;i++){ float f=float(i)-float(u_taps-1)*0.5;\n"
  "  c+=texture(u_src, v_uv+vec2(f*u_px.x, f*0.5*u_px.y)).rgb; }\n"
  " c=c/float(u_taps); c=c/(1.0+c); c=mix(c, texture(u_stream, v_uv).rgb, u_mix);\n"
  " ivec2 p=ivec2(gl_FragCoord.xy); if(p.x<16 && p.y<16) c=vec3(1.0,0.0,1.0);\n"
  " o=vec4(c,1.0); }\n";

static GLuint p_scene, p_post, vao_box, vao_empty, vao_scratch, fbo, tex_col, rb_depth, tex_base, tex_stream, vbo_scratch;
static GLuint fbo_out, tex_out; /* offscreen mode: the post pass target (never the scene FBO it samples) */
static GLuint q_time[4];
static int q_pending[4], q_frame[4], variant = 1, grid;
static float g_mix = 0.02f; /* share of the streamed texture in the output; 0 for check frames */
static unsigned char *stream_px, *readback_px;

static void m4_mul(float *r, const float *a, const float *b) {
  float t[16];
  for (int c = 0; c < 4; c++)
    for (int i = 0; i < 4; i++) {
      float s = 0;
      for (int k = 0; k < 4; k++) s += a[k * 4 + i] * b[c * 4 + k];
      t[c * 4 + i] = s;
    }
  memcpy(r, t, sizeof t);
}

static void gl_setup(void) {
  char fs[2000];
  snprintf(fs, sizeof fs, FS_SCENE_FMT, 0);
  p_scene = program(VS_SCENE, fs);
  p_post = program(VS_POST, FS_POST);
  /* unit box with normals: 36 vertices */
  static const float N[6][3] = {{1, 0, 0}, {-1, 0, 0}, {0, 1, 0}, {0, -1, 0}, {0, 0, 1}, {0, 0, -1}};
  float v[36 * 6];
  int n = 0;
  for (int f = 0; f < 6; f++) {
    float nx = N[f][0], ny = N[f][1], nz = N[f][2];
    float ux = ny != 0 || nz != 0 ? 1.0f : 0.0f, uy = ux ? 0.0f : 1.0f, uz = 0.0f;
    float vx = ny * uz - nz * uy, vy = nz * ux - nx * uz, vz = nx * uy - ny * ux;
    static const float Q[6][2] = {{-1, -1}, {1, -1}, {1, 1}, {-1, -1}, {1, 1}, {-1, 1}};
    for (int k = 0; k < 6; k++) {
      float *p = v + n++ * 6;
      p[0] = nx + Q[k][0] * ux + Q[k][1] * vx;
      p[1] = ny + Q[k][0] * uy + Q[k][1] * vy;
      p[2] = nz + Q[k][0] * uz + Q[k][1] * vz;
      p[3] = nx; p[4] = ny; p[5] = nz;
    }
  }
  GLuint vb;
  glGenVertexArrays(1, &vao_box);
  glBindVertexArray(vao_box);
  glGenBuffers(1, &vb);
  glBindBuffer(GL_ARRAY_BUFFER, vb);
  glBufferData(GL_ARRAY_BUFFER, sizeof v, v, GL_STATIC_DRAW);
  glVertexAttribPointer(0, 3, GL_FLOAT, GL_FALSE, 24, NULL);
  glVertexAttribPointer(1, 3, GL_FLOAT, GL_FALSE, 24, (void *)12);
  glEnableVertexAttribArray(0);
  glEnableVertexAttribArray(1);
  glGenVertexArrays(1, &vao_empty);
  /* base texture 256x256 with explicitly uploaded mip levels (no glGenerateMipmap in the loop) */
  glGenTextures(1, &tex_base);
  glBindTexture(GL_TEXTURE_2D, tex_base);
  unsigned char *px = malloc(256 * 256 * 4);
  for (int l = 0, s = 256; s >= 1; l++, s /= 2) {
    for (int y = 0; y < s; y++)
      for (int x = 0; x < s; x++) {
        unsigned char *p = px + (y * s + x) * 4;
        int chk = ((x * 256 / s) / 32 + (y * 256 / s) / 32) & 1;
        p[0] = (unsigned char)(chk ? 230 : 120); p[1] = (unsigned char)(150 + l * 10); p[2] = (unsigned char)(chk ? 90 : 200); p[3] = 255;
      }
    glTexImage2D(GL_TEXTURE_2D, l, GL_RGBA8, s, s, 0, GL_RGBA, GL_UNSIGNED_BYTE, px);
  }
  free(px);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_REPEAT);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_REPEAT);
  /* streaming texture 1024x1024 RGBA8 (4 MiB per upload event) */
  stream_px = malloc(1024 * 1024 * 4);
  memset(stream_px, 128, 1024 * 1024 * 4);
  glGenTextures(1, &tex_stream);
  glBindTexture(GL_TEXTURE_2D, tex_stream);
  glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, 1024, 1024, 0, GL_RGBA, GL_UNSIGNED_BYTE, stream_px);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
  /* scene target: RGBA16F colour + D32F depth */
  glGenTextures(1, &tex_col);
  glBindTexture(GL_TEXTURE_2D, tex_col);
  glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA16F, O.w, O.h, 0, GL_RGBA, GL_FLOAT, NULL);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
  glGenRenderbuffers(1, &rb_depth);
  glBindRenderbuffer(GL_RENDERBUFFER, rb_depth);
  glRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH_COMPONENT32F, O.w, O.h);
  glGenFramebuffers(1, &fbo);
  glBindFramebuffer(GL_FRAMEBUFFER, fbo);
  glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, tex_col, 0);
  glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_RENDERBUFFER, rb_depth);
  if (glCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE) die("scene framebuffer incomplete");
  glGenBuffers(1, &vbo_scratch);
  glGenVertexArrays(1, &vao_scratch);
  if (!O.wayland) {
    glGenTextures(1, &tex_out);
    glBindTexture(GL_TEXTURE_2D, tex_out);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, O.w, O.h, 0, GL_RGBA, GL_UNSIGNED_BYTE, NULL);
    glGenFramebuffers(1, &fbo_out);
    glBindFramebuffer(GL_FRAMEBUFFER, fbo_out);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, tex_out, 0);
    if (glCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE) die("output framebuffer incomplete");
  }
  glGenQueries(4, q_time);
  readback_px = malloc((size_t)O.w * O.h * 4);
  grid = (int)ceil(cbrt((double)O.instances));
  if (glGetError() != GL_NO_ERROR) die("GL error during setup");
}

/* Render one frame into `target` (0 = window), scene time t. */
static void draw_frame(GLuint target, float t, int ev, int fi) {
  glBindFramebuffer(GL_FRAMEBUFFER, fbo);
  glViewport(0, 0, O.w, O.h);
  glClearColor(0.05f, 0.06f, 0.08f, 1.0f);
  glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
  glEnable(GL_DEPTH_TEST);
  glEnable(GL_CULL_FACE);
  float aspect = (float)O.w / (float)O.h, fov = 1.0f / tanf(0.6f), n = 0.5f, f = 200.0f;
  float P[16] = {fov / aspect, 0, 0, 0, 0, fov, 0, 0, 0, 0, (f + n) / (n - f), -1, 0, 0, 2 * f * n / (n - f), 0};
  float d = (float)grid * 1.15f + 3.0f, ca = cosf(t * 0.2f), sa = sinf(t * 0.2f);
  float Vw[16] = {ca, 0, sa, 0, 0, 1, 0, 0, -sa, 0, ca, 0, 0, 0, -d, 1};
  float VP[16];
  m4_mul(VP, P, Vw);
  GLuint prog = p_scene;
  if (ev == EV_COMPILE) { /* a never-seen program, used for the first time this frame */
    char fs[2000];
    snprintf(fs, sizeof fs, FS_SCENE_FMT, ++variant);
    prog = program(VS_SCENE, fs);
  }
  glUseProgram(prog);
  glUniformMatrix4fv(glGetUniformLocation(prog, "u_vp"), 1, GL_FALSE, VP);
  glUniform1f(glGetUniformLocation(prog, "u_t"), t);
  glUniform1i(glGetUniformLocation(prog, "u_grid"), grid);
  glUniform1i(glGetUniformLocation(prog, "u_tex"), 0);
  glActiveTexture(GL_TEXTURE0);
  glBindTexture(GL_TEXTURE_2D, tex_base);
  glBindVertexArray(vao_box);
  glDrawArraysInstanced(GL_TRIANGLES, 0, 36, O.instances);
  if (ev == EV_COMPILE) glDeleteProgram(prog);
  if (ev == EV_ALLOC) { /* re-specify a 16 MiB vertex buffer and draw from it */
    size_t sz = 16u << 20;
    float *data = malloc(sz);
    for (size_t i = 0; i < sz / 4; i++) data[i] = (float)((i * 2654435761u + (unsigned)fi) % 1000) * 1e-3f - 0.5f;
    glBindVertexArray(vao_scratch); /* own VAO: the box VAO must keep its attribute pointers */
    glBindBuffer(GL_ARRAY_BUFFER, vbo_scratch);
    glBufferData(GL_ARRAY_BUFFER, (GLsizeiptr)sz, data, GL_DYNAMIC_DRAW);
    free(data);
    glVertexAttribPointer(0, 3, GL_FLOAT, GL_FALSE, 24, NULL);
    glEnableVertexAttribArray(0);
    glDrawArraysInstanced(GL_TRIANGLES, 0, 3, 1);
    glBindBuffer(GL_ARRAY_BUFFER, 0);
    glBindVertexArray(vao_box);
  }
  glDisable(GL_CULL_FACE);
  glDisable(GL_DEPTH_TEST);
  if (ev == EV_UPLOAD) {
    for (int i = 0; i < 1024 * 1024 * 4; i += 4096) stream_px[i] = (unsigned char)(fi + i);
    glBindTexture(GL_TEXTURE_2D, tex_stream);
    glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, 1024, 1024, GL_RGBA, GL_UNSIGNED_BYTE, stream_px);
  }
  glBindFramebuffer(GL_FRAMEBUFFER, target);
  glViewport(0, 0, O.w, O.h);
  glUseProgram(p_post);
  glUniform1i(glGetUniformLocation(p_post, "u_src"), 0);
  glUniform1i(glGetUniformLocation(p_post, "u_stream"), 1);
  glUniform2f(glGetUniformLocation(p_post, "u_px"), 1.0f / (float)O.w, 1.0f / (float)O.h);
  glUniform1i(glGetUniformLocation(p_post, "u_taps"), O.taps);
  glUniform1f(glGetUniformLocation(p_post, "u_mix"), g_mix);
  glActiveTexture(GL_TEXTURE1);
  glBindTexture(GL_TEXTURE_2D, tex_stream);
  glActiveTexture(GL_TEXTURE0);
  glBindTexture(GL_TEXTURE_2D, tex_col);
  glBindVertexArray(vao_empty);
  glDrawArrays(GL_TRIANGLES, 0, 3);
  if (ev == EV_READBACK) glReadPixels(0, 0, O.w, O.h, GL_RGBA, GL_UNSIGNED_BYTE, readback_px);
}

/* Collect finished timer queries without blocking. */
static void poll_queries(int block) {
  for (int k = 0; k < 4; k++) {
    if (!q_pending[k]) continue;
    GLint avail = 0;
    if (!block) glGetQueryObjectiv(q_time[k], GL_QUERY_RESULT_AVAILABLE, &avail);
    if (block || avail) {
      GLuint64 ns = 0;
      glGetQueryObjectui64v(q_time[k], GL_QUERY_RESULT, &ns);
      F[q_frame[k]].gpu_ns = (int64_t)ns;
      q_pending[k] = 0;
    }
  }
}

/* ---------------------------------------------------------------- statistics */

static int cmp_i64(const void *a, const void *b) {
  int64_t x = *(const int64_t *)a, y = *(const int64_t *)b;
  return (x > y) - (x < y);
}
typedef struct { int n; double p50, p95, p99, max, mean; } Stat;
static Stat stat_of(int64_t *v, int n) {
  Stat s = {0};
  if (n <= 0) return s;
  qsort(v, (size_t)n, sizeof *v, cmp_i64);
  double sum = 0;
  for (int i = 0; i < n; i++) sum += (double)v[i];
  s.n = n;
  s.mean = sum / n / 1e6;
  s.p50 = (double)v[n / 2] / 1e6;
  s.p95 = (double)v[(int)((n - 1) * 0.95)] / 1e6;
  s.p99 = (double)v[(int)((n - 1) * 0.99)] / 1e6;
  s.max = (double)v[n - 1] / 1e6;
  return s;
}
static void print_stat(const char *k, Stat s, int first) {
  printf("%s\"%s\":{\"n\":%d,\"mean\":%.3f,\"p50\":%.3f,\"p95\":%.3f,\"p99\":%.3f,\"max\":%.3f}", first ? "" : ",", k, s.n,
         s.mean, s.p50, s.p95, s.p99, s.max);
}

static uint64_t fnv(const unsigned char *p, size_t n) {
  uint64_t h = 1469598103934665603ull;
  for (size_t i = 0; i < n; i++) h = (h ^ p[i]) * 1099511628211ull;
  return h;
}

/* Render the frame for t=0 into an RGBA8 FBO and read it back into readback_px; returns its hash. */
static uint64_t g_hash_before;
static uint64_t check_frame(void) {
  static GLuint ct, cf;
  if (!cf) {
    glGenTextures(1, &ct);
    glBindTexture(GL_TEXTURE_2D, ct);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, O.w, O.h, 0, GL_RGBA, GL_UNSIGNED_BYTE, NULL);
    glGenFramebuffers(1, &cf);
    glBindFramebuffer(GL_FRAMEBUFFER, cf);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, ct, 0);
  }
  g_mix = 0.0f; /* independent of the streamed texture, which upload events change */
  draw_frame(cf, 0.0f, EV_NONE, 0);
  g_mix = 0.02f;
  glBindFramebuffer(GL_FRAMEBUFFER, cf);
  glPixelStorei(GL_PACK_ALIGNMENT, 1);
  glReadPixels(0, 0, O.w, O.h, GL_RGBA, GL_UNSIGNED_BYTE, readback_px);
  glBindFramebuffer(GL_FRAMEBUFFER, 0);
  return fnv(readback_px, (size_t)O.w * O.h * 4);
}

static void usage(void) {
  puts("usage: pace [--present wayland|none] [--frames N] [--hz F] [--size WxH] [--instances N] [--taps N]\n"
       "            [--events compile,upload,readback,alloc|none] [--event-every N] [--warmup N] [--csv FILE]\n"
       "            [--require-renderer TEXT]\n"
       "Frame-pacing workload; prints one JSON summary. See the header of src/pace/pace.c.");
}

static void on_alarm(int s) {
  (void)s;
  static const char m[] = "{\"pace\":\"" PACE_VERSION "\",\"status\":\"timeout\"}\n";
  ssize_t r = write(1, m, sizeof m - 1);
  (void)r;
  _exit(124);
}

int main(int argc, char **argv) {
  const char *evs = "compile,upload,readback,alloc";
  for (int i = 1; i < argc; i++) {
    const char *a = argv[i], *v = i + 1 < argc ? argv[i + 1] : NULL;
    if (!strcmp(a, "--present") && v) { O.wayland = !strcmp(v, "wayland"); i++; }
    else if (!strcmp(a, "--frames") && v) { O.frames = atoi(v); i++; }
    else if (!strcmp(a, "--hz") && v) { O.hz = atof(v); i++; }
    else if (!strcmp(a, "--size") && v) { sscanf(v, "%dx%d", &O.w, &O.h); i++; }
    else if (!strcmp(a, "--instances") && v) { O.instances = atoi(v); i++; }
    else if (!strcmp(a, "--taps") && v) { O.taps = atoi(v); i++; }
    else if (!strcmp(a, "--events") && v) { evs = v; i++; }
    else if (!strcmp(a, "--event-every") && v) { O.every = atoi(v); i++; }
    else if (!strcmp(a, "--warmup") && v) { O.warmup = atoi(v); i++; }
    else if (!strcmp(a, "--csv") && v) { O.csv = v; i++; }
    else if (!strcmp(a, "--require-renderer") && v) { O.require = v; i++; }
    else { usage(); return 2; }
  }
  if (O.frames < 10 || O.frames > MAXF || O.instances < 1 || O.instances > 1000000 || O.taps < 1 || O.taps > 64 ||
      O.every < 2 || O.hz < 10 || O.hz > 1000) { usage(); return 2; }
  if (strcmp(evs, "none")) {
    char *dup = strdup(evs);
    for (char *t = strtok(dup, ","); t; t = strtok(NULL, ","))
      for (int e = 1; e < EV_N; e++)
        if (!strcmp(t, EV_NAME[e])) O.events[O.nev++] = e;
  }
  if (O.wayland < 0) O.wayland = getenv("WAYLAND_DISPLAY") != NULL;
  signal(SIGALRM, on_alarm);
  alarm((unsigned)(30 + O.frames / 10));
  if (O.wayland) {
    wd = wl_display_connect(NULL);
    if (!wd) die("cannot connect to the Wayland display");
    wl_registry_add_listener(wl_display_get_registry(wd), &reg_l, NULL);
    wl_display_roundtrip(wd);
    if (!wcomp || !wm) die("compositor lacks wl_compositor or xdg_wm_base");
    if (!pres) die("compositor lacks wp_presentation");
    wsurf = wl_compositor_create_surface(wcomp);
    xsurf = xdg_wm_base_get_xdg_surface(wm, wsurf);
    xdg_surface_add_listener(xsurf, &xs_l, NULL);
    xtop = xdg_surface_get_toplevel(xsurf);
    xdg_toplevel_add_listener(xtop, &top_l, NULL);
    xdg_toplevel_set_title(xtop, "pace");
    wl_surface_commit(wsurf);
    while (!configured && wl_display_dispatch(wd) >= 0) {}
    if (!O.w) { O.w = cfg_w ? cfg_w : 1280; O.h = cfg_h ? cfg_h : 720; }
  } else if (!O.w) {
    O.w = 1280;
    O.h = 720;
  }
  egl_setup();
  const char *renderer = (const char *)glGetString(GL_RENDERER), *version = (const char *)glGetString(GL_VERSION);
  if (O.require && (!renderer || !strstr(renderer, O.require))) {
    fprintf(stderr, "pace: renderer \"%s\" does not contain \"%s\"\n", renderer ? renderer : "?", O.require);
    return 3;
  }
  gl_setup();
  g_hash_before = check_frame();
  const int64_t period = (int64_t)(1e9 / O.hz);
  int64_t t0 = 0;
  int evi = 0;
  for (int i = 0; i < O.frames && !closed; i++) {
    Frame *fr = &F[i];
    fr->gpu_ns = -1;
    fr->event = (O.nev && i >= O.warmup && (i - O.warmup) % O.every == O.every - 1) ? O.events[evi++ % O.nev] : EV_NONE;
    if (!O.wayland) {
      if (i == 0) t0 = now_ns();
      int64_t slot = t0 + (int64_t)i * period;
      if (now_ns() < slot) sleep_until(slot);
    }
    fr->start = now_ns();
    fr->start_pc = O.wayland ? clock_ns((clockid_t)g_clock_id) : fr->start;
    int qk = i % 4;
    if (q_pending[qk]) poll_queries(1);
    glBeginQuery(GL_TIME_ELAPSED, q_time[qk]);
    draw_frame(O.wayland ? 0 : fbo_out, (float)i / 120.0f, fr->event, i);
    glEndQuery(GL_TIME_ELAPSED);
    q_pending[qk] = 1;
    q_frame[qk] = i;
    fr->submit = now_ns();
    if (O.wayland) {
      struct wp_presentation_feedback *fb = wp_presentation_feedback(pres, wsurf);
      wp_presentation_feedback_add_listener(fb, &fb_l, fr);
      if (!eglSwapBuffers(ed, es)) die("eglSwapBuffers failed");
      fr->swap_ret = now_ns();
      wl_display_dispatch_pending(wd);
    } else {
      GLsync s = glFenceSync(GL_SYNC_GPU_COMMANDS_COMPLETE, 0);
      glClientWaitSync(s, GL_SYNC_FLUSH_COMMANDS_BIT, 5000000000ull);
      glDeleteSync(s);
      fr->done = now_ns();
    }
    poll_queries(0);
  }
  if (O.wayland) {
    for (int k = 0; k < 20; k++) {
      wl_display_roundtrip(wd);
      if (F[O.frames - 1].presented || F[O.frames - 1].discarded) break;
      usleep(20000);
    }
  }
  glFinish();
  poll_queries(1);
  /* correctness: the t=0 frame again, offscreen; it must equal the one rendered before the run */
  uint64_t img_hash = check_frame(), img_hash0 = g_hash_before;
  int patch_bad = 0;
  long content = 0, bgcount = 0;
  for (int y = 0; y < O.h; y++)
    for (int x = 0; x < O.w; x++) {
      const unsigned char *p = readback_px + ((size_t)y * O.w + x) * 4;
      if (x < 16 && y < 16) patch_bad += p[0] != 255 || p[1] != 0 || p[2] != 255;
      else if (abs(p[0] - p[1]) < 4 && abs(p[1] - p[2]) < 8 && p[2] < 40) bgcount++;
      else content++;
    }
  GLenum gl_err = glGetError();
  int unstable = img_hash != img_hash0;
  /* statistics over frames after warm-up */
  int64_t *a = malloc(sizeof(int64_t) * (size_t)O.frames), *b = malloc(sizeof(int64_t) * (size_t)O.frames),
          *c = malloc(sizeof(int64_t) * (size_t)O.frames), *g = malloc(sizeof(int64_t) * (size_t)O.frames),
          *l = malloc(sizeof(int64_t) * (size_t)O.frames);
  int na = 0, nb = 0, nc = 0, ng = 0, nl = 0, presented = 0, discarded = 0, late = 0, missed = 0, steady_missed = 0;
  int ev_frames[EV_N] = {0}, ev_missed[EV_N] = {0};
  int64_t ev_worst[EV_N] = {0};
  int64_t refresh = O.wayland ? (g_refresh_ns ? g_refresh_ns : period) : period;
  int prev = -1;
  for (int i = O.warmup; i < O.frames; i++) {
    Frame *fr = &F[i];
    if (i + 1 < O.frames) a[na++] = F[i + 1].start - fr->start;
    b[nb++] = fr->submit - fr->start;
    if (fr->gpu_ns >= 0) g[ng++] = fr->gpu_ns;
    int miss = 0;
    int64_t lat = 0;
    if (O.wayland) {
      if (fr->discarded) discarded++;
      if (fr->presented) {
        presented++;
        lat = fr->present - fr->start_pc; /* both on the compositor's presentation clock */
        l[nl++] = lat;
        if (prev >= 0) {
          int64_t iv = fr->present - F[prev].present;
          int periods = (int)((double)iv / (double)refresh + 0.5);
          if (periods > 1) { miss = periods - 1; missed += miss; }
          if ((double)iv > 1.5 * (double)refresh) late++;
        }
        prev = i;
      }
      c[nc++] = fr->swap_ret - fr->start;
    } else {
      lat = fr->done - fr->start;
      l[nl++] = lat;
      if (lat > period) { miss = (int)((lat + period - 1) / period) - 1; missed += miss; late++; }
      presented++;
    }
    ev_frames[fr->event]++;
    if (miss) ev_missed[fr->event]++;
    if (lat > ev_worst[fr->event]) ev_worst[fr->event] = lat;
    if (fr->event == EV_NONE && miss && (i == 0 || F[i - 1].event == EV_NONE)) steady_missed += miss;
  }
  printf("{\"pace\":\"%s\",\"status\":\"%s\",\"present\":\"%s\",\"renderer\":\"%s\",\"version\":\"%s\"", PACE_VERSION,
         (patch_bad || gl_err || unstable) ? "wrong-output" : "ok", O.wayland ? "wayland" : "none", renderer ? renderer : "?",
         version ? version : "?");
  printf(",\"size\":[%d,%d],\"frames\":%d,\"warmup\":%d,\"instances\":%d,\"taps\":%d,\"event_every\":%d", O.w, O.h,
         O.frames, O.warmup, O.instances, O.taps, O.every);
  printf(",\"refresh_ms\":%.4f,\"clock_id\":%u,\"measured_frames\":%d,\"presented\":%d,\"discarded\":%d", refresh / 1e6,
         g_clock_id, O.frames - O.warmup, presented, discarded);
  printf(",\"late_frames\":%d,\"dropped_periods\":%d,\"steady_dropped_periods\":%d", late, missed, steady_missed);
  printf(",\"events\":{");
  for (int e = 0, first = 1; e < EV_N; e++) {
    if (!ev_frames[e]) continue;
    printf("%s\"%s\":{\"frames\":%d,\"missed\":%d,\"worst_ms\":%.3f}", first ? "" : ",", EV_NAME[e], ev_frames[e],
           ev_missed[e], ev_worst[e] / 1e6);
    first = 0;
  }
  printf("}");
  print_stat("frame_interval_ms", stat_of(a, na), 0);
  print_stat("cpu_submit_ms", stat_of(b, nb), 0);
  if (O.wayland) print_stat("swap_return_ms", stat_of(c, nc), 0);
  print_stat(O.wayland ? "start_to_present_ms" : "start_to_gpu_done_ms", stat_of(l, nl), 0);
  print_stat("gpu_ms", stat_of(g, ng), 0);
  printf(",\"check\":{\"patch_bad_pixels\":%d,\"content_fraction\":%.4f,\"image_fnv64\":\"%016llx\","
         "\"same_before_after\":%s,\"gl_error\":%u}}\n",
         patch_bad, (double)content / (double)(content + bgcount + 1), (unsigned long long)img_hash,
         unstable ? "false" : "true", gl_err);
  fflush(stdout);
  if (O.csv) {
    FILE *f = fopen(O.csv, "w");
    if (f) {
      fprintf(f, "frame,event,start_ns,submit_ns,swap_ret_ns,done_ns,present_ns,msc,presented,discarded,gpu_ns,start_pc_ns\n");
      for (int i = 0; i < O.frames; i++)
        fprintf(f, "%d,%s,%lld,%lld,%lld,%lld,%lld,%llu,%d,%d,%lld,%lld\n", i, EV_NAME[F[i].event], (long long)F[i].start,
                (long long)F[i].submit, (long long)F[i].swap_ret, (long long)F[i].done, (long long)F[i].present,
                (unsigned long long)F[i].msc, F[i].presented, F[i].discarded, (long long)F[i].gpu_ns, (long long)F[i].start_pc);
      fclose(f);
    }
  }
  return (patch_bad || gl_err || unstable) ? 1 : 0;
}
