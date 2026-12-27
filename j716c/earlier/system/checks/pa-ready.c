/* A bounded example of a blocking PulseAudio desktop client. Lab only. */
#define _POSIX_C_SOURCE 200809L
#include <math.h>
#include <pulse/simple.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

static void event(const char *name) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t) || printf("%s %lld.%09ld\n",name,(long long)t.tv_sec,t.tv_nsec)<0 || fflush(stdout))
        _exit(7);
}

int main(void) {
    if (!getenv("PULSE_SERVER") || strcmp(getenv("PULSE_SERVER"),"unix:/run/user/pulse/native") ||
        !getenv("PULSE_CLIENTCONFIG") || strcmp(getenv("PULSE_CLIENTCONFIG"),"/output/pulse-client.conf") ||
        access("/dev/snd",F_OK)==0 || access("/run/user/1000",F_OK)==0 || access("/sys/class",F_OK)==0)
        return 2;
    const pa_sample_spec ss={ PA_SAMPLE_S16LE,48000,2 };
    const pa_buffer_attr attr={ (uint32_t)-1,19200,(uint32_t)-1,(uint32_t)-1,(uint32_t)-1 };
    int err=0;
    event("start");
    pa_simple *s=pa_simple_new(NULL,"lab-known",PA_STREAM_PLAYBACK,NULL,"known",&ss,NULL,&attr,&err);
    if(!s) return 3;
    event("open");
    for (int i=0; i<900; ++i) {
        int16_t buf[960];
        for (int j=0; j<480; ++j)
            buf[2*j]=buf[2*j+1]=(int16_t)(7800*sin(6.283185307179586*997.0*(480*i+j)/48000.));
        if (pa_simple_write(s,buf,sizeof(buf),&err)<0) return 4;
        if (i==0) event("first");
        if (i==39) event("steady");
        if (i==99) event("second");
    }
    pa_simple_free(s);
    return 0;
}
