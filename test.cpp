#include <cassert>
#include <cstdio>
#include "protocol.h"
int main() {
    assert(localProtocolTests()==31);
    for(int s=1;s<=255;s++) {
        assert((priorityOf((Octet)s)==NOT_RUN)==((s&0xAF)==0));
    }
    assert(priorityOf(0x80)<priorityOf(1));
    assert(priorityOf(0x09)<priorityOf(0x08));
    assert(priorityOf(0x02)<priorityOf(0x20));
    Octet b[MAX_FRAME]={};
    int v=0;
    assert(sizeof(powerRequest)==8 && word(powerRequest+2)==0x4003 && frameSize(powerRequest)==8);
    Octet power[10]={2,253,0x40,4,0,0,0,1,1,0};
    for(int n=0;n<=10;n++) assert(parseCheck(false,power,n,v)==(n==9?PowerReady:CheckInvalid));
    for(int i=0;i<256;i++) {
        power[8]=(Octet)i;
        assert(parseCheck(false,power,9,v)==(i<=2?i:CheckInvalid) && v==0);
    }
    put(power+2,0); power[8]=1;
    assert(parseCheck(false,power,9,v)==CheckNack && v==1);
    assert(parseCheck(true,power,9,v)==CheckNack && v==1);
    put(power+2,0x4003); assert(parseCheck(false,power,9,v)==CheckInvalid);
    put(power+2,0x4004); power[7]=2; assert(parseCheck(false,power,9,v)==CheckInvalid);
    power[7]=1; power[1]=0; assert(parseCheck(false,power,9,v)==CheckInvalid);
    assert(sizeof(entityRequest)==8 && word(entityRequest+2)==0x4001 && frameSize(entityRequest)==8);
    Octet entity[16]={2,253,0x40,2,0,0,0,3,0,2,1};
    for(int n=0;n<=16;n++) assert(parseCheck(true,entity,n,v)==(n==11?0:CheckInvalid));
    assert(parseCheck(false,entity,11,v)==CheckInvalid);
    entity[7]=7; entity[8]=1;
    for(int max=0;max<256;max++) for(int used=0;used<256;used++) {
        entity[9]=(Octet)max; entity[10]=(Octet)used;
        bool ok=max>0 && used<=max;
        assert(parseCheck(true,entity,15,v)==(ok?1:CheckInvalid));
        assert(v==(ok?(max<<8)+used:0));
    }
    entity[8]=2; assert(parseCheck(true,entity,15,v)==CheckInvalid);
    puts("Pass: DoIP power mode and entity status, lengths, ranges and negative replies");
    Octet sample[MAX_FRAME]={2,253,0x80,1,0,0,0,11,0x16,0x30,0x0e,0x80,0x59,2,0,1,2,3,0};
    for (int mask=0;mask<=255;mask++) {
        sample[14]=(Octet)mask;
        for (int flags=0;flags<=255;flags++) {
            sample[18]=(Octet)flags;
            bool valid=flags!=0 && (flags|mask)==mask;
            Result result=parse(0,sample,19,v);
            assert(valid?(result==Codes && v==1):result==Invalid);
        }
    }
    for(int bytes=15;bytes<=MAX_FRAME;bytes++) {
        put(sample+6,bytes-8);
        for(int i=18;i<bytes;i+=4) sample[i]=1;
        Result r=parse(0,sample,bytes,v);
        assert((bytes-15)%4==0?(r==Codes && v==(bytes-15)/4):r==Invalid);
    }
    puts("Pass: 65536 status/mask combinations and 2034 DTC frame lengths");
    assert(request(-3,b)==0 && request(COUNT,b)==0);
    assert(request(-1,b)==19 && word(b+2)==5 && word(b+8)==0xE80);
    assert(frameSize(b)==19);
    for(int k=10;k<19;k++) assert(b[k]==0);
    put(b+2,0); put(b+6,1); b[8]=4;
    assert(parse(-1,b,9,v)==HeaderNack && v==4);
    assert(request(-1,b)==19);
    put(b+2,6); put(b+6,13); b[12]=16;
    assert(parse(-1,b,21,v)==RouteOK);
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
        const int recordLengths[]={2,2,1,2,1,2,6,2};
        int n=15+(i<6?0:recordLengths[i-6]);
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
            int expected=(i==8 || i==10 || i==11)?1:308;
            assert(parse(i,b,n,v)==Reading && v==expected);
            for(int k=15;k<n;k++) {
                put(b+6,k-8); assert(parse(i,b,k,v)==Invalid);
            }
            put(b+6,n-7); assert(parse(i,b,n+1,v)==Invalid);
            put(b+6,n-8);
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
