/* Read-only-ish probe: query and (for this process only) request the Apple TSO memory model.
   Affects only the calling thread/process. Prints results as JSON. */
#include <stdio.h>
#include <errno.h>
#include <string.h>
#include <sys/prctl.h>
#ifndef PR_GET_MEM_MODEL
#define PR_GET_MEM_MODEL 0x6d4d444c
#endif
#ifndef PR_SET_MEM_MODEL
#define PR_SET_MEM_MODEL 0x4d4d444c
#endif
int main(void){
  errno=0; int g=prctl(PR_GET_MEM_MODEL,0,0,0,0); int ge=errno;
  errno=0; int s=prctl(PR_SET_MEM_MODEL,1,0,0,0); int se=errno;
  errno=0; int g2=prctl(PR_GET_MEM_MODEL,0,0,0,0); int ge2=errno;
  printf("{\"get\":%d,\"get_errno\":\"%s\",\"set_tso\":%d,\"set_errno\":\"%s\",\"get_after\":%d,\"get_after_errno\":\"%s\"}\n",
    g,ge?strerror(ge):"",s,se?strerror(se):"",g2,ge2?strerror(ge2):"");
  return 0;
}
