"""Run the packaged ARM binary on simulated IHU 3.0 and 3.2 processors.
All vehicle and disk I/O is synthetic. No firmware or real sockets are used.
"""
import ctypes
import hashlib
import json
from pathlib import Path
import random
import struct
import sys
import tempfile
from unittest.mock import patch, MagicMock
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
BUILD = ROOT/'build'
STORE = BUILD/'repository'
sys.path.insert(0,str(ROOT/'vendor/tests'))
# The pinned SPAppstore simulator sets Win32 function signatures at import.
# This test supplies an in-memory disk and does not call any host Win32 API.
with patch.object(ctypes,'WinDLL',create=True,return_value=MagicMock()):
    import arm_unit as arm
arm.k32 = None

NAME = 'Pontus Diagnostics'
EXE = 'PontusDiagnostics.exe'
APP = '\\HDD3\\Qt\\0x000000B7\\app\\'
TESTER = b'\x0e\x80'
ROUTE = TESTER + bytes(9)
# Expected power state, entity state, attempted UDP connections, sent datagrams.
CHECKS={
    'quick_open':(1,0,2,2), 'quick_closed':(1,0,2,2), 'quick_quiet':(-3,-3,2,2),
    'quick_nack':(-7,-1,1,1),
    'early_close':(-3,-3,2,2), 'route_close':(1,0,2,2),
    'not_ready':(0,1,2,2), 'no_support':(2,-3,2,2),
    'capacity_only':(-3,0,2,2), 'power_nack':(-7,-1,1,1),
    'entity_nack':(1,-7,2,2), 'power_invalid':(-5,-1,1,1),
    'entity_invalid':(1,-5,2,2), 'udp_blocked':(-4,-1,1,0),
    'udp_error':(-4,-1,1,1), 'stop_power':(-6,-1,1,1), 'hide_entity':(1,-6,2,2)
}
# Independent fixtures, not derived from the app's query table.
MODULES = ['1630','1632','1a01','1801','1a11','1631']
VALUES = [('1a01','40cd','0134'),('1a01','4028','02f1'),('1a01','417e','7e'),
          ('1632','da3b','003c'),('1630','0341','62'),('1a11','9843','65'),
          ('1801','d903','20f0'),('1a01','4090','2000')]
EXPECTED = [bytes.fromhex(m+'1902ff') for m in MODULES]+[bytes.fromhex(m+'22'+did) for m,did,_ in VALUES]
# Extra response bytes seen for climate and service records on the 2017 V90.
# Vary them independently of the displayed field, including on fragmented reads.
TAIL = {11:b'\xa7',12:b'\x11\x22\x33\x44'}

def frame(kind,payload):
    return struct.pack('>BBHI',2,253,kind,len(payload))+payload

class Gateway:
    def __init__(self):
        self.open=False
        self.mode='idle'
        self.attempts=0
        self.closed=0
        self.trace=[]

    def reset(self,mode):
        assert not self.open
        self.mode=mode
        self.rx=b''
        self.tx=b''
        self.routed=False
        self.alive=False
        self.queries=[]
        self.trace=[]
        self.ms=0
        self.delay=0
        self.waited=False
        self.backpressure=False
        self.started_tx=False
        self.checked=False
        self.udp=False
        self.packets=[]
        self.status_connections=0

    def clock(self,p,t):
        if self.mode!='deadline': return (p.unit.ticks()+self.delay)&0xffffffff
        # Deterministic clock. Each send below advances to the next 2.5 s mark.
        self.ms+=50
        return self.ms

    def socket(self,p,t):
        assert not self.open
        self.udp=p.arg(1)==2
        assert (p.arg(0),p.arg(1),p.arg(2))==((2,2,17) if self.udp else (2,1,6))
        if self.udp:
            assert self.mode in CHECKS and self.checked and not self.queries
            assert self.started_tx==(self.mode=='route_close')
            self.rx=b''
        self.open=True
        return 41

    def connect(self,p,t):
        assert self.open and arm.address(p,p.arg(1))==('198.18.32.1',13400)
        self.attempts+=1
        if self.udp:
            self.status_connections+=1
            if self.mode=='udp_blocked': return arm.sock_fail(p,10013)
            return 0
        if self.mode=='blocked': return arm.sock_fail(p,10013)
        if self.mode=='immediate': return 0
        return arm.sock_fail(p,10035)

    def select(self,p,t):
        assert self.open and p.u32(p.arg(2)+4)==41
        if self.mode=='tcp_timeout': return 0
        if self.mode in ('tcp_refused','tcp_unknown'):
            p.w32(p.arg(2),0)
            return 1
        p.w32(p.arg(3),0)
        return 1

    def option(self,p,t):
        assert p.arg(0)==41 and p.arg(2)==0x1007
        p.w32(p.arg(3),10061 if self.mode=='tcp_refused' else 0)
        return 0

    def send(self,p,t):
        assert self.open and p.arg(0)==41
        if self.udp:
            assert len(self.packets)+1==self.status_connections and p.arg(2)==8
            packet=bytes(p.uc.mem_read(p.arg(1),8))
            assert packet==[frame(0x4003,b''),frame(0x4001,b'')][len(self.packets)]
            self.packets.append(packet)
            m=self.mode
            if len(self.packets)==1:
                if m in ('power_nack','quick_nack'): self.rx=frame(0,bytes([1]))
                elif m=='power_invalid': self.rx=frame(0x4004,bytes([3]))
                elif m not in ('early_close','capacity_only','stop_power','udp_error','quick_quiet'):
                    self.rx=frame(0x4004,bytes([{'not_ready':0,'no_support':2}.get(m,1)]))
            elif m=='entity_nack': self.rx=frame(0,bytes([4]))
            elif m=='entity_invalid': self.rx=frame(0x4002,bytes([1,1,2]))
            elif m=='not_ready': self.rx=frame(0x4002,bytes([1,1,1]))
            elif m in ('route_close','capacity_only','quick_open','quick_closed'): self.rx=frame(0x4002,bytes([0,4,1,0,0,4,0]))
            return 8
        assert self.checked and self.mode not in ('early_close','early_data','early_reset') and not self.mode.startswith('quick_')
        self.started_tx=True
        if self.mode=='send_error': return arm.sock_fail(p,10054)
        if self.mode=='send_zero': return 0
        if self.mode=='fragmented' and self.tx and not self.backpressure:
            self.backpressure=True
            return arm.sock_fail(p,10035)
        count=min(p.arg(2),7 if self.mode=='fragmented' else 64)
        self.tx+=bytes(p.uc.mem_read(p.arg(1),count))
        if len(self.tx)<8: return count
        ver,inv,kind,n=struct.unpack('>BBHI',self.tx[:8])
        assert (ver,inv)==(2,253) and n==(11 if kind==5 else 2 if kind==8 else 7) and len(self.tx)<=n+8
        if len(self.tx)==n+8:
            body,self.tx=self.tx[8:],b''
            self.respond(kind,body)
        return count

    def respond(self,kind,data):
        if kind==5:
            assert not self.routed and data==ROUTE
            if self.mode=='route_close': return
            if self.mode=='route_partial':
                self.rx+=frame(6,TESTER+bytes(7))[:5]
                return
            if self.mode=='header_nack':
                self.rx+=frame(0,bytes([4]))
                return
            if self.mode=='timeout': return
            self.routed=self.mode!='denied'
            self.rx+=frame(6,TESTER+b'\x10\x01'+bytes([16 if self.routed else 4])+bytes(8 if self.mode=='fragmented' else 4))
            return
        if kind==8:
            assert self.routed and self.mode=='fragmented' and data==TESTER
            self.alive=True
            return
        i=len(self.queries)
        assert self.routed and kind==0x8001 and i<len(EXPECTED)
        assert data==TESTER+EXPECTED[i], (data.hex(),i)
        self.queries.append(data.hex())
        if self.mode=='deadline':
            self.ms=2500*(i+1)
        sender=data[2:4]+TESTER
        if self.mode=='invalid':
            self.rx+=frame(0x8001,b'\x00\x01'+TESTER+b'\x59\x02\xff')
            return
        if self.mode=='disconnect': return
        if self.mode=='read_error': return
        if self.mode=='oversize':
            self.rx+=struct.pack('>BBHI',2,253,0x8001,2041)
            return
        if self.mode=='route_nack':
            self.rx+=frame(0x8003,sender+b'\x06')
            return
        self.rx+=frame(0x8002,sender+b'\x00')
        if self.mode=='fragmented' and i==0:
            self.rx+=frame(7,b'')+frame(0x8001,sender+b'\x7f\x19\x78')
        if self.mode=='pending' and i==0:
            self.rx+=frame(0x8001,sender+b'\x7f\x19\x78')*2
        if self.mode=='security':
            response=b'\x7f\x19\x33'
        elif (self.mode=='partial' and i in (3,7)) or (self.mode=='no_readings' and i>=6):
            response=bytes([0x7f,data[4],0x31])
        elif self.mode=='many' and i==0:
            response=b'\x59\x02\xff'+b''.join(bytes([3,j,0,9]) for j in range(1,34))
        elif self.mode=='priority' and i==0:
            # 33 history records, three incomplete-only tests, warning and failure last.
            response=b'\x59\x02\xff'+b''.join(bytes([3,j,0,32]) for j in range(1,34))
            response+=bytes.fromhex('04100010 04400040 04500050 05010009 05020088')
        elif self.mode=='untested' and i<6:
            response=bytes.fromhex('5902ff 04100010 04400040 04500050')
        elif self.mode=='range' and i in (6,7,9):
            response=b'\x62'+data[5:]+(b'\x7f\xff' if i==9 else b'\xff\xff')
        elif self.mode=='bad_status':
            response=b'\x59\x02\x01\x03\x01\x00\x08'
        elif i<6:
            response=b'\x59\x02\xff'+(b'\x03\x01\x00\x09' if i==0 else b'')
        else:
            response=b'\x62'+data[5:]+bytes.fromhex(VALUES[i-6][2])
            tail=TAIL.get(i,b'')
            if self.mode=='fragmented': tail=bytes(len(tail))
            if self.mode=='short_cabin' and i==11: tail=b''
            if self.mode=='short_service' and i==12: tail=tail[:-1]
            response+=tail
        self.rx+=frame(0x8001,sender+response)

    def receive(self,p,t):
        assert self.open and p.arg(0)==41
        if self.udp:
            if self.mode=='udp_error': return arm.sock_fail(p,10054)
            if not self.rx: return arm.sock_fail(p,10035)
            assert p.arg(2)>=len(self.rx)
            packet,self.rx=self.rx,b''
            p.uc.mem_write(p.arg(1),packet)
            return len(packet)
        if not self.started_tx:
            assert p.arg(2)==1
            self.checked=True
            if self.mode in CHECKS and self.mode not in ('route_close','quick_open','quick_quiet','quick_nack'): return 0
            if self.mode=='early_reset': return arm.sock_fail(p,10054)
            if self.mode=='early_data':
                p.uc.mem_write(p.arg(1),bytes([2]))
                return 1
            return arm.sock_fail(p,10035)
        if self.mode in ('route_close','route_partial') and not self.rx: return 0
        if self.mode=='disconnect' and self.queries: return 0
        if self.mode=='read_error' and self.queries: return arm.sock_fail(p,10054)
        if not self.rx: return arm.sock_fail(p,10035)
        if self.mode=='pending' and self.rx.startswith(b'\x02\xfd\x80\x01') and len(self.queries)==1:
            # Simulate successive waits just before each P2 / P2* deadline.
            if not self.waited:
                self.waited=True
                self.delay+=2600 if not self.delay else 4000
                return arm.sock_fail(p,10035)
            self.waited=False
        n=min(p.arg(2),len(self.rx),{'fragmented':5,'many':2}.get(self.mode,4096))
        p.uc.mem_write(p.arg(1),self.rx[:n])
        self.rx=self.rx[n:]
        return n

    def close(self,p,t):
        assert self.open and p.arg(0)==41
        self.open=False
        self.closed+=1
        return 0

    def prop(self,p,t):
        self.trace.append([p.cstr(p.arg(1)),ctypes.c_int32(p.u32(p.arg(2))).value])
        return arm.qt_property(p,t)

    def install(self):
        def disk(p,t):
            assert p.wstr(p.arg(0))=='\\HDD3\\'
            p.w32(p.arg(1),0,1)
            return 1
        def attributes(p,t):
            return 0x80 if p.wstr(p.arg(0))==APP+'qml\\main.qml' else arm.INVALID
        arm.CALLS.update(GetTickCount=self.clock,socket=self.socket,connect=self.connect,send=self.send,recv=self.receive,
                         select=self.select,getsockopt=self.option,closesocket=self.close,
                         GetDiskFreeSpaceExW=disk,GetFileAttributesW=attributes)
        arm.STARTS.insert(0,('?setProperty@',self.prop))

def run(cpu,tmp,exe,gateway):
    unit=arm.Unit(cpu,tmp,quiet=True)
    gateway.reset('idle')
    attempts=gateway.attempts
    proc=unit.start(APP+EXE,str(exe),'0x000000B7 0x00000004 "" ""')
    thread=proc.threads[0]
    unit.run(10,until=lambda:thread.inside=='exec')
    qt=proc.qt
    prop=qt['props']
    assert [v.split()[0] for v in qt['order']]==['app','hmi','source','exec'],qt
    assert qt['sources']==[APP+'qml\\main.qml'] and 'show' in qt['told']
    assert prop['safeWidth']==748 and prop['safeHeight']==576 and prop['touchY']==499
    assert prop['nativeReady']==1 and prop['freeMB']==4096 and gateway.attempts==attempts
    def emit(name):
        unit.emit(proc,name+'()')
    def scan(mode):
        # The upstream helper only models zero-argument Qt slots. Pass a real
        # int via argv[1] and dispatch through the packaged Qt meta-object.
        unit.run(until=lambda:thread.inside=='exec')
        receiver,slot=qt['links']['scanAsked(int)']
        assert slot=='onGesture(int)'
        argv=proc.alloc(16)
        proc.w32(argv,0,argv+8,mode,0)
        unit.call(proc,thread,proc.u32(proc.u32(receiver)+8),receiver,0,4,argv)
        unit.run(until=lambda:thread.inside=='exec')
    def layout(state):
        qt['told']=[]
        emit('notifyWillSetWidgetState')
        unit.layout={2:(0,0,0,0,0,0,2),3:(8,320,748,576,8,499,3),4:(8,80,748,856,8,80,4)}[state]
        emit('notifyDidSetWidgetState')
        assert [s.split()[0] for s in qt['told'] if s.startswith('report')]==[
            'reportWillSetWidgetStateCompleted','reportDidSetWidgetStateCompleted']
        assert prop['layoutState']==state
    emit('frameSwapped')
    layout(2)
    assert qt['tile']==(NAME,APP+'tile_icon.png') and 'hide' in qt['told'],qt['tile']
    layout(3)
    assert 'show' in qt['told']
    emit('fullScreenAsked')
    assert any(v.startswith('requestFullScreenView') for v in qt['told'])
    layout(4)
    assert prop['safeHeight']==856 and gateway.attempts==attempts
    assert prop['localMask']==31
    for action in (0,3,4,-1):
        gateway.reset('local')
        scan(action)
        assert not gateway.open and gateway.attempts==attempts
        assert gateway.trace==([['localMask',31],['uptime',prop['uptime']],['freeMB',4096]] if action==3 else [])
    print('PASS',cpu,'boot, tile name, layout, HMI replies, full screen and no auto-scan',flush=True)
    cases={}
    traces={}
    for mode,phase,detail,queries,events in [
            ('success',4,0,14,15),('blocked',5,10013,0,0),('denied',7,4,0,0),
            ('timeout',6,0,0,0),('invalid',8,0,1,0),('route_nack',10,6,1,1),
            ('disconnect',5,0,1,0),('security',7,51,1,1),('cancel',9,0,0,0),
            ('stop_active',9,0,2,2),('hide_active',9,0,2,2),('deadline',6,12,12,12),
            ('no_readings',4,0,14,15),('bad_status',8,0,1,0),('many',4,0,14,46),
            ('pending',4,0,14,15),
            ('tcp_timeout',6,0,0,0),('tcp_refused',5,10061,0,0),('tcp_unknown',5,-2,0,0),
            ('read_error',5,10054,1,0),('send_error',5,10054,0,0),('oversize',8,0,1,0),
            ('immediate',4,0,14,15),('range',4,0,14,15),('untested',4,0,14,14),
            ('priority',4,0,14,46),
            ('short_cabin',8,0,12,12),('short_service',8,0,13,13),
            ('route_close',5,0,0,0),('route_partial',5,0,0,0),
            ('early_close',5,-4,0,0),('early_data',8,-5,0,0),('early_reset',5,10054,0,0),
            *[(m,9 if m in ('stop_power','hide_entity') else 5,0 if m in ('stop_power','hide_entity') else -4,0,0)
              for m in CHECKS if m not in ('early_close','route_close') and not m.startswith('quick_')],
            ('quick_open',12,0,0,0),('quick_closed',5,-4,0,0),
            ('quick_quiet',12,0,0,0),('quick_nack',12,0,0,0),
            ('header_nack',11,4,0,0),('send_zero',5,-3,0,0),
            ('hidden',9,0,0,0),('partial',4,0,14,15),('fragmented',4,0,14,15)]:
        gateway.reset(mode)
        attempts=gateway.attempts
        quick=mode.startswith('quick_')
        scan(2 if quick else 1)
        assert prop['quickMode']==int(quick) and prop['localMask']==31
        if mode=='cancel': emit('cancelAsked')
        if mode=='hidden': layout(2)
        if mode in ('stop_power','hide_entity'):
            unit.run(2,until=lambda:len(gateway.packets)==CHECKS[mode][3] and thread.inside=='exec')
            assert prop['phase']==2 and gateway.open
            if mode=='stop_power': emit('cancelAsked')
            else: layout(2)
        if mode in ('stop_active','hide_active'):
            unit.run(5,until=lambda:len(gateway.queries)>=2 and thread.inside=='exec')
            assert prop['phase']==3 and gateway.open and len(gateway.queries)==2
            if mode=='stop_active': emit('cancelAsked')
            else: layout(2)
            unit.run(0.55)
        unit.run(38,until=lambda:prop.get('phase',0)>=4 and thread.inside=='exec')
        assert prop.get('phase')==phase and ctypes.c_int32(prop['detail']).value==detail,(mode,prop,unit.log[-5:])
        power,entity,connections,packets=CHECKS.get(mode,(-1,-1,0,0))
        assert gateway.status_connections==connections and len(gateway.packets)==packets
        assert len(gateway.queries)==queries and gateway.attempts==attempts+1+connections,(mode,gateway.queries)
        for key,state in [('power',power),('entity',entity)]:
            assert ctypes.c_int32(prop[key+'State']).value==state,(mode,key,prop)
            elapsed=ctypes.c_int32(prop[key+'Ms']).value
            assert (elapsed<0)==(state in (-6,-1))
            if state==-3: assert elapsed>=1500
        assert prop['powerDetail']=={'power_nack':1,'quick_nack':1,'udp_blocked':10013,'udp_error':10054}.get(mode,0)
        assert prop['entityDetail']=={'route_close':1025,'capacity_only':1025,'quick_open':1025,'quick_closed':1025,'not_ready':257,'entity_nack':4}.get(mode,0)
        assert prop['heldOpen']==int(phase==12)
        assert gateway.closed==gateway.attempts and not gateway.open
        actual=[]
        fields={}
        for key,val in gateway.trace:
            fields[key]=val
            if key=='serial': actual.append((fields['slotIndex'],fields['kind'],fields['payload'],fields['flags']))
        assert len(actual)==events,(mode,actual)
        if phase==4:
            expected=[(0,1,0x030100,9)]+[(i,2,int(i==0),0) for i in range(6)]
            expected += [(i+6,5,int(row[2],16),0) for i,row in enumerate(VALUES)]
            if mode=='partial':
                expected[4]=(3,3,49,0)
                expected[8]=(7,3,49,0)
            if mode=='many':
                expected=[(0,1,0x030000+(j<<8),9) for j in range(1,33)]+[(0,2,33,0)]+expected[2:]
            if mode=='no_readings':
                expected[7:]=[(i,3,49,0) for i in range(6,14)]
            if mode=='priority':
                first=[(0,1,0x050200,0x88),(0,1,0x050100,9)]
                expected=first+[(0,1,0x030000+(j<<8),32) for j in range(1,31)]+[(0,2,35,3)]+expected[2:]
            if mode=='untested':
                expected=[(j,2,0,3) for j in range(6)]+expected[7:]
            if mode=='range':
                for j in (6,7,9): expected[j+1]=(j,5,32767 if j==9 else 65535,0)
            assert actual==expected,(mode,actual)
        if mode=='pending': assert gateway.delay==10600
        if mode=='deadline': assert 30000<=gateway.ms<30500
        if mode=='fragmented': assert gateway.alive and gateway.backpressure
        if mode in ('hidden','hide_active','hide_entity'): layout(4)
        proc.check_all()
        tx,rx=prop['routeTx'],prop['routeRx']
        ms=ctypes.c_int32(prop['routeMs']).value
        if mode in ('blocked','tcp_timeout','tcp_refused','tcp_unknown','cancel','hidden'):
            assert (tx,rx,ms)==(0,0,-1),(mode,tx,rx,ms)
        elif mode.startswith('early_') or (mode in CHECKS and mode!='route_close'):
            assert gateway.checked and not gateway.started_tx
            assert (tx,rx)==(0,int(mode=='early_data')) and ms>=0,(mode,tx,rx,ms)
            if phase==12: assert ms>=150
        else:
            assert tx==(0 if mode in ('send_zero','send_error') else 19),(mode,tx)
            assert rx==dict(send_zero=0,send_error=0,route_close=0,route_partial=5,timeout=0,
                           header_nack=9,fragmented=21).get(mode,17),(mode,rx)
            assert ms>=150
        cases[mode]=dict(phase=phase,detail=detail,queries=queries,events=events,routeTx=tx,routeRx=rx,routeMs=ms)
        cases[mode].update(powerState=power,entityState=entity,statusRequests=packets,quick=quick,localMask=prop['localMask'])
        traces[mode]=gateway.trace
        if mode=='success':
            saved=prop.copy()
            gateway.reset('local')
            scan(3)
            assert prop.get('phase')==4 and not gateway.open and gateway.attempts==attempts+1
            assert all(prop[k]==v for k,v in saved.items() if k not in ('uptime','freeMB'))
        print('PASS',cpu,mode,cases[mode],flush=True)
    if cpu=='3.0':
        (BUILD/'replay.json').write_text(json.dumps(traces))
    return dict(model=cpu,processor='Cortex-A9' if cpu=='3.0' else 'Cortex-A15',
                lifecycle='pass',scenarios=cases,simulated_calls=unit.calls)

if __name__=='__main__':
    random.seed(3017)
    index=json.loads((STORE/'spappstore.json').read_text())
    app=index['apps'][0]
    archive=STORE/app['url']
    assert hashlib.sha256(archive.read_bytes()).hexdigest()==app['sha256']
    assert app['name']==NAME and app['id'].lower()=='0x000000b7' and app['ihu']==['3.0']
    gateway=Gateway()
    gateway.install()
    report={'scope':'ARM instructions, simulated HMI/CE and in-memory gateway. No vehicle or firmware.',
            'version':app['version'],'package_sha256':app['sha256'],'runs':[]}
    with tempfile.TemporaryDirectory() as tmp, ZipFile(archive) as z:
        assert z.testzip() is None
        exe=Path(tmp)/EXE
        exe.write_bytes(z.read(EXE))
        assert exe.read_bytes()==(BUILD/'pkg'/EXE).read_bytes()
        for f in ('qml/main.qml','qml/Data.js','tile_icon.png','ManifestFile.ini'):
            assert z.read(f)==(BUILD/'pkg'/f).read_bytes()
        for cpu in ('3.0','3.2'):
            report['runs'].append(run(cpu,tmp,exe,gateway))
    (BUILD/'simulation.json').write_text(json.dumps(report,indent=2)+'\n')
