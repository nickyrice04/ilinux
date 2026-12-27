/* Times the encoder alone. Frames are placed in the driver's buffers once, before the clock starts, and are
 * then queued again and again, so neither frame generation nor colour conversion is in the numbers.
 * Uses only the normal V4L2 interface.   avebench -d /dev/videoN -s 1920x1080 -i frames.nv12 -n 600 -q 8 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/videodev2.h>
#include <poll.h>
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#ifndef V4L2_CID_APPLE_AVE_PRIORITIZE_SPEED
#define V4L2_CID_APPLE_AVE_PRIORITIZE_SPEED 0
#endif
#define OUTQ V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE
#define CAPQ V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE
#define MAXF 20000
static int fd;
static double now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec+t.tv_nsec*1e-9;}
static void die(const char*w){fprintf(stderr,"%s: %s\n",w,strerror(errno));exit(2);}
static int xio(unsigned long r,void*a){int e;do e=ioctl(fd,r,a);while(e<0&&errno==EINTR);return e;}
static volatile int stop;
static void*spin(void*a){ /* keeps one CPU busy, touching no memory beyond its stack */
  cpu_set_t s;CPU_ZERO(&s);CPU_SET((int)(intptr_t)a,&s);sched_setaffinity(0,sizeof s,&s);
  volatile uint64_t x=1;while(!stop)for(int i=0;i<4096;i++)x=x*6364136223846793005ULL+1;return 0;}
static int ctrl(uint32_t id,int v,const char*n,int must){struct v4l2_control c={id,v};
  if(xio(VIDIOC_S_CTRL,&c)<0){if(must)die(n);fprintf(stderr,"note: %s=%d not taken: %s\n",n,v,strerror(errno));return -1;}return 0;}
static double tq[MAXF],td[MAXF];static uint32_t len[MAXF];
int main(int c,char**v){
  const char*dev=0,*in=0,*out=0;int W=1920,H=1080,n=600,q=8,gop=30,bf=0,hevc=0,speed=-1,rate=10000000,fps=30,mode=-1,p010=0,prof=-1;
  int spins[8],ns=0,o;
  while((o=getopt(c,v,"d:s:i:n:q:g:b:cr:f:p:S:o:m:TP:"))>0)switch(o){
    case'd':dev=optarg;break;case's':sscanf(optarg,"%dx%d",&W,&H);break;case'i':in=optarg;break;case'n':n=atoi(optarg);break;
    case'q':q=atoi(optarg);break;case'g':gop=atoi(optarg);break;case'b':bf=atoi(optarg);break;case'c':hevc=1;break;
    case'r':rate=atoi(optarg);break;case'f':fps=atoi(optarg);break;case'p':speed=atoi(optarg);break;
    case'S':if(ns<8)spins[ns++]=atoi(optarg);break;case'o':out=optarg;break;case'm':mode=atoi(optarg);break;case'T':p010=1;break;
    case'P':prof=atoi(optarg);break;default:return 2;}
  if(!dev||!in||n<1||n>MAXF)return fprintf(stderr,"usage\n"),2;
  fd=open(dev,O_RDWR|O_NONBLOCK|O_CLOEXEC);if(fd<0)die("open");
  struct v4l2_capability cap;if(xio(VIDIOC_QUERYCAP,&cap)<0||strcmp((char*)cap.driver,"apple-ave"))return fprintf(stderr,"not the encoder\n"),2;
  struct v4l2_format f={.type=CAPQ};f.fmt.pix_mp.width=W;f.fmt.pix_mp.height=H;f.fmt.pix_mp.num_planes=1;
  f.fmt.pix_mp.pixelformat=hevc?V4L2_PIX_FMT_HEVC:V4L2_PIX_FMT_H264;if(xio(VIDIOC_S_FMT,&f)<0)die("S_FMT capture");
  f=(struct v4l2_format){.type=OUTQ};f.fmt.pix_mp.width=W;f.fmt.pix_mp.height=H;f.fmt.pix_mp.num_planes=1;
  f.fmt.pix_mp.pixelformat=p010?V4L2_PIX_FMT_P010:V4L2_PIX_FMT_NV12;if(xio(VIDIOC_S_FMT,&f)<0)die("S_FMT output");
  int stride=f.fmt.pix_mp.plane_fmt[0].bytesperline,rows=f.fmt.pix_mp.height,bpp=p010?2:1;
  if((int)f.fmt.pix_mp.width!=W||rows!=H)return fprintf(stderr,"size refused: %ux%d\n",f.fmt.pix_mp.width,rows),2;
  struct v4l2_streamparm sp={.type=OUTQ};sp.parm.output.timeperframe=(struct v4l2_fract){1,fps};xio(VIDIOC_S_PARM,&sp);
  ctrl(V4L2_CID_MPEG_VIDEO_BITRATE,rate,"bitrate",1);ctrl(V4L2_CID_MPEG_VIDEO_GOP_SIZE,gop,"gop",1);
  ctrl(V4L2_CID_MPEG_VIDEO_B_FRAMES,bf,"bframes",1);
  if(mode>=0)ctrl(V4L2_CID_MPEG_VIDEO_BITRATE_MODE,mode,"mode",1);
  if(prof>=0)ctrl(V4L2_CID_MPEG_VIDEO_H264_PROFILE,prof,"profile",1);
  if(speed>=0){struct v4l2_queryctrl qc={.id=V4L2_CTRL_FLAG_NEXT_CTRL};int done=0;
    while(xio(VIDIOC_QUERYCTRL,&qc)==0){if(!strcmp((char*)qc.name,"Prioritize Speed Over Quality"))done=!ctrl(qc.id,speed,"speed",1);qc.id|=V4L2_CTRL_FLAG_NEXT_CTRL;}
    if(!done)return fprintf(stderr,"no speed control\n"),2;}
  struct v4l2_requestbuffers rq={.count=16,.type=OUTQ,.memory=V4L2_MEMORY_MMAP};if(xio(VIDIOC_REQBUFS,&rq)<0)die("REQBUFS output");int no=rq.count;
  rq=(struct v4l2_requestbuffers){.count=16,.type=CAPQ,.memory=V4L2_MEMORY_MMAP};if(xio(VIDIOC_REQBUFS,&rq)<0)die("REQBUFS capture");int nc=rq.count;
  uint8_t*op[32],*cp[32];uint32_t osz=0;
  for(int k=0;k<2;k++)for(int i=0;i<(k?nc:no);i++){struct v4l2_plane pl={0};struct v4l2_buffer b={.index=i,.type=k?CAPQ:OUTQ,.memory=V4L2_MEMORY_MMAP,.length=1};b.m.planes=&pl;
    if(xio(VIDIOC_QUERYBUF,&b)<0)die("QUERYBUF");void*m=mmap(0,pl.length,PROT_READ|PROT_WRITE,MAP_SHARED,fd,pl.m.mem_offset);if(m==MAP_FAILED)die("mmap");
    if(k)cp[i]=m;else op[i]=m,osz=pl.length;}
  FILE*fi=fopen(in,"rb");if(!fi)die(in);int have=0;size_t chroma=(size_t)stride*((H+0));
  for(int i=0;i<no;i++){ /* the driver wants chroma right after H luma lines at this stride */
    int bad=0;for(int y=0;y<H&&!bad;y++)bad=fread(op[i]+(size_t)y*stride,1,W*bpp,fi)!=(size_t)W*bpp;
    for(int y=0;y<H/2&&!bad;y++)bad=fread(op[i]+chroma+(size_t)y*stride,1,W*bpp,fi)!=(size_t)W*bpp;if(bad)break;have++;}
  fclose(fi);if(have<1)return fprintf(stderr,"no frames\n"),2;if(q>have)q=have;
  FILE*fo=out?fopen(out,"wb"):0;
  for(int i=0;i<nc;i++){struct v4l2_plane pl={0};struct v4l2_buffer b={.index=i,.type=CAPQ,.memory=V4L2_MEMORY_MMAP,.length=1};b.m.planes=&pl;if(xio(VIDIOC_QBUF,&b)<0)die("QBUF capture");}
  pthread_t th[8];for(int i=0;i<ns;i++)pthread_create(&th[i],0,spin,(void*)(intptr_t)spins[i]);
  if(ns)usleep(150000);
  double t0=now();int t=CAPQ;if(xio(VIDIOC_STREAMON,&t)<0)die("STREAMON capture");t=OUTQ;if(xio(VIDIOC_STREAMON,&t)<0)die("STREAMON output");
  double ts=now();int sent=0,got=0,infl=0,stopped=0,last=0;char busy[32]={0};uint64_t bytes=0;
  while(!last){
    while(sent<n&&infl<q){int i=sent%have;if(busy[i])break;struct v4l2_plane pl={.bytesused=osz};struct v4l2_buffer b={.index=i,.type=OUTQ,.memory=V4L2_MEMORY_MMAP,.length=1};
      b.m.planes=&pl;b.timestamp.tv_sec=sent/1000;b.timestamp.tv_usec=(sent%1000)*1000;tq[sent]=now();if(xio(VIDIOC_QBUF,&b)<0)die("QBUF output");busy[i]=1;sent++;infl++;}
    if(sent==n&&!stopped){struct v4l2_encoder_cmd e={.cmd=V4L2_ENC_CMD_STOP};if(xio(VIDIOC_ENCODER_CMD,&e)<0)die("STOP");stopped=1;}
    struct pollfd p={fd,POLLIN|POLLOUT,0};if(infl<q&&sent<n)p.events=POLLIN|POLLOUT;else p.events=POLLIN|POLLOUT;
    int r=poll(&p,1,6000);if(r<=0)return fprintf(stderr,"no answer after %d of %d frames\n",got,n),3;
    for(;;){struct v4l2_plane pl={0};struct v4l2_buffer b={.type=OUTQ,.memory=V4L2_MEMORY_MMAP,.length=1};b.m.planes=&pl;if(xio(VIDIOC_DQBUF,&b)<0){if(errno==EAGAIN||errno==EPIPE)break;die("DQBUF output");}busy[b.index]=0;}
    for(;;){struct v4l2_plane pl={0};struct v4l2_buffer b={.type=CAPQ,.memory=V4L2_MEMORY_MMAP,.length=1};b.m.planes=&pl;
      if(xio(VIDIOC_DQBUF,&b)<0){if(errno==EAGAIN)break;if(errno==EPIPE){last=1;break;}die("DQBUF capture");}
      if(b.flags&V4L2_BUF_FLAG_ERROR)return fprintf(stderr,"frame %d failed\n",got),3;
      if(pl.bytesused){int k=b.timestamp.tv_sec*1000+b.timestamp.tv_usec/1000;(void)k;if(got<MAXF){td[got]=now();len[got]=pl.bytesused;}got++;infl--;bytes+=pl.bytesused;if(fo)fwrite(cp[b.index],1,pl.bytesused,fo);}
      if(b.flags&V4L2_BUF_FLAG_LAST){last=1;break;}
      pl=(struct v4l2_plane){0};b.flags=0;b.length=1;b.m.planes=&pl;if(xio(VIDIOC_QBUF,&b)<0)die("QBUF capture");}
  }
  double te=now();stop=1;for(int i=0;i<ns;i++)pthread_join(th[i],0);if(fo)fclose(fo);
  if(got!=n)return fprintf(stderr,"%d of %d frames came back\n",got,n),3;
  /* steady state: from the 10th frame to the last, so firmware start-up is separate */
  int a=n>40?10:0;double st=(td[n-1]-td[a])/(n-1-a);static double dt[MAXF];int m=0;for(int i=a+1;i<n;i++)dt[m++]=td[i]-td[i-1];
  for(int i=1;i<m;i++){double x=dt[i];int j=i;while(j&&dt[j-1]>x){dt[j]=dt[j-1];j--;}dt[j]=x;}
  double lat=0;for(int i=a;i<n;i++)lat+=td[i]-tq[i];
  printf("{\"codec\":\"%s\",\"size\":\"%dx%d\",\"frames\":%d,\"depth\":%d,\"bframes\":%d,\"speed\":%d,\"spinning_cpus\":%d,\"start_ms\":%.2f,\"first_frame_ms\":%.2f,"
         "\"ms_per_frame\":%.4f,\"p50_ms\":%.4f,\"p99_ms\":%.4f,\"fps\":%.1f,\"mean_latency_ms\":%.3f,\"whole_s\":%.4f,\"mbps\":%.3f,\"mb_per_s\":%.0f}\n",
         hevc?"hevc":"h264",W,H,n,q,bf,speed,ns,(ts-t0)*1e3,(td[0]-ts)*1e3,st*1e3,m?dt[m/2]*1e3:0,m?dt[m*99/100]*1e3:0,1/st,lat/(n-a)*1e3,te-t0,bytes*8.0*fps/n/1e6,(double)((W+15)/16)*((H+15)/16)/st);
  return 0;}
