// Standalone IHU 3.0 tile. Startup adapted from aaayd/SPAppstore view/main.cpp.
// Required Notice: Copyright (c) 2026 aaayd (https://github.com/aaayd)
// PolyForm Noncommercial 1.0.0, see LICENSE.md.
#include "view.h"
#include "args.h"
#include "protocol.h"
extern "C" {
#include "imports_ws2.h"
}
wchar_t g_base[260];
void operator delete(void *) noexcept {}
void operator delete(void *, unsigned int) noexcept {}
static QString qs(const wchar_t *s) {
    return QString::fromWCharArray((const ushort_t*)s,(int)ihu_wcslen(s));
}

// Nonblocking, one transaction at a time. Never bind/listen or change network policy.
class Reader : public QObject {
    QObject *root;
    SOCKET sock;
    int clockId, index, received, needed, sent, length, serial;
    bool opening, ready;
    unsigned began, since, gap, last, limit;
    Octet rx[MAX_FRAME], tx[ROUTE_SIZE];
    unsigned routeStart;
    bool routing, quickHeld;
    enum Mode { FullScan=1, QuickCheck=2, LocalOnly=3 };
    bool quick;
    enum Check { None, Power, Entity } check;
    int routeTx,routeRx;
    unsigned wsa[128];
    void prop(const char *name,int v) { root->setProperty(name,QVariant(v)); }
    void post(int kind,int val,int flags=0) {
        prop("slotIndex",index); prop("payload",val); prop("flags",flags);
        prop("kind",kind); prop("serial",++serial);
    }
    void endRoute() {
        if(!routing) return;
        routing=false;
        prop("routeTx",routeTx); prop("routeRx",routeRx);
        prop("routeMs",(int)(GetTickCount()-routeStart));
    }
    void beginRoute(unsigned now) {
        prop("tcpMs",(int)(now-began));
        routing=true; routeStart=now; prop("phase",2);
    }
    void finish(int state,int detail=0) {
        if(check!=None) {
            prop(check==Entity?"entityState":"powerState",CheckStopped);
            check=None;
        }
        endRoute();
        if(clockId) killTimer(clockId);
        clockId=0;
        if(sock!=(SOCKET)-1) closesocket(sock);
        sock=(SOCKET)-1;
        prop("detail",detail); prop("phase",state);
    }
    static void endpoint(sockaddr_in &addr) {
        addr.sin_family=2;
        put((Octet*)&addr.sin_port,13400);
        Octet *ip=(Octet*)&addr.sin_addr;
        ip[0]=198; ip[1]=18; ip[2]=32; ip[3]=1;
    }
    void completeCheck(int status,int detail=0) {
        bool entity=check==Entity;
        check=None;
        prop(entity?"entityMs":"powerMs",(int)(GetTickCount()-since));
        prop(entity?"entityDetail":"powerDetail",detail);
        prop(entity?"entityState":"powerState",status);
        // Only a valid power mode or silence permits the second status read.
        if(!entity && (status>=0 || status==CheckTimeout) && GetTickCount()-began<30000) {
            beginCheck(Entity);
            return;
        }
        // A UDP response never authorizes a module read.
        if(quickHeld) finish(12);
        else finish(5,routeTx?0:-4);
    }
    void beginCheck(Check kind) {
        endRoute();
        closesocket(sock);
        check=kind;
        since=GetTickCount();
        prop(kind==Entity?"entityState":"powerState",CheckWaiting);
        sock=socket(2,2,17);
        if(sock==(SOCKET)-1) { completeCheck(CheckError,WSAGetLastError()); return; }
        unsigned long yes=1;
        sockaddr_in addr={};
        endpoint(addr);
        if(ioctlsocket(sock,(long)0x8004667e,&yes) || connect(sock,&addr,sizeof(addr))) {
            completeCheck(CheckError,WSAGetLastError()); return;
        }
        // One connected datagram to the same endpoint. No broadcast or retry.
        const Octet *packet=kind==Entity?entityRequest:powerRequest;
        int n=send(sock,(const char*)packet,8,0);
        if(n!=8) { completeCheck(CheckError,n<0?WSAGetLastError():-1); return; }
    }
    void readCheck(unsigned now) {
        if(now-began>=30000 || now-since>=1500) { completeCheck(CheckTimeout); return; }
        int n=recv(sock,(char*)rx,sizeof(rx),0);
        if(n<0) {
            int err=WSAGetLastError();
            if(err!=10035) completeCheck(CheckError,err);
            return;
        }
        int detail;
        int state=parseCheck(check==Entity,rx,n,detail);
        completeCheck(state,detail);
    }
    void failSocket() { finish(5,WSAGetLastError()); }
    void ioError() {
        int err=WSAGetLastError();
        if(err!=10035) finish(5,err);
    }
    void queue(int what) {
        length=request(what,tx); sent=received=0; needed=8;
    }
    void advance() {
        if(++index==COUNT) { finish(4); return; }
        prop("progress",index);
        queue(index); since=last=GetTickCount(); gap=180; limit=3500;
    }
    void handle() {
        int value;
        Result r=parse(index,rx,needed,value);
        received=0; needed=8;
        switch(r) {
        case Invalid: finish(8); break;
        case Denied: finish(7,value); break;
        case HeaderNack: finish(11,value); break;
        case RouteOK: endRoute(); prop("phase",3); advance(); break;
        case WaitMore: break;
        case Pending: since=GetTickCount(); limit=5000; break;
        case Alive: queue(-2); break;
        case Negative:
            post(3,value);
            if(value==0x33 || value==0x34) finish(7,value);
            else advance();
            break;
        case Rejected: post(4,value); finish(10,value); break;
        case Codes: {
            int count=0;
            // Bounded passes over the validated frame, no dynamic allocation.
            for(int rank=0;rank<NOT_RUN;rank++) {
                for(int j=0;j<value;j++) {
                    const Octet *d=rx+15+4*j;
                    if(priorityOf(d[3])!=rank) continue;
                    if(++count<=DISPLAY_LIMIT) post(1,(word(d)<<8)|d[2],d[3]);
                }
            }
            post(2,count,value-count); advance(); break;
        }
        case Reading: post(5,value); advance(); break;
        }
    }
protected:
    void timerEvent(QTimerEvent *) override {
        if(!clockId) return;
        unsigned now=GetTickCount();
        if(check!=None) { readCheck(now); return; }
        if(now-began>=30000 || now-since>=limit) { finish(6,index+1); return; }
        if(opening) {
            fd_set wr,ex;
            wr.fd_count=ex.fd_count=1; wr.fd_array[0]=ex.fd_array[0]=sock;
            timeval wait={0,0};
            int n=select(0,0,&wr,&ex,&wait);
            if(n<0) { failSocket(); return; }
            if(!n) return;
            int err=0,len=sizeof(err);
            if(getsockopt(sock,0xffff,0x1007,(char*)&err,&len)) { failSocket(); return; }
            if(ex.fd_count || err || !wr.fd_count) { finish(5,err?err:-2); return; }
            opening=false; since=now; beginRoute(now);
        }
        if(now-last<gap) return;
        // Check the connected socket before the first activation byte. A local
        // send can succeed even when a close is already queued for reading.
        if(routing && length==ROUTE_SIZE && sent==0) {
            char first;
            int n=recv(sock,&first,1,0);
            if(n==0) { beginCheck(Power); return; }
            if(n>0) { routeRx+=n; finish(8,-5); return; }
            int err=WSAGetLastError();
            if(err!=10035) { finish(5,err); return; }
            if(now-routeStart<150) return;
            if(quick) {
                quickHeld=true;
                prop("heldOpen",1);
                beginCheck(Power);
                return;
            }
        }
        if(sent<length) {
            int n=send(sock,(const char*)tx+sent,length-sent,0);
            if(n<0) { ioError(); return; }
            if(!n) { finish(5,-3); return; }
            if(routing && length==ROUTE_SIZE) routeTx+=n;
            sent+=n; return;
        }
        // Drain short reads without letting one socket monopolize the GUI.
        for(int i=0;i<16;i++) {
            int n=recv(sock,(char*)rx+received,needed-received,0);
            if(n<0) { ioError(); return; }
            if(!n) {
                if(routing && routeRx==0 && routeTx==ROUTE_SIZE) beginCheck(Power);
                else finish(5,0);
                return;
            }
            if(routing) routeRx+=n;
            received+=n;
            if(received<needed) continue;
            if(needed==8) {
                needed=frameSize(rx);
                if(needed<8) { finish(8); return; }
                if(needed>8) continue;
            }
            handle(); return;
        }
    }
public:
    Reader(QObject *o):QObject(0),root(o),sock((SOCKET)-1),clockId(0),serial(0),ready(false),routing(false),check(None) {}
    const QMetaObject *metaObject() const override { return qobject_meta_import; }
    void stop() { if(clockId) finish(9); }
    void local() {
        unsigned long long bytes=0;
        prop("localMask",localProtocolTests());
        prop("uptime",(int)(GetTickCount()/60000U));
        prop("freeMB",GetDiskFreeSpaceExW(L"\\HDD3\\",&bytes,0,0)?(int)(bytes>>20):-1);
    }
    void start(int mode) {
        if(clockId || mode<FullScan || mode>LocalOnly) return;
        local();
        if(mode==LocalOnly) return;
        quick=mode==QuickCheck; quickHeld=false;
        prop("quickMode",quick?1:0); prop("heldOpen",0);
        prop("tcpMs",-1);
        prop("powerState",CheckIdle); prop("powerDetail",0); prop("powerMs",-1);
        prop("entityState",CheckIdle); prop("entityDetail",0); prop("entityMs",-1);
        routeTx=routeRx=0;
        prop("routeTx",0); prop("routeRx",0); prop("routeMs",-1);
        prop("phase",1); prop("detail",0); prop("progress",-1);
        if(!ready) {
            int err=WSAStartup(0x0202,wsa);
            if(err) { finish(5,err); return; }
            ready=true;
        }
        sock=socket(2,1,6);
        if(sock==(SOCKET)-1) { failSocket(); return; }
        unsigned long yes=1;
        if(ioctlsocket(sock,(long)0x8004667e,&yes)) { failSocket(); return; }
        sockaddr_in addr={};
        endpoint(addr);
        index=-1; queue(index); since=began=last=GetTickCount(); gap=0; limit=3500;
        opening=connect(sock,&addr,sizeof(addr))!=0;
        if(opening) {
            int err=WSAGetLastError();
            if(err!=10035) { finish(5,err); return; }
        }
        if(!opening) beginRoute(GetTickCount());
        clockId=startTimer(50,Qt::CoarseTimer);
        if(!clockId) finish(5,-1);
    }
};
static Reader *reader;
void beginRead(int mode) { if(reader) reader->start(mode); }
void endRead() { if(reader) reader->stop(); }

extern "C" int ihu_main() {
    static prog_args args;
    wchar_t dir[260], qdir[300], path[320];
    int n=(int)GetModuleFileNameW(0,dir,260);
    if(n<=0 || n>=260) return 1;
    while(n && dir[n-1]!=L'\\') --n;
    if(n<5) return 1;
    dir[n]=0;
    int b=n-1;
    while(b && dir[b-1]!=L'\\') --b;
    for(int k=0;k<b;k++) g_base[k]=dir[k];
    g_base[b]=0;
    args_get(&args);
    wsprintfW(qdir,L"%sqml",dir);
    wsprintfW(path,L"%s\\main.qml",qdir);
    if(!ihu_file_exists(path)) return 2;
    new (ihu_alloc(1024)) QGuiApplication(args.argc,args.argv,0x050100);
    QQuickView *v=new (ihu_alloc(1024)) QQuickView(0);
    v->setResizeMode(QQuickView::SizeRootObjectToView);
    v->window()->resize(768,1024);
    v->quickWindow()->setColor(QColor(Qt::transparent));
    v->quickWindow()->setClearBeforeRendering(true);
    v->engine()->addImportPath(qs(qdir));
    StoreShell *shell=shell_start(v);
    v->setSource(QUrl::fromLocalFile(qs(path)));
    if(!v->rootObject()) return 3;
    reader=new (ihu_alloc(sizeof(Reader))) Reader(reinterpret_cast<QObject*>(v->rootObject()));
    reader->local();
    shell_qml_loaded(shell);
    int rc=QGuiApplication::exec();
    endRead();
    return rc;
}
