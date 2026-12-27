// SPDX-License-Identifier: MIT
// One non-interactive 12x12 point surface at the edge of the unused lab desktop.
// Compare a timer with compositor callbacks for identical four-chain work.
// Presentation metadata belongs to this surface alone. No input, screen capture,
// output configuration, priority changes or persistent background process.
#define MATCH_LINK 1
#include "tiles.c"
#include <unistd.h>
#include <fcntl.h>
#include <poll.h>
#include <sys/mman.h>
#include <wayland-client.h>
#include "layer.h"
#include "timing.h"

enum { MAX_ROWS=2048, DURATION=12, LEN=12, PX=LEN*2, RING=6, BYTES=PX*PX*4, WORDS=MAX_BYTES/4 };
enum Drive { TIMER, FRAME, STILL };
typedef struct {
    uint64_t begin,work,commit,shown,seq;
    Timing t;
    uint32_t refresh, flags;
    bool lost;
} Record;
typedef struct {
    struct wl_buffer *buf;
    uint32_t *addr;
    bool busy;
} Slot;
static struct wl_display *conn;
static struct wl_compositor *compositor;
static struct wl_shm *shm;
static struct zwlr_layer_shell_v1 *shell;
static struct wl_surface *surface;
static struct zwlr_layer_surface_v1 *layer;
static struct wp_presentation *presentation;
static struct wl_callback *frame;
static Slot slots[RING];
static Record rows[MAX_ROWS];
static bool mapped,ready_for_frame;
static int stamp_clock=-1;
static unsigned commits,responses,missed,kind;
static enum Drive schedule;
static Device *gpu;
static uint32_t *reference[2][TILES], *mapped_gpu[TILES];

static void clock_event(void *data, struct wp_presentation *p,uint32_t id){
    (void)data;(void)p;stamp_clock=(int)id;
}
static const struct wp_presentation_listener pres_listener={.clock_id=clock_event};
static void identify(void *data,struct wl_registry *r,uint32_t name,const char *iface,uint32_t ver){
    (void)data;
    if (!strcmp(iface,"wl_compositor") && ver>=4) compositor=wl_registry_bind(r,name,&wl_compositor_interface,4);
    if (!strcmp(iface,"wl_shm")) shm=wl_registry_bind(r,name,&wl_shm_interface,1);
    if (!strcmp(iface,"zwlr_layer_shell_v1")) shell=wl_registry_bind(r,name,&zwlr_layer_shell_v1_interface,1);
    if (!strcmp(iface,"wp_presentation")) {
        presentation=wl_registry_bind(r,name,&wp_presentation_interface,1);
        wp_presentation_add_listener(presentation,&pres_listener,NULL);
    }
}
static void gone(void *d,struct wl_registry *r,uint32_t n){(void)d;(void)r;(void)n;}
static const struct wl_registry_listener registry_listener={.global=identify,.global_remove=gone};
static void configure(void *d,struct zwlr_layer_surface_v1 *s,uint32_t serial,uint32_t w,uint32_t h){
    (void)d;
    if ((w && w!=LEN)||(h && h!=LEN)) fail("unexpected surface dimensions");
    zwlr_layer_surface_v1_ack_configure(s,serial);mapped=true;
}
static void closed(void *d,struct zwlr_layer_surface_v1 *s){(void)d;(void)s;fail("surface closed");}
static const struct zwlr_layer_surface_v1_listener role_listener={.configure=configure,.closed=closed};
static void released(void *d,struct wl_buffer *b){(void)b;((Slot *)d)->busy=false;}
static const struct wl_buffer_listener buf_listener={.release=released};
static void tick(void *d,struct wl_callback *cb,uint32_t stamp){
    (void)d;(void)stamp;
    if (cb!=frame)fail("wrong frame");
    wl_callback_destroy(frame);frame=NULL;ready_for_frame=true;
}
static const struct wl_callback_listener tick_listener={.done=tick};
static void output(void *d,struct wp_presentation_feedback *f,struct wl_output *o){
    (void)d;(void)f;(void)o;
}
static void shown(void *d,struct wp_presentation_feedback *f,uint32_t shi,uint32_t slo,
                  uint32_t nano,uint32_t refresh,uint32_t qhi,uint32_t qlo,uint32_t flags){
    Record *v=d;
    if (nano>=second || v->shown || v->lost)fail("unexpected feedback");
    v->shown=(((uint64_t)shi<<32)|slo)*second+nano;
    v->seq=((uint64_t)qhi<<32)|qlo;
    v->flags=flags;v->refresh=refresh;
    wp_presentation_feedback_destroy(f);responses++;
}
static void discarded(void *d,struct wp_presentation_feedback *f){
    Record *v=d;
    if (v->shown || v->lost)fail("duplicate feedback");
    v->lost=true;wp_presentation_feedback_destroy(f);responses++;
}
static const struct wp_presentation_feedback_listener feedback_listener={
    .sync_output=output,.presented=shown,.discarded=discarded};

static void bind_globals(void) {
    conn=wl_display_connect(NULL);
    if (!conn)fail("no Wayland compositor");
    struct wl_registry *registry=wl_display_get_registry(conn);
    wl_registry_add_listener(registry,&registry_listener,NULL);
    if (wl_display_roundtrip(conn)<0 || wl_display_roundtrip(conn)<0)fail("globals");
    wl_registry_destroy(registry);
    if (!compositor||!shell||!shm||!presentation||stamp_clock!=CLOCK_MONOTONIC)
        fail("need surface, layer and monotonic presentation protocol");
}
static void make_marker(void) {
    int fd=memfd_create("eyelinux-lab",MFD_CLOEXEC);
    if (fd<0 || ftruncate(fd,RING*BYTES))fail("tiny buffer storage");
    uint8_t *p=mmap(NULL,RING*BYTES,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
    if (p==MAP_FAILED)fail("map");
    struct wl_shm_pool *pool=wl_shm_create_pool(shm,fd,RING*BYTES);close(fd);
    for (unsigned i=0;i<RING;i++) {
        slots[i].addr=(uint32_t *)(p+BYTES*i);
        slots[i].buf=wl_shm_pool_create_buffer(pool,i*BYTES,PX,PX,PX*4,WL_SHM_FORMAT_XRGB8888);
        wl_buffer_add_listener(slots[i].buf,&buf_listener,&slots[i]);
    }
    wl_shm_pool_destroy(pool);
    surface=wl_compositor_create_surface(compositor);
    layer=zwlr_layer_shell_v1_get_layer_surface(shell,surface,NULL,ZWLR_LAYER_SHELL_V1_LAYER_BOTTOM,"eyelinux-lab");
    zwlr_layer_surface_v1_add_listener(layer,&role_listener,NULL);
    zwlr_layer_surface_v1_set_size(layer,LEN,LEN);
    zwlr_layer_surface_v1_set_anchor(layer,ZWLR_LAYER_SURFACE_V1_ANCHOR_BOTTOM|ZWLR_LAYER_SURFACE_V1_ANCHOR_RIGHT);
    zwlr_layer_surface_v1_set_margin(layer,0,16,16,0);
    zwlr_layer_surface_v1_set_keyboard_interactivity(layer,ZWLR_LAYER_SURFACE_V1_KEYBOARD_INTERACTIVITY_NONE);
    zwlr_layer_surface_v1_set_exclusive_zone(layer,0);
    wl_surface_set_buffer_scale(surface,2);
    struct wl_region *empty=wl_compositor_create_region(compositor);
    wl_surface_set_input_region(surface,empty);wl_region_destroy(empty);
    wl_surface_commit(surface);
    if (wl_display_roundtrip(conn)<0 || !mapped)fail("layer configure");
}
static unsigned setup_work(void) {
    if (kind==4)return 0;
    Info info={0};
    gpu=open_device(&info,false,false);
    uint32_t check=0;
    for(unsigned k=0;k<TILES;k++) {
        mapped_gpu[k]=info.mapping+k*allocation(WORDS)/sizeof(uint32_t);
        for(unsigned v=0;v<2;v++){
            reference[v][k]=malloc(allocation(WORDS));
            if (!reference[v][k])fail("reference");
            check=check*16777619u^prepare(reference[v][k],WORDS,k,v);
        }
        oracle(mapped_gpu[k],WORDS,tile_params(WORDS,k,0),0);
    }
    launch(gpu,BATCH,WORDS,1,TILES);
    for(unsigned k=0;k<TILES;k++)verify(reference[1][k],mapped_gpu[k],WORDS);
    return check;
}
static void work(Record *v) {
    if (!gpu)return;
    unsigned parity=commits%2;
    if (kind!=3)for(unsigned k=0;k<TILES;k++)memcpy(mapped_gpu[k]+GUARD,reference[parity][k]+GUARD,MAX_BYTES);
    v->t=launch(gpu,kind==0?MANY:kind==1?FINAL:BATCH,WORDS,parity,TILES);
    for (unsigned k=0;k<TILES;k++)for(unsigned j=1;j<=STEPS;j++){
        size_t off=j*(WORDS+2*GUARD)+GUARD,pos=off+(commits*73u+j*191u+k)%WORDS;
        uint32_t *a=mapped_gpu[k],*b=reference[parity][k];
        if (a[pos]!=b[pos]||a[off-1]!=b[off-1]||a[off+WORDS]!=b[off+WORDS])fail("wrong stage");
    }
}
static void send_one(void) {
    if (commits>=MAX_ROWS)fail("excess callbacks");
    Slot *s=NULL;
    for(unsigned i=0;i<RING;i++)if (!slots[i].busy){s=&slots[i];break;}
    if (!s)fail("buffer release stalled");
    Record *v=rows+commits;
    v->begin=ns(CLOCK_MONOTONIC);
    work(v);
    v->work=ns(CLOCK_MONOTONIC);
    // Move a muted single-pixel marker. The compute checks are separate from rendering.
    for(unsigned j=0;j<PX*PX;j++)s->addr[j]=j==commits%(PX*PX)?0xff405057:0xff293339;
    s->busy=true;
    wl_surface_attach(surface,s->buf,0,0);wl_surface_damage_buffer(surface,0,0,PX,PX);
    struct wp_presentation_feedback *f=wp_presentation_feedback(presentation,surface);
    wp_presentation_feedback_add_listener(f,&feedback_listener,v);
    if(schedule==FRAME) {
        if(frame)fail("outstanding callback");
        ready_for_frame=false;
        frame=wl_surface_frame(surface);
        wl_callback_add_listener(frame,&tick_listener,NULL);
    }
    v->commit=ns(CLOCK_MONOTONIC);
    wl_surface_commit(surface);
    if(wl_display_flush(conn)<0 && errno!=EAGAIN)fail("commit flush");
    commits++;
}
static void pump(uint64_t until_ns){
    while(wl_display_prepare_read(conn)!=0)
        if(wl_display_dispatch_pending(conn)<0)fail("pending");
    struct pollfd pfd={.fd=wl_display_get_fd(conn),.events=POLLIN};
    if (wl_display_flush(conn)<0){
        if (errno!=EAGAIN)fail("flush");
        pfd.events|=POLLOUT;
    }
    uint64_t ts=ns(CLOCK_MONOTONIC);
    uint64_t period=until_ns>ts?until_ns-ts:0;
    struct timespec wait={.tv_sec=period/second,.tv_nsec=period%second};
    int n=ppoll(&pfd,1,&wait,NULL);
    if(n>0 && (pfd.revents&POLLIN)){
        if(wl_display_read_events(conn)<0)fail("read");
    } else wl_display_cancel_read(conn);
    if(n<0 || (pfd.revents&(POLLERR|POLLHUP|POLLNVAL)))fail("poll");
    if(wl_display_dispatch_pending(conn)<0)fail("dispatch");
}
static void measure(void){
    uint64_t start=ns(CLOCK_MONOTONIC),end=start+DURATION*second,cpu=ns(CLOCK_PROCESS_CPUTIME_ID);
    puts("{\"event\":\"start\"}");fflush(stdout);
    ready_for_frame=true;
    unsigned index=0;
    while(ns(CLOCK_MONOTONIC)<end){
        uint64_t next=end;
        if(schedule==TIMER){
            next=start+index*second/FPS;
            if(ns(CLOCK_MONOTONIC)>=next){
                if(ns(CLOCK_MONOTONIC)>=start+(index+1)*second/FPS)missed++;
                else send_one();
                index++;
                next=start+index*second/FPS;
            }
        }else if((schedule==FRAME && ready_for_frame)||!commits)send_one();
        pump(next);
    }
    cpu=ns(CLOCK_PROCESS_CPUTIME_ID)-cpu;
    uint64_t stop=ns(CLOCK_MONOTONIC);
    puts("{\"event\":\"end\"}");fflush(stdout);
    while(responses<commits && ns(CLOCK_MONOTONIC)<stop+second)pump(stop+second);
    if(frame)wl_callback_destroy(frame);
    zwlr_layer_surface_v1_destroy(layer);wl_surface_destroy(surface);
    if(wl_display_roundtrip(conn)<0)fail("unmap");
    if(!commits || responses!=commits || (schedule!=STILL && commits<120))fail("missing feedback");
    gate("done\n");
    if(gpu)for(unsigned k=0;k<TILES;k++)verify(reference[(commits-1)%2][k],mapped_gpu[k],WORDS);
    for(unsigned i=0;i<commits;i++){
        Record *v=rows+i;
        printf("{\"i\":%u,\"start\":%lu,\"work\":%lu,\"commit\":%lu,\"shown\":%lu,\"seq\":%lu,"
               "\"flags\":%u,\"period\":%u,\"lost\":%u,\"encode\":%lu,\"submit\":%lu,\"wait\":%lu}\n",
               i,v->begin,v->work,v->commit,v->shown,v->seq,v->flags,v->refresh,(unsigned)v->lost,
               v->t.encode,v->t.submit,v->t.wait);
    }
    printf("{\"event\":\"complete\",\"start\":%lu,\"end\":%lu,\"cpu_ns\":%lu,\"commits\":%u,\"missed\":%u}\n",
           start,stop,cpu,commits,missed);fflush(stdout);
}
int main(int argc,char **argv){
    if(argc==2 && !strcmp(argv[1],"--smoke"))return run_tiles(argc,argv);
    if(argc==2 && !strcmp(argv[1],"--capabilities")){
        bind_globals();wl_display_disconnect(conn);
        puts("Wayland compositor, non-interactive layer and monotonic presentation feedback available.");
        return 0;
    }
    if(argc!=4 || strcmp(argv[3],"--gate") || !getenv("LAB_QUIET"))fail("use the AC controller");
    if(!strcmp(argv[1],"timer"))schedule=TIMER;
    else if(!strcmp(argv[1],"frame"))schedule=FRAME;
    else if(!strcmp(argv[1],"still"))schedule=STILL;
    else fail("unknown clock");
    while(kind<4 && strcmp(argv[2],variants[kind]))kind++;
    if((kind==4 && strcmp(argv[2],"passive"))||(kind!=4 && schedule==STILL))fail("unknown load");
    unsigned check=setup_work();
    bind_globals();make_marker();
    printf("{\"event\":\"ready\",\"drive\":\"%s\",\"mode\":\"%s\",\"check\":%u,"
           "\"fixture\":\"" FIXTURE_SHA256 "\"}\n",argv[1],argv[2],check);fflush(stdout);
    gate("go\n");
    measure();wl_display_disconnect(conn);
    if(gpu){
        close_device(gpu);
        for(unsigned k=0;k<TILES;k++)for(unsigned v=0;v<2;v++)free(reference[v][k]);
    }
    return ferror(stdout)!=0;
}
