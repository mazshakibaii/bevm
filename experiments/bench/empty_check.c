#include <string.h>
#include <stdio.h>
#include <time.h>
int main(){ int (*volatile f)(const void*,const void*,size_t)=memcmp; char ok[64]={0}; const void* p[2]={ok,(void*)1};
for(int k=0;k<2;k++){ struct timespec a,b; clock_gettime(CLOCK_MONOTONIC,&a); int s=0; for(int i=0;i<1000000;i++) s+=f(p[k],p[k],0); clock_gettime(CLOCK_MONOTONIC,&b);
printf("memcmp(%s, same, 0): %.1f ns\n",k?"0x1":"mapped",((b.tv_sec-a.tv_sec)*1e9+b.tv_nsec-a.tv_nsec)/1e6);} }
