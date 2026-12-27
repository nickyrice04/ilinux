/* SPDX-License-Identifier: MIT
 * No surface or input requests. One sync with the live compositor per period.
 */
#define _POSIX_C_SOURCE 200809L
#include <wayland-client.h>
#include <errno.h>
#include <inttypes.h>
#include <time.h>
#include <stdlib.h>
#include <stdio.h>

static uint64_t now(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC,&t)) exit(12);
    return t.tv_sec*UINT64_C(1000000000)+t.tv_nsec;
}
static void until(uint64_t t){
    struct timespec ts={.tv_sec=t/1000000000,.tv_nsec=t%1000000000};
    int e;
    do { e=clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&ts,NULL); } while(e==EINTR);
    if(e)exit(13);
}
int main(int argc,char **argv) {
    if(argc!=3)return 1;
    int hz=atoi(argv[1]),seconds=atoi(argv[2]);
    if((hz!=120 && hz!=240) || seconds<1 || seconds>18)return 2;
    int n=seconds*hz,miss=0,skipped=0;
    uint64_t *stamp=calloc(n*2,sizeof(*stamp));
    if(!stamp)return 3;
    struct wl_display *d=wl_display_connect(NULL);
    if(!d || wl_display_roundtrip(d)<0)return 4;
    uint64_t start=now()+50000000;
    printf("{\"start\":%"PRIu64",\"hz\":%d,\"seconds\":%d}\n",start,hz,seconds);
    fflush(stdout);
    for(int i=0;i<n;i++){
        uint64_t target=start+UINT64_C(1000000000)*i/hz;
        uint64_t due=start+UINT64_C(1000000000)*(i+1)/hz;
        until(target);
        uint64_t ready=now();
        if(ready>=due) { skipped++; continue; }
        if(wl_display_roundtrip(d)<0)return 5;
        uint64_t done=now();
        stamp[i*2]=ready-start;
        stamp[i*2+1]=done-start;
        if(done>due)miss++;
    }
    until(start+UINT64_C(1000000000)*seconds);
    if(wl_display_get_error(d)!=0)return 6;
    wl_display_disconnect(d);
    printf("{\"miss\":%d,\"skipped\":%d,\"times\":[",miss,skipped);
    for(int i=0;i<n;i++)printf("%s[%"PRIu64",%"PRIu64"]",i?",":"",stamp[i*2],stamp[i*2+1]);
    puts("]}");
    free(stamp);
    return fflush(stdout)||ferror(stdout);
}
