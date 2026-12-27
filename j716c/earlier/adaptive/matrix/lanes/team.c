// SPDX-License-Identifier: MIT
// Reuse the original kernel and per-call runner. Keep a bounded team asleep
// between matrix products. No spin loop and no global or exported team.
#define _GNU_SOURCE
#include <sched.h>
#include "batch.c"
#include <unistd.h>

#define PUBLIC __attribute__((visibility("default")))
struct team {
    pthread_t child[18];
    pthread_mutex_t gate;
    pthread_cond_t work, complete;
    struct job *job;
    uint64_t generation;
    pid_t owner;
    unsigned count, left;
    int stop, spread;
};
// J716c has three groups of six. Never change the caller's own placement
// or widen a restricted mask. Use only the worker threads in spread mode.
static const int lanes[]={2,8,15,4,9,16,3,11,14,0,10,17,5,6,13,1,7,12};
static int permitted(unsigned workers) {
    cpu_set_t mask;
    CPU_ZERO(&mask);
    if(sched_getaffinity(0,sizeof mask,&mask)) return 0;
    for(unsigned k=0;k<workers;k++) if(!CPU_ISSET(lanes[k],&mask))return 0;
    return 1;
}

static void *member(void *arg) {
    struct team *t=arg;
    uint64_t seen=0;
    pthread_mutex_lock(&t->gate);
    for(;;) {
        while(!t->stop && seen==t->generation)
            pthread_cond_wait(&t->work,&t->gate);
        if(t->stop) break;
        struct job *q=t->job;
        seen=t->generation;
        pthread_mutex_unlock(&t->gate);
        run(q);
        pthread_mutex_lock(&t->gate);
        if(--t->left==0) pthread_cond_signal(&t->complete);
    }
    pthread_mutex_unlock(&t->gate);
    return NULL;
}

// Only the creating process can join these threads. The Python handle
// serializes all entries including close. No arrays are retained between calls.
PUBLIC void team_drop(struct team *t) {
    if(!t || t->owner!=getpid())return;
    pthread_mutex_lock(&t->gate);
    t->stop=1;
    pthread_cond_broadcast(&t->work);
    pthread_mutex_unlock(&t->gate);
    for(unsigned k=0;k<t->count;k++) if(pthread_join(t->child[k],NULL))abort();
    pthread_cond_destroy(&t->complete);
    pthread_cond_destroy(&t->work);
    pthread_mutex_destroy(&t->gate);
    free(t);
}
static int start_member(struct team *t) {
    pthread_t *tid=t->child+t->count;
    if(!t->spread)return pthread_create(tid,NULL,member,t);
    cpu_set_t allowed;
    CPU_ZERO(&allowed);
    CPU_SET(lanes[t->count],&allowed);
    pthread_attr_t attr;
    if(pthread_attr_init(&attr))return -1;
    int status=pthread_attr_setaffinity_np(&attr,sizeof allowed,&allowed);
    if(!status)status=pthread_create(tid,&attr,member,t);
    pthread_attr_destroy(&attr);
    return status;
}
PUBLIC struct team *team_create(unsigned workers,int spread) {
    if(!workers || workers>18 || !available() || (spread && !permitted(workers)))return NULL;
    struct team *t=calloc(1,sizeof(*t));
    if(!t)return NULL;
    t->owner=getpid();
    t->spread=!!spread;
    if(pthread_mutex_init(&t->gate,NULL))goto mem;
    if(pthread_cond_init(&t->work,NULL))goto gate;
    if(pthread_cond_init(&t->complete,NULL))goto work;
    while(t->count < workers-(unsigned)!t->spread) {
        if(start_member(t)){
            team_drop(t);
            return NULL;
        }
        ++t->count;
    }
    return t;
work:
    pthread_cond_destroy(&t->work);
gate:
    pthread_mutex_destroy(&t->gate);
mem:
    free(t);
    return NULL;
}
PUBLIC int team_product(struct team *t,const float *a,const float *b,float *c,
                        unsigned m,unsigned n,unsigned k,unsigned batch,
                        int share_a,int share_b,unsigned workers) {
    if(!t || t->owner!=getpid() || workers!=t->count+(unsigned)!t->spread ||
       (t->spread && !permitted(workers)) || !a || !b || !c ||
       !m || !n || !k || m%32 || n%32 || k%16 || m>8192 || n>8192 || k>8192 ||
       !batch || batch>1048576 || (uint64_t)batch*m*n>(1ULL<<30)) return -1;
    unsigned rows=32*((m/32*batch+workers-1)/workers);
    unsigned strip=rows>256 ? 256 : rows;
    if(strip>m)strip=m;
    struct job q={.a=a,.b=b,.c=c,.m=m,.n=n,.k=k,.batch=batch,.share_a=share_a,
        .share_b=share_b,.strip=strip,.per=(m+strip-1)/strip,.next=0,.failed=0};
    if((batch*q.per==1 && !t->spread) || t->count==0){
        run(&q);
        return atomic_load(&q.failed);
    }
    pthread_mutex_lock(&t->gate);
    t->job=&q;
    t->left=t->count;
    ++t->generation;
    pthread_cond_broadcast(&t->work);
    if(!t->spread){
        pthread_mutex_unlock(&t->gate);
        run(&q);
        pthread_mutex_lock(&t->gate);
    }
    while(t->left) pthread_cond_wait(&t->complete,&t->gate);
    t->job=NULL;
    pthread_mutex_unlock(&t->gate);
    return atomic_load(&q.failed);
}
