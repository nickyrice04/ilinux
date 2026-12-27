// Equal work version of benchmarks/src/glbench.c. Verify the entire final buffer.
// No display surface, screen capture or window.
#define main old_duration_main
#include "glbench.c"
#undef main
#include <inttypes.h>
#include <openssl/evp.h>
#include <math.h>

static int cmp(const void *a,const void*b) {
    double x=*(const double*)a,y=*(const double*)b;
    return (x>y)-(x<y);
}
static void digest(unsigned char *data,int n) {
    unsigned char out[32];
    unsigned count;
    if(!EVP_Digest(data,(size_t)n,out,&count,EVP_sha256(),NULL) || count!=32)die("digest");
    for(unsigned j=0;j<count;j++)printf("%02x",out[j]);
}
static double clockseconds(clockid_t clock) {
    struct timespec ts;
    if(clock_gettime(clock,&ts))die("clock");
    return ts.tv_sec+ts.tv_nsec*1e-9;
}
int main(int argc,char **argv) {
    if(argc!=3)return 2;
    int sets=atoi(argv[2]);
    if(sets<1 || sets>6000)return 3;
    ctx_init();
    const char *renderer=(const char *)glGetString(GL_RENDERER);
    if(!renderer || !strstr(renderer,"Apple") || strstr(renderer,"llvmpipe") ||
       strstr(renderer,"softpipe") || strstr(renderer,"lavapipe")) die("hardware required");
    target_init();
    glClearColor(0,0,0,0);glClear(GL_COLOR_BUFFER_BIT);
    struct xfer_arg x={0};
    struct draws_arg d={0};
    step_fn task=NULL;
    void* arg=NULL;
    int batch=1;
    if(!strcmp(argv[1],"draws")){
        d.p=program(VS,FS_FLAT);d.per_frame=10000;
        glUseProgram(d.p);set_quad(d.p,.01f,.01f,0,0);
        glUniform4f(glGetUniformLocation(d.p,"col"),1,1,1,1);
        d.off=glGetUniformLocation(d.p,"offset");
        arg=&d;task=draws_frame;
    } else if(!strcmp(argv[1],"upload")){
        x.tw=2048;x.th=2048;
        x.buf=malloc(4*x.tw*x.th);if(!x.buf)die("allocation");
        memset(x.buf,0x5a,4*x.tw*x.th);
        GLuint program_id=program(VS,FS_TEX);
        glUseProgram(program_id);set_quad(program_id,.05f,.05f,0,0);
        glGenTextures(1,&x.tex);glBindTexture(GL_TEXTURE_2D,x.tex);
        glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA8,x.tw,x.th,0,GL_RGBA,GL_UNSIGNED_BYTE,NULL);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_NEAREST);
        arg=&x;task=upload_step;batch=4;
    } else if(!strcmp(argv[1],"readback")){
        glClearColor(.2f,.4f,.6f,1.0f);glClear(GL_COLOR_BUFFER_BIT);
        x.tw=W<2048?W:2048;x.th=H<2048?H:2048;
        x.buf=malloc(4*x.tw*x.th);if(!x.buf)die("allocation");
        glBindFramebuffer(GL_FRAMEBUFFER,fbo);
        arg=&x;task=readback_step;batch=2;
    } else if(!strcmp(argv[1],"fill")){
        GLuint program_id=program(VS,FS_FLAT);
        glUseProgram(program_id);set_quad(program_id,1,1,0,0);
        glUniform4f(glGetUniformLocation(program_id,"col"),.2f,.4f,.6f,.5f);
        glEnable(GL_BLEND);glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);
        task=draw_full;batch=16;
    } else return 4;
    double *times=calloc(sets,sizeof(*times));
    if(!times)die("samples");
    for(int i=0;i<batch;i++)task(arg);
    glFinish();
    if(glGetError()!=GL_NO_ERROR)die("warm-up");
    double origin=clockseconds(CLOCK_PROCESS_CPUTIME_ID);
    double start=now(),tick=start;
    for(int n=0;n<sets;n++){
        for(int j=0;j<batch;j++)task(arg);
        glFinish();
        double stop=now();
        times[n]=stop-tick;tick=stop;
    }
    double cpu=clockseconds(CLOCK_PROCESS_CPUTIME_ID)-origin;
    if(glGetError()!=GL_NO_ERROR)die("loop");
    int len=W*H*4;
    unsigned char *rgba=malloc(len);
    if(!rgba)die("allocation");
    glReadPixels(0,0,W,H,GL_RGBA,GL_UNSIGNED_BYTE,rgba);
    int active=0;
    for(int i=0;i<len;i+=4)active+=rgba[i+3]!=0;
    if(active==0 || glGetError()!=GL_NO_ERROR)die("empty or unreadable image");
    if(x.tex) {
        // The source increments its first byte just after each upload.
        unsigned char *pixels=malloc(4*x.tw*x.th);
        if(!pixels)die("allocation");
        glGetTexImage(GL_TEXTURE_2D,0,GL_RGBA,GL_UNSIGNED_BYTE,pixels);
        x.buf[0]--;
        if(glGetError()!=GL_NO_ERROR || memcmp(x.buf,pixels,4*x.tw*x.th))die("texture");
        free(pixels);
    } else if(x.buf) {
        for(int y=0;y<x.th;y++)if(memcmp(x.buf+y*x.tw*4,rgba+y*W*4,x.tw*4))die("readback");
    }
    qsort(times,sets,sizeof(double),cmp);
    printf("{\"what\":\"%s\",\"gpu\":\"%s\",\"sets\":%d,\"batch\":%d,\"cpu\":%.9f,"
           "\"elapsed\":%.9f,\"active\":%d,\"median_ms\":%.7f,\"p99_ms\":%.7f,\"worst\":%.7f,"
           "\"buffer\":\"",argv[1],renderer,sets,batch,cpu,tick-start,active,
           1e3*times[sets/2],1e3*times[(sets*99+99)/100-1],1e3*times[sets-1]);
    digest(rgba,len);
    printf("\",\"transfer\":\"");
    if(x.buf)digest(x.buf,x.tw*x.th*4);
    puts("\"}");
    free(times);free(rgba);free(x.buf);
    return fflush(stdout)||ferror(stdout);
}
