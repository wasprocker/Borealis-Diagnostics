"""Exercise the actual QML offscreen with synthetic events. Nothing talks to a vehicle."""
import os, json
os.environ['QT_QPA_PLATFORM']='offscreen'
os.environ['QT_QUICK_BACKEND']='software'
from pathlib import Path
from PyQt5.QtCore import QUrl, Qt, QPoint, QPointF, QMetaObject, QObject, qInstallMessageHandler
from PyQt5.QtGui import QGuiApplication
from PyQt5.QtQuick import QQuickView
from PyQt5.QtTest import QTest

app=QGuiApplication([])
warnings=[]
def record(kind,context,message):
    print(message)
    if '.qml:' in message or 'ReferenceError' in message or 'TypeError' in message:
        warnings.append(message)
qInstallMessageHandler(record)
w=QQuickView()
w.setSource(QUrl.fromLocalFile(str(Path('build/pkg/qml/main.qml').resolve())))
root=w.rootObject()
assert root is not None, w.errors()
p=root.setProperty
def layout(state):
    p('safeX',8)
    p('safeWidth',748)
    p('safeY',320 if state==3 else 80)
    p('safeHeight',576 if state==3 else 856)
    p('touchY',499 if state==3 else 80)
    p('layoutState',state)
    QTest.qWait(60)
    assert root.property('banner')==(179 if state==3 else 0)
asked=[]
root.scanAsked.connect(lambda mode:asked.append({1:'scan',2:'quick',3:'local'}[mode]))
root.cancelAsked.connect(lambda:asked.append('stop'))
root.fullScreenAsked.connect(lambda:asked.append('full'))
p('nativeReady',1)
w.show()
QTest.qWait(120)
def click(x,y):
    QTest.mouseClick(w,Qt.LeftButton,Qt.NoModifier,QPoint(x+root.property('safeX'),y+root.property('safeY')))
    QTest.qWait(60)
def snapshot(name):
    grab=root.grabToImage()
    assert grab is not None
    for _ in range(100):
        QTest.qWait(20)
        if not grab.image().isNull(): break
    image=grab.image()
    assert not image.isNull()
    image=image.copy(8,root.property('safeY'),748,root.property('safeHeight'))
    assert image.pixelColor(10,189 if name=="compact" else 10).alpha() == 255
    offset = 179 if name=="compact" else 0
    if name=='choices':
        assert image.pixelColor(10,10)!=image.pixelColor(650,510)
    else:
        assert image.pixelColor(10,10+offset) != image.pixelColor(25,95+offset)
    assert image.save('build/'+name+'.png')
click(670,40)
assert not root.property('confirm') and not root.property('canScan') and not asked
layout(4)
click(670,40)
assert root.property('confirm') and not asked
snapshot('choices')
click(207,510)
assert not root.property('confirm') and not asked
traces=json.loads(Path('build/replay.json').read_text())
def replay(scenario):
    for k,v in traces[scenario]:
        assert p(k,v),k
    QTest.qWait(80)
click(670,40)
assert not asked
click(535,510)
assert asked==['scan'] and not root.property('confirm')
p('phase',3)
click(670,40)
assert asked==['scan','stop'] and not root.property('confirm')
replay('cancel')
click(670,40)
click(535,510)
assert asked==['scan','stop','scan']
replay('success')
assert not root.property('incomplete')
assert root.property('total')==1 and root.property('done')==6 and root.property('samples')==8
for i,name in enumerate(['modules','faults','readings','system']):
    click(92+178*i,228)
    assert root.property('tab')==i
    snapshot(name)
layout(3)
QMetaObject.invokeMethod(root,'resetData')
assert root.property('total')==0 and root.property('done')==0
replay('blocked')
assert root.property('phase')==5 and root.property('detail')==10013
click(95,365)
assert root.property('tab')==0
snapshot('compact')
click(520,221)
assert asked==['scan','stop','scan','full']
click(665,221)
assert root.property('confirm')
p('layoutState',2)
assert not root.property('confirm')
layout(4)
faults=root.findChild(QObject,'faultList')
assert faults is not None
def cards():
    return [child for child in faults.property('contentItem').childItems() if child.objectName()=='faultCard']
def legend_text():
    header=faults.property('headerItem')
    return next(t.property('text') for t in header.childItems() if t.objectName()=='faultLegend')
stages={'tcp_timeout':'TCP connection','timeout':'Gateway routing','security':'UDS NRC 0x33',
        'denied':'Routing reply 0x04','route_nack':'DoIP NACK 0x06','read_error':'ECM',
        'send_error':'Gateway routing','tcp_refused':'10061','oversize':'ECM','deadline':'9843',
        'short_cabin':'9843','short_service':'D903','header_nack':'Header NACK 0x04',
        'early_close':'Closed before send','early_data':'Data before send','early_reset':'10054',
        'route_close':'Closed after send','route_partial':'RX 5 B','send_zero':'Send stopped'}
checks={'early_close':('No reply','No reply'),'route_close':('Ready','Gateway   /   1 of 4 in use'),
        'quick_closed':('Ready','Gateway   /   1 of 4 in use'),'quick_open':('Ready','Gateway   /   1 of 4 in use'),
        'quick_quiet':('No reply','No reply'),'quick_nack':('DoIP NACK 0x01','Not run'),
        'not_ready':('Not ready','Node   /   1 of 1 in use'),'no_support':('Not supported','No reply'),
        'capacity_only':('No reply','Gateway   /   1 of 4 in use'),'udp_blocked':('Socket error 10013','Not run'),
        'power_nack':('DoIP NACK 0x01','Not run'),'entity_nack':('Ready','DoIP NACK 0x04'),
        'power_invalid':('Invalid reply','Not run'),'entity_invalid':('Ready','Invalid reply'),
        'udp_error':('Socket error 10054','Not run'),'stop_power':('Stopped','Not run'),'hide_entity':('Ready','Stopped')}
for key in traces:
    QMetaObject.invokeMethod(root,'resetData')
    replay(key)
    counts=(root.property('done'),root.property('samples'))
    complete=key in ('success','fragmented','pending','many','immediate','untested','priority')
    expected={'partial':(5,7),'no_readings':(6,0),'stop_active':(1,0),
              'hide_active':(1,0),'deadline':(6,5),'range':(6,5),
              'short_cabin':(6,5),'short_service':(6,6)}
    assert counts==((6,8) if complete else expected.get(key,(0,0))),(key,counts)
    assert root.property('incomplete')== (not complete),key
    if key in stages:
        assert stages[key] in root.property('stageNote'),(key,root.property('stageNote'))
    actual=(root.property('powerLabel'),root.property('entityLabel'))
    assert root.property('localResult')=='6/6 passed',(key,root.property('localResult'))
    if key.startswith('quick_'):
        assert root.property('tab')==3 and root.property('quickMode')==1
        assert root.property('routeTx')==0 and root.property('total')==0
        if key=='quick_open': snapshot('quick')
    assert actual==checks.get(key,('Not run','Not run')),(key,actual)
    if key in checks and root.property('phase')==5:
        assert root.property('tab')==3 and not root.property('checking')
    if key=='route_close':
        assert 'TX 19/19 B' in root.property('stageNote') and 'RX 0 B' in root.property('stageNote')
        click(625,228)
        snapshot('routing')
    if key=='early_close':
        assert 'TX 0/19 B' in root.property('stageNote') and 'RX 0 B' in root.property('stageNote')
        click(625,228)
        snapshot('before-send')
    if key=='untested':
        assert root.property('total')==0 and root.property('notRun')==18 and root.property('listed')==0
        assert root.property('summary')=='Tests incomplete'
        click(95,228)
        snapshot('untested')
    if key=='priority':
        assert root.property('total')==35 and root.property('listed')==32 and root.property('notRun')==3
        assert root.property('listLimited') and root.property('summary')=='Code list limited'
        click(269,228)
        assert 0<len(cards())<32,len(cards())
        assert 'Showing 32 of 35 codes' in legend_text() and '3 incomplete tests excluded' in legend_text(),legend_text()
        snapshot('priority')
        QMetaObject.invokeMethod(faults,'positionViewAtEnd')
        QTest.qWait(120)
        assert faults.property('contentY')>1000
    if key=='many':
        assert root.property('total')==33 and root.property('listed')==32
    if key=='no_readings':
        click(448,228)
        snapshot('partial')
# A real rescan must clear the prior result, even if the next connection fails immediately.
click(269,228)
assert root.property('total')==1
p('layoutState',2)
layout(4)
assert root.property('previous')
click(670,40)
click(207,510)
assert root.property('total')==1 and root.property('previous')
click(670,40)
click(535,510)
assert not root.property('previous') and not root.property('stamp')
replay('tcp_refused')
assert all(root.property(k)==0 for k in ('done','total','notRun','listed','samples'))
assert faults.property('count')==0
assert legend_text()=='No fault memories read yet.'
snapshot('refused')
click(670,40)
click(535,510)
replay('success')
assert root.property('done')==6 and root.property('samples')==8 and root.property('listed')==1
assert legend_text()=='UDS codes and test status.'
click(625,228)
button=root.findChild(QObject,'selfTestButton')
pos=button.mapToScene(QPointF(83,28))
assert 8<pos.x()<756 and 80<pos.y()<936
saved=root.property('stamp')
QTest.mouseClick(w,Qt.LeftButton,Qt.NoModifier,pos.toPoint())
QTest.qWait(60)
assert asked[-1]=='local' and root.property('localMask')==-1
p('localMask',27)
assert 'DTC' in root.property('localResult')
p('localMask',31)
assert root.property('localResult')=='6/6 passed' and root.property('stamp')==saved
assert root.property('total')==1 and root.property('done')==6 and root.property('samples')==8
click(670,40)
click(370,510)
assert asked[-1]=='quick' and not root.property('confirm')
replay('quick_quiet')
assert root.property('total')==0 and root.property('done')==0 and root.property('samples')==0
assert root.property('powerLabel')=='No reply' and root.property('heldOpen')==1
assert root.property('summary')=='Quick check finished'
QTest.qWait(50)
assert not warnings, warnings
print('QML tabs, status handling, compact layout and confirmation passed.')


