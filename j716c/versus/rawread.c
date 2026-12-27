// Random 4 KiB reads from a block device for 2 s, one at a time. Opens it read-only.
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>
static double now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1e6+t.tv_nsec/1e3;}
static int cmp(const void*a,const void*b){double x=*(double*)a,y=*(double*)b;return x<y?-1:x>y;}
int main(int c,char**v){int fd=open(v[1],O_RDONLY|O_DIRECT);if(fd<0){perror("open");return 1;}off_t n=lseek(fd,0,SEEK_END)/16384;void*b;posix_memalign(&b,16384,16384);static double l[200000];int i=0;unsigned long s=88172645463325252UL;double t0=now(),t=t0;
while(t-t0<2e6&&i<200000){s^=s<<13;s^=s>>7;s^=s<<17;if(pread(fd,b,4096,(off_t)(s%n)*16384)!=4096){perror("read");return 1;}double u=now();l[i++]=u-t;t=u;}
qsort(l,i,sizeof*l,cmp);printf("{\"MB_per_s\":%.1f,\"lat_us_p50\":%.1f,\"lat_us_p99\":%.1f}\n",i*4096/(t-t0),l[i/2],l[i*99/100]);}
