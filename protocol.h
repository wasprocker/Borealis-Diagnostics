// The only requests the application can send. No raw-command interface.
#pragma once
typedef unsigned char Octet;
// The leading field can be shorter than the full UDS data record.
struct Query { unsigned short module, did; int bytes, recordBytes; };
static const Query plan[] = {
    {0x1630,0,0,0}, {0x1632,0,0,0}, {0x1A01,0,0,0},
    {0x1801,0,0,0}, {0x1A11,0,0,0}, {0x1631,0,0,0},
    {0x1A01,0x40CD,2,2}, {0x1A01,0x4028,2,2}, {0x1A01,0x417E,1,1},
    {0x1632,0xDA3B,2,2}, {0x1630,0x0341,1,1}, {0x1A11,0x9843,1,2},
    {0x1801,0xD903,2,6}, {0x1A01,0x4090,2,2}
};
enum { MODULES=6, COUNT=sizeof(plan)/sizeof(plan[0]), MAX_FRAME=2048 };
// Status bits 4 and 6 alone mean that a test has not completed.
// Keep warning and failed records ahead of historical records within each ECU.
enum { DISPLAY_LIMIT=32, NOT_RUN=5 };
inline int priorityOf(Octet status) {
    if(status&0x80) return 0;
    if(status&0x01) return 1;
    if(status&0x06) return 2;
    if(status&0x08) return 3;
    if(status&0x20) return 4;
    return NOT_RUN;
}
enum Result { Invalid, WaitMore, Pending, Alive, RouteOK, Denied, Negative, Codes, Reading, Rejected, HeaderNack };
enum { ROUTE_SIZE=19 };
inline unsigned word(const Octet *p) { return (p[0]<<8)|p[1]; }
inline void put(Octet *p,unsigned v) { p[0]=(Octet)(v>>8); p[1]=(Octet)v; }
inline int frameSize(const Octet *p) {
    if(p[0]!=2 || p[1]!=253 || p[4] || p[5] || word(p+6)>MAX_FRAME-8) return -1;
    return 8+word(p+6);
}
// DoIP diagnostic power mode is informational. There is no payload or vehicle ID.
static const Octet powerRequest[8]={2,253,0x40,3,0,0,0,0};
static const Octet entityRequest[8]={2,253,0x40,1,0,0,0,0};
enum CheckStatus {
    CheckIdle=-1, CheckWaiting=-2, CheckTimeout=-3, CheckError=-4,
    CheckInvalid=-5, CheckStopped=-6, CheckNack=-7,
    PowerNotReady=0, PowerReady=1, PowerUnsupported=2
};
inline int parseCheck(bool entity,const Octet *p,int n,int &detail) {
    detail=0;
    if(n<9 || frameSize(p)!=n) return CheckInvalid;
    if(word(p+2)==0 && n==9) { detail=p[8]; return CheckNack; }
    if(!entity) return n==9 && word(p+2)==0x4004 && p[8]<=2 ? p[8] : CheckInvalid;
    // Entity status has an optional four-byte maximum data size.
    if((n!=11 && n!=15) || word(p+2)!=0x4002 || p[8]>1 || !p[9] || p[10]>p[9]) return CheckInvalid;
    detail=word(p+9);
    return p[8];
}
// -1 means standard routing activation. -2 means reply to an alive check.
template<unsigned N> inline int request(int i,Octet (&out)[N]) {
    static_assert(N>=ROUTE_SIZE,"packet buffer too short");
    if(i < -2 || i>=COUNT) return 0;
    for(int k=0;k<ROUTE_SIZE;k++) out[k]=0;
    out[0]=2; out[1]=253;
    put(out+2,i==-1?5:i==-2?8:0x8001);
    // Default activation, including the optional four-byte OEM field, all zero.
    put(out+6,i==-2?2:i==-1?11:7); put(out+8,0x0E80);
    if(i==-2) return 10;
    if(i==-1) return ROUTE_SIZE;
    put(out+10,plan[i].module);
    out[12]=plan[i].did?0x22:0x19;
    put(out+13,plan[i].did?plan[i].did:0x02FF);
    return 15;
}
inline Result parse(int i,const Octet *p,int n,int &value) {
    value=0;
    if(i < -1 || i>=COUNT || n<8 || frameSize(p)!=n) return Invalid;
    int type=word(p+2); p+=8; n-=8;
    if(type==0 && n==1) { value=p[0]; return HeaderNack; }
    if(type==7 && !n) return Alive;
    if(i<0) {
        if(type!=6 || (n!=9 && n!=13) || word(p)!=0x0E80) return Invalid;
        value=p[4]; return value==16 ? RouteOK : Denied;
    }
    const Query &q=plan[i];
    if(n<5 || word(p)!=q.module || word(p+2)!=0x0E80) return Invalid;
    p+=4; n-=4;
    if(type==0x8002 && p[0]==0) return WaitMore;
    if(type==0x8003) { value=p[0]; return Rejected; }
    if(type!=0x8001 || n<3) return Invalid;
    if(p[0]==0x7F && p[1]==(q.did?0x22:0x19) && n==3) {
        value=p[2]; return value==0x78?Pending:Negative;
    }
    if(!q.did) {
        if(p[0]!=0x59 || p[1]!=2 || !p[2] || (n-3)%4) return Invalid;
        // The request selects every supported status. A record must match.
        for(int k=6;k<n;k+=4)
            if(!p[k] || (p[k] & ~p[2])) return Invalid;
        value=(n-3)/4; return Codes;
    }
    if(p[0]!=0x62 || word(p+1)!=q.did || n!=3+q.recordBytes) return Invalid;
    value=q.bytes==2 ? word(p+3) : p[3];
    return Reading;
}

// Local test vectors stay separate from the socket buffers and real results.
// Volatile source prevents the optimizer from evaluating every check at build time.
inline int localProtocolTests() {
    static const volatile Octet activation[19]={2,253,0,5,0,0,0,11,14,128};
    static const volatile Octet route[17]={2,253,0,6,0,0,0,9,14,128,16,1,16};
    static const volatile Octet dtc[19]={2,253,128,1,0,0,0,11,22,48,14,128,89,2,255,3,1,0,9};
    static const volatile Octet did[17]={2,253,128,1,0,0,0,9,26,1,14,128,98,64,205,1,52};
    static const volatile Octet status[11]={2,253,64,2,0,0,0,3,0,4,1};
    Octet b[19];
    int passed=0,v=0;
    bool ok=request(-1,b)==19;
    for(int k=0;k<19;k++) if(b[k]!=activation[k]) ok=false;
    if(ok) passed|=1;
    for(int k=0;k<17;k++) b[k]=route[k];
    ok=parse(-1,b,17,v)==RouteOK;
    b[12]=4;
    if(ok && parse(-1,b,17,v)==Denied && v==4) passed|=2;
    for(int k=0;k<19;k++) b[k]=dtc[k];
    if(parse(0,b,19,v)==Codes && v==1 && parse(0,b,18,v)==Invalid) passed|=4;
    for(int k=0;k<17;k++) b[k]=did[k];
    if(parse(6,b,17,v)==Reading && v==308 && parse(7,b,17,v)==Invalid) passed|=8;
    for(int k=0;k<11;k++) b[k]=status[k];
    ok=parseCheck(true,b,11,v)==0 && v==1025;
    b[3]=4; b[7]=1; b[8]=1;
    if(ok && parseCheck(false,b,9,v)==PowerReady) passed|=16;
    return passed;
}
