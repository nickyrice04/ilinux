/* Keeps one CPU busy and touches no memory. Stands in for the fabric vote in timing runs. spin CPU */
#define _GNU_SOURCE
#include <sched.h>
#include <stdint.h>
#include <stdlib.h>
int main(int c,char**v){cpu_set_t s;CPU_ZERO(&s);CPU_SET(c>1?atoi(v[1]):12,&s);sched_setaffinity(0,sizeof s,&s);for(volatile uint64_t x=1;;)x=x*6364136223846793005ULL+1;}
