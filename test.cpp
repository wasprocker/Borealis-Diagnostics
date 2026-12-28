#include <cassert>
#include <cstdio>
#include "protocol.h"
int main() {
    for(int s=1;s<=255;s++) {
        assert((priorityOf((Octet)s)==NOT_RUN)==((s&0xAF)==0));
    }
    assert(priorityOf(0x80)<priorityOf(1));
    assert(priorityOf(0x09)<priorityOf(0x08));
    assert(priorityOf(0x02)<priorityOf(0x20));
    Octet b[MAX_FRAME]={};
    int v=0;
    assert(request(-3,b)==0 && request(COUNT,b)==0);
    assert(request(-1,b)==15 && word(b+2)==5 && word(b+8)==0xE80);
    put(b+2,6); put(b+6,9); b[12]=16;
    assert(parse(-1,b,17,v)==RouteOK);
    b[12]=4; assert(parse(-1,b,17,v)==Denied && v==4);
    b[9]=1; assert(parse(-1,b,17,v)==Invalid);
    assert(request(-2,b)==10 && word(b+2)==8);
    put(b+2,7); put(b+6,0); assert(parse(0,b,8,v)==Alive);
    const int targets[]={0x1630,0x1632,0x1a01,0x1801,0x1a11,0x1631,0x1a01,0x1a01,0x1a01,0x1632,0x1630,0x1a11,0x1801,0x1a01};
    const int ids[]={0x40cd,0x4028,0x417e,0xda3b,0x341,0x9843,0xd903,0x4090};
    for(int i=0;i<COUNT;i++) {
        assert(request(i,b)==15 && word(b+2)==0x8001 && word(b+8)==0xE80 && word(b+10)==(unsigned)targets[i]);
        assert(b[12]==(i<6?0x19:0x22) && word(b+13)==(unsigned)(i<6?0x02ff:ids[i-6]));
        put(b+8,targets[i]);put(b+10,0xE80);
        b[12]+=0x40;
        int n=15+plan[i].bytes;
        put(b+6,n-8);
        if(i<6) {
            assert(parse(i,b,n,v)==Codes && !v);
            put(b+6,11); b[15]=0x12;b[16]=0x34;b[17]=0x56;b[18]=9;
            assert(parse(i,b,19,v)==Codes && v==1);
            b[14]=1; assert(parse(i,b,19,v)==Invalid);
            b[18]=0; assert(parse(i,b,19,v)==Invalid);
            b[18]=1; assert(parse(i,b,19,v)==Codes && v==1);
            put(b+6,10); assert(parse(i,b,18,v)==Invalid);
        } else {
            b[15]=1; b[16]=52;
            assert(parse(i,b,n,v)==Reading && v==(n==17?308:1));
            b[14]^=1; assert(parse(i,b,n,v)==Invalid);
        }
        put(b+6,7); b[12]=0x7f;b[13]=i<6?0x19:0x22;b[14]=0x78;
        assert(parse(i,b,15,v)==Pending);
        b[14]=0x31; assert(parse(i,b,15,v)==Negative && v==49);
        put(b+2,0x8003); assert(parse(i,b,15,v)==Rejected);
        b[9]^=1; assert(parse(i,b,15,v)==Invalid);
        for(int k=0;k<15;k++) assert(parse(i,b,k,v)==Invalid);
        put(b+6,0xffff); assert(frameSize(b)==-1);
        b[1]=0; assert(frameSize(b)==-1);
    }
    puts("Pass: fixed request list, routing, DTC, data, refusal, pending, mismatch and malformed frames");
}
