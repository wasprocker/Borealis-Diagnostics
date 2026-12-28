"""Exercise the actual QML offscreen with synthetic events. Nothing talks to a vehicle."""
import os, json
os.environ['QT_QPA_PLATFORM']='offscreen'
os.environ['QT_QUICK_BACKEND']='software'
from pathlib import Path
from PyQt5.QtCore import QUrl, Qt, QPoint, QMetaObject, qInstallMessageHandler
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
p('safeWidth',748)
p('safeHeight',856)
p('nativeReady',1)
p('layoutState',4)
w.show()
QTest.qWait(120)
def click(x,y):
    QTest.mouseClick(w,Qt.LeftButton,Qt.NoModifier,QPoint(x,y))
    QTest.qWait(60)
def snapshot(name):
    grab=root.grabToImage()
    assert grab is not None
    for _ in range(100):
        QTest.qWait(20)
        if not grab.image().isNull(): break
    image=grab.image()
    assert not image.isNull()
    assert image.pixelColor(10,189 if name=="compact" else 10).alpha() == 255
    offset = 179 if name=="compact" else 0
    assert image.pixelColor(10,10+offset) != image.pixelColor(25,95+offset)
    assert image.copy(0,0,748,576 if name=='compact' else 856).save('build/'+name+'.png')
click(670,40)
assert root.property('confirm')
click(207,510)
assert not root.property('confirm')
traces=json.loads(Path('build/replay.json').read_text())
def replay(scenario):
    for k,v in traces[scenario]:
        assert p(k,v),k
    QTest.qWait(80)
asked=[]
root.scanAsked.connect(lambda:asked.append('scan'))
click(670,40)
click(535,510)
assert asked==['scan'] and not root.property('confirm')
replay('success')
assert root.property('total')==1 and root.property('done')==6 and root.property('samples')==8
for i,name in enumerate(['modules','faults','readings','system']):
    click(92+178*i,228)
    assert root.property('tab')==i
    snapshot(name)
p('layoutState',3)
p('safeHeight',576)
p('touchY',179)
QMetaObject.invokeMethod(root,'resetData')
assert root.property('total')==0 and root.property('done')==0
replay('blocked')
assert root.property('phase')==5 and root.property('detail')==10013
click(95,365)
assert root.property('tab')==0
snapshot('compact')
click(665,221)
assert root.property('confirm')
p('layoutState',2)
assert not root.property('confirm')
p('layoutState',4)
p('safeHeight',856)
for key in ('partial','denied','fragmented','cancel','invalid','timeout','security','route_nack','disconnect'):
    QMetaObject.invokeMethod(root,'resetData')
    replay(key)
    counts=(root.property('done'),root.property('samples'))
    assert counts=={'partial':(5,7),'fragmented':(6,8)}.get(key,(0,0)),(key,counts)
QTest.qWait(50)
assert not warnings, warnings
print('QML tabs, status handling, compact layout and confirmation passed.')


