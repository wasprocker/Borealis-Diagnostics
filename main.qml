import QtQuick 2.0
import "Data.js" as D

Item {
    id: unit
    width: 768; height: 1024
    property int safeX: 0
    property int safeY: 0
    property int safeWidth: 0
    property int safeHeight: 0
    property int touchY: 0
    property int layoutState: 0
    property int nativeReady: 0
    property int localMask: -1
    property int quickMode: 0
    property int heldOpen: 0
    property bool displayOK: D.displayTest()
    property string testedAt: ""
    property string localResult: {
        if(localMask<0) return "Waiting for Sensus"
        var names=["TX","Route","DTC","Values","UDP","Display"]
        var failed=[]
        var bits=localMask | (displayOK?32:0)
        for(var i=0;i<6;i++) if(!(bits & (1<<i))) failed.push(names[i])
        return failed.length?"Failed   /   "+failed.join(", "):"6/6 passed"
    }
    property int uptime: -1
    property int freeMB: -1
    property int phase: 0
    property int detail: 0
    property int progress: -1
    property int serial: 0
    property int slotIndex: -1
    property int payload: 0
    property int flags: 0
    property int kind: 0
    property int tab: 0
    property int done: 0
    property int total: 0
    property int samples: 0
    property int notRun: 0
    property int step: 0
    property int tcpMs: -1
    property int powerState: -1
    property int powerDetail: 0
    property int powerMs: -1
    property int entityState: -1
    property int entityDetail: 0
    property int entityMs: -1
    property bool checking: powerState===-2 || entityState===-2
    function checkText(state,code,entity) {
        if(state===-1) return "Not run"
        if(state===-2) return "Checking..."
        if(state===-3) return "No reply"
        if(state===-4) return code===-1?"Send failed":"Socket error "+code
        if(state===-5) return "Invalid reply"
        if(state===-6) return "Stopped"
        if(state===-7) return "DoIP NACK 0x"+D.hex(code,2)
        if(entity) return (state===0?"Gateway":"Node")+"   /   "+(code&255)+" of "+(code>>8)+" in use"
        return state===0?"Not ready":state===1?"Ready":"Not supported"
    }
    property string powerLabel: checkText(powerState,powerDetail,false)
    property string entityLabel: checkText(entityState,entityDetail,true)
    property int routeTx: 0
    property int routeRx: 0
    property int routeMs: -1
    property string routeStats: routeMs<0?(step===2 && busy?"Waiting for reply":"No routing data"):"TX "+routeTx+(quickMode?" B":"/19 B")+"    RX "+routeRx+" B    "+routeMs+" ms"
    property bool previous: false
    property bool listLimited: total>listed
    property string stageNote: checking ? (powerState===-2?"Checking diagnostic power mode":"Checking DoIP connection capacity") :
                               phase===12 ? "TCP stayed open. No activation or module requests sent." :
                               phase===5 && detail===-4 ? "TCP   /   Closed before send    /    "+routeStats :
                               phase===8 && detail===-5 ? "Data before send    /    "+routeStats :
                               phase===5 && detail===0 && step===2 ? "TCP   /   Closed after send    /    "+routeStats :
                               D.note(phase,detail,done,samples,step,progress)
    property string summary: !canScan?"Waiting for Sensus":checking?"Checking gateway":phase===12?"Quick check finished":quickMode && phase===2?"Checking TCP":quickMode && phase===5 && powerState!==-1?"Quick check: TCP closed":phase===5 && powerState!==-1?"Module scan unavailable":(phase===4 && incomplete)?"Partial results":(phase===4 && listLimited)?"Code list limited":(phase===4 && notRun)?"Tests incomplete":D.message(phase,detail)
    property bool confirm: false
    property bool busy: phase>0 && phase<4
    property bool canScan: nativeReady===1 && (layoutState===3 || layoutState===4)
    property bool incomplete: phase>4 || (phase===4 && (done<6 || samples<8))
    property int listed: codes.count
    property int banner: layoutState===3 && touchY>safeY && touchY<safeY+safeHeight-100 ? touchY-safeY : 0
    property string stamp: ""
    property color mint: "#79e5c8"
    property color amber: "#ffc074"
    property color ink: "#f1f7fa"
    property color dim: "#a6bbc9"
    signal fullScreenAsked()
    signal scanAsked(int mode)
    signal cancelAsked()
    ListModel { id: modules }
    ListModel { id: values }
    ListModel { id: codes }
    function resetData() {
        done=0; total=0; samples=0; stamp=""; notRun=0; previous=false
        scroll.cancelFlick(); scroll.contentY=0
        faults.cancelFlick(); faults.positionViewAtBeginning()
        codes.clear()
        for(var i=0;i<6;i++) {
            if(i<modules.count) modules.set(i,{result:"Unread",tone:0})
            else modules.append({result:"Unread",tone:0})
        }
        for(var j=0;j<8;j++) {
            if(j<values.count) values.set(j,{result:"Unread",tone:0})
            else values.append({result:"Unread",tone:0})
        }
    }
    Component.onCompleted: resetData()
    onLayoutStateChanged: {
        confirm=false
        if(layoutState!==3 && layoutState!==4) {
            if(busy) cancelAsked()
            if(phase>=4) previous=true
        }
    }
    onPhaseChanged: {
        if(phase>0 && phase<4) step=phase
        if(phase>=4) stamp=Qt.formatDateTime(new Date(),"dd MMM  hh:mm")
        if((phase===5 && powerState!==-1) || (quickMode && phase>=4)) {
            tab=3
            scroll.cancelFlick(); scroll.contentY=0
        }
    }
    onSerialChanged: {
        var i=slotIndex, val, tone
        if(i<0 || i>=14) return
        if(kind===1 && i<6) {
            codes.append({src:D.modules[i],code:D.hex(payload,6),info:D.status(flags),raw:D.hex(flags,2)})
            return
        }
        if(kind===2 && i<6) {
            done++; total+=payload; notRun+=flags
            val=D.memoryResult(payload,flags)
            tone=payload || flags?2:1
        } else if(kind===5 && i>=6) {
            var reading=D.convert(i-6,payload)
            if(reading!==null) samples++
            val=reading===null?"Out of range":reading+" "+D.units[i-6]
            tone=reading===null?2:1
        } else {
            val=(kind===3?"NRC ":"Route ")+D.hex(payload,2); tone=2
        }
        if(i<6) modules.set(i,{result:val,tone:tone})
        else values.set(i-6,{result:val,tone:tone})
    }
    function runLocal() {
        if(!canScan || busy || confirm) return
        localMask=-1
        displayOK=D.displayTest()
        scanAsked(3)
        testedAt=Qt.formatDateTime(new Date(),"hh:mm:ss")
    }
    function start(mode) {
        if(!canScan || busy || !confirm) return
        confirm=false; resetData()
        displayOK=D.displayTest()
        testedAt=Qt.formatDateTime(new Date(),"hh:mm:ss")
        if(mode===2) tab=3
        scanAsked(mode)
    }
    onTabChanged: {
        scroll.cancelFlick(); scroll.contentY=0
        faults.cancelFlick(); faults.positionViewAtBeginning()
    }
    Rectangle {
        id: panel
        x: safeX; y: safeY+banner
        width: safeWidth>0?safeWidth:unit.width
        height: safeHeight>0?safeHeight-banner:unit.height
        color: "#0a131c"; clip: true
        property bool small: height<600
        Row {
            id: top
            x: 18; y: 10; spacing: 12
            Image { source: "../icon.png"; width: 54; height: 54 }
            Column {
                width: panel.width-(layoutState===3?355:275)
                Text { color: ink; font.pixelSize: 26; font.bold: true; text: "Pontus Diagnostics" }
                Text { color: previous?amber:dim; font.pixelSize: 17; text: previous?"PREVIOUS SCAN    /    READ ONLY":"IHU 3.0    /    READ ONLY" }
            }
            Rectangle {
                visible: layoutState===3; width: 68; height: 56; radius: 8
                color: "#24394b"
                Text { anchors.centerIn: parent; text: "Full"; font.pixelSize: 20; color: ink }
                MouseArea { anchors.fill: parent; onClicked: unit.fullScreenAsked() }
            }
            Rectangle {
                width: 158; height: 56; radius: 8
                color: busy?amber:canScan?mint:dim
                Text { anchors.centerIn: parent; text: busy?"Stop":!canScan?"Unavailable":phase===0?"Scan car":"Scan again"; color: "#062329"; font.bold: true; font.pixelSize: 22 }
                MouseArea { anchors.fill: parent; enabled: canScan || busy
                    onClicked: { if(busy) unit.cancelAsked(); else unit.confirm=true }
                }
            }
        }
        Rectangle {
            id: stateBox
            x: 18; y: 78; width: parent.width-36; height: panel.small?76:114
            color: "#132635"; radius: 10
            Rectangle { width: 5; height: parent.height; radius: 2; color: incomplete || !canScan || total || notRun?amber:mint }
            Text { x: 18; y: panel.small?7:19; width: parent.width-215
                font.pixelSize: panel.small?23:28; font.bold: true; color: ink; elide: Text.ElideRight
                text: unit.summary }
            Text { anchors.right: parent.right; anchors.rightMargin: 16; y: panel.small?11:24
                color: dim; font.pixelSize: 19; text: busy?(progress<0?"":(progress+1)+" / 14"):stamp }
            Text { x: 18; y: panel.small?40:65; width: parent.width-30; elide: Text.ElideRight
                color: dim; font.pixelSize: panel.small?18:21; text: canScan?unit.stageNote:"Scanning needs an active Sensus view." }
            Rectangle { anchors.bottom: parent.bottom; height: 3; color: mint; visible: busy; width: parent.width*(progress+1)/14 }
        }
        Row {
            id: tabs
            x: 18; y: stateBox.y+stateBox.height+5
            Repeater {
                model: 4
                Item {
                    width: (panel.width-36)/4; height: 57
                    Text { anchors.centerIn: parent; text: ["Modules","Faults"+(total?" ("+total+")":""),"Readings","System"][index]
                        font.pixelSize: 21; color: tab===index?mint:dim; font.bold: tab===index }
                    Rectangle { anchors.bottom: parent.bottom; height: 3; width: parent.width; color: tab===index?mint:"#223747" }
                    MouseArea { anchors.fill: parent; onClicked: unit.tab=index }
                }
            }
        }
        Flickable {
            id: scroll
            visible: tab!==1
            x: 18; y: tabs.y+62; width: parent.width-36; height: parent.height-y-6
            clip: true; contentWidth: width; contentHeight: body.height
            boundsBehavior: Flickable.StopAtBounds
            Column {
                id: body; width: scroll.width
                Column {
                    visible: tab===0; width: parent.width
                    Repeater {
                        model: modules
                        Item {
                            width: body.width; height: panel.small?62:86
                            Text { x: 10; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 21; font.bold: true; color: dim; text: D.modules[index] }
                            Text { x: 94; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 22; color: ink; text: D.names[index] }
                            Text { anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter
                                font.pixelSize: 21; color: tone===2?amber:tone===1?mint:dim; text: phase===3 && progress===index?"Reading...":result }
                            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: "#223747" }
                        }
                    }
                }
                Column {
                    visible: tab===2; width: parent.width
                    Text { width: parent.width; height: 40; verticalAlignment: Text.AlignVCenter; font.pixelSize: 18; color: dim; text: "Snapshot    /    "+samples+" of 8 values    /    Scan again to refresh" }
                    Grid {
                        columns: 2; spacing: 10
                        Repeater {
                            model: values
                            Rectangle {
                                width: (body.width-10)/2; height: panel.small?103:124; color: "#162634"; radius: 10
                                Text { x: 15; y: 10; color: ink; font.pixelSize: 20; text: D.fields[index] }
                                Text { x: 15; y: panel.small?35:42; color: tone===1?mint:tone===2?amber:dim; font.pixelSize: 29; font.bold: true; text: result }
                                Text { x: 15; y: parent.height-28; color: dim; font.pixelSize: 16; text: D.sources[index] }
                            }
                        }
                    }
                }
                Column {
                    visible: tab===3; width: parent.width; spacing: 9
                    Text { height: 4; text: "" }
                    Text { font.pixelSize: 22; color: ink; text: "Pontus Diagnostics 0.3.6    /    198.18.32.1    /    13400" }
                    Repeater {
                        model: 4
                        Rectangle {
                            width: body.width; height: panel.small?45:53; radius: 7; color: "#152735"
                            property int elapsed: [unit.tcpMs,unit.routeMs,unit.powerMs,unit.entityMs][index]
                            property string result: [
                                unit.tcpMs>=0?"Opened":unit.step===1?(unit.busy?"Opening...":unit.phase===9?"Stopped":"Did not open"):"Not run",
                                unit.heldOpen?"Open at check":unit.powerState!==-1?(unit.routeTx?"Closed after send":"Closed before send"):
                                    unit.step===3?"Accepted":unit.step!==2?"Not run":unit.busy?"Waiting...":unit.phase===7?"Refused":unit.phase===9?"Stopped":"No activation",
                                unit.powerLabel,unit.entityLabel][index]
                            Text { x: 13; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 19; color: dim
                                text: ["TCP connection",unit.quickMode?"TCP hold":"TCP routing","UDP power mode","UDP capacity"][index] }
                            Text { x: 222; width: parent.width-338; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                                font.pixelSize: 20; color: ink; text: parent.result }
                            Text { anchors.right: parent.right; anchors.rightMargin: 13; anchors.verticalCenter: parent.verticalCenter
                                font.pixelSize: 18; color: dim; text: parent.elapsed<0?"":parent.elapsed+" ms" }
                        }
                    }
                    Text { font.pixelSize: 19; color: dim; text: (unit.quickMode?"Quick check":"TCP routing")+"    /    "+unit.routeStats }
                    Rectangle {
                        width: body.width; height: 85; radius: 8; color: "#152735"
                        Text { x: 13; y: 10; font.pixelSize: 19; color: dim
                            text: "App self-test (offline)"+(testedAt?"    /    "+testedAt:"") }
                        Text { x: 13; y: 40; font.pixelSize: 19; color: unit.localMask===31 && unit.displayOK?mint:amber
                            width: parent.width-210; wrapMode: Text.Wrap; text: unit.localResult }
                        Rectangle {
                            objectName: "selfTestButton"
                            anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter
                            width: 166; height: 57; radius: 8; color: canScan && !busy?"#264b58":"#203343"
                            Text { anchors.centerIn: parent; text: "Self-test"; color: canScan && !busy?mint:dim; font.pixelSize: 21; font.bold: true }
                            MouseArea { anchors.fill: parent; enabled: canScan && !busy; onClicked: unit.runLocal() }
                        }
                    }
                    Text { font.pixelSize: 19; color: dim; width: parent.width; wrapMode: Text.Wrap
                        text: quickMode ? "Quick check sends no TCP data. UDP status and offline tests cannot confirm module access." :
                              powerState!==-1 ? "TCP closed without a reply. No modules were queried. UDP status alone cannot confirm module access." :
                              "If TCP closes without a reply, the app checks diagnostic readiness and connection capacity over UDP." }
                    Text { font.pixelSize: 19; color: dim; text: "Uptime    "+(uptime<0?"Unknown":uptime+" min")+"       HDD3 free    "+(freeMB<0?"Unknown":freeMB+" MB") }
                    Text { width: parent.width; font.pixelSize: 18; color: dim; wrapMode: Text.Wrap
                        text: "Offline checks use sample data only. Unread means no valid result. Times include polling delays." }
                }
            }
        }
        ListView {
            id: faults
            objectName: "faultList"
            visible: tab===1
            x: scroll.x; y: scroll.y; width: scroll.width; height: scroll.height
            clip: true; spacing: 8; model: codes
            boundsBehavior: Flickable.StopAtBounds
            header: Item {
                width: faults.width; height: legend.height+16
                Text {
                    id: legend; objectName: "faultLegend"; width: parent.width; y: 4; color: dim; font.pixelSize: 19; wrapMode: Text.Wrap
                    text: (unit.listLimited?"Showing "+unit.listed+" of "+unit.total+" codes (max 32 per module).":unit.total>0?"UDS codes and test status.":unit.done===0?"No fault memories read yet.":"No fault flags returned. Read "+unit.done+" of 6 modules.")+
                        (unit.notRun?"  "+unit.notRun+" incomplete test"+(unit.notRun===1?"":"s")+" excluded.":"")
                }
            }
            delegate: Rectangle {
                objectName: "faultCard"
                width: faults.width; height: infoLine.height+58; color: "#172733"; radius: 8
                Text { x: 14; y: 8; color: amber; font.pixelSize: 24; font.bold: true; text: src+"   "+code }
                Text { anchors.right: parent.right; anchors.rightMargin: 14; y: 12; color: dim; font.pixelSize: 19; text: "Status 0x"+raw }
                Text { id: infoLine; x: 14; y: 43; width: parent.width-28; wrapMode: Text.Wrap; color: ink; font.pixelSize: 19; text: info }
            }
        }
        Rectangle {
            visible: confirm; anchors.fill: parent; color: "#0e1e2b"
            MouseArea { anchors.fill: parent }
            Column {
                anchors.centerIn: parent; width: parent.width-84; spacing: 18
                Text { color: ink; font.pixelSize: 30; font.bold: true; text: "Is the car parked?" }
                Text { color: dim; width: parent.width; font.pixelSize: 22; wrapMode: Text.Wrap
                    text: "Quick check tests TCP and UDP only. Full scan can also read modules. Both replace the previous scan. Stay parked and stop if a warning appears." }
                Row {
                    spacing: 16
                    Repeater {
                        model: 3
                        Rectangle { width: (panel.width-116)/3; height: 66; radius: 9; color: index===2?mint:index===1?"#265765":"#2a4052"
                            Text { anchors.centerIn: parent; font.pixelSize: 21; color: index===2?"#062329":ink; text: ["Cancel","Quick check","Full scan"][index] }
                            MouseArea { anchors.fill: parent; onClicked: { if(index) unit.start(index===1?2:1); else unit.confirm=false } }
                        }
                    }
                }
            }
        }
    }
}
