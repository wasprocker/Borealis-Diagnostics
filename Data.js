// Display conversion for the eight read-only identifiers. A null result is never zero.
var modules=["ECM","TCM","CEM","DIM","CCM","BCM"]
var names=["Engine","Transmission","Central electronics","Driver display","Climate","Brakes"]
var fields=["Starter battery","Charge","Auxiliary battery","Gearbox oil","Boost air","Cabin","Since service","Battery current"]
var sources=["CEM  40CD","CEM  4028","CEM  417E","TCM  DA3B","ECM  0341","CCM  9843","DIM  D903","CEM  4090"]
var units=["V","%","V","°C","°C","°C","km","A"]
function hex(x,n) { return ("00000000"+x.toString(16).toUpperCase()).slice(-n) }
function displayTest() {
    var raw=[308,753,126,65531,98,101,8432,8192]
    var expected=["12.70","75.3","12.6","-5","21.3","20.8","8432","0.00"]
    for(var i=0;i<8;i++) if(convert(i,raw[i])!==expected[i]) return false
    return convert(1,65535)===null && hex(0x30100,6)==="030100" && status(9)==="Failed last test / Confirmed"
}
function convert(i,x) {
    if (i<0 || i>=8 || Math.floor(i)!==i || x<0 || x>65535 || Math.floor(x)!==x) return null
    if ((i===2 || i===4 || i===5) && x>255) return null
    var y=[5+x/40,x/10,x/10,x>32767?x-65536:x,x*5/8-40,x*0.8-60,x,x/16-512][i]
    if (y< [0,0,0,-60,-40,-60,0,-512][i] || y> [25,100,25,220,119,144,65535,1000][i]) return null
    // Round half steps before formatting. 5 + 309/40 lands just below 12.725 in binary.
    if (i===0) return ((500+Math.round(x*5/2))/100).toFixed(2)
    return y.toFixed([2,1,1,0,1,1,0,2][i])
}
function status(s) {
    var a=[]
    if(s&1) a.push("Failed last test")
    if(s&2) a.push("Failed this cycle")
    if(s&4) a.push("Pending")
    if(s&8) a.push("Confirmed")
    if(s&16) a.push("Not tested since clear")
    if(s&32) a.push("Failed since clear")
    if(s&64) a.push("Not tested this cycle")
    if(s&128) a.unshift("Warning requested")
    return a.join(" / ")
}
function target(step,i) {
    if(step===1) return "TCP connection"
    if(step===2) return "Gateway routing"
    if(step===3 && i>=0 && i<14) return i<6?modules[i]+" fault memory":sources[i-6]
    return "Gateway"
}
function memoryResult(count,notRun) {
    var label=count+" code"+(count===1?"":"s")
    if(!notRun) return label
    return (count?label+" / ":"")+notRun+" incomplete"
}
function message(phase,detail) {
    var states=["Ready to read","Connecting to gateway","Requesting access","Reading modules","Scan finished",
        "Connection unavailable","No response in time","Access refused","Unexpected response","Scan stopped","Route rejected","DoIP header rejected"]
    return states[phase] || "Unavailable"
}
function note(phase,detail,done,samples,step,i) {
    var at=target(step,i)
    if(phase===0) return "Park before scanning. No codes will be cleared."
    if(phase===1 || phase===2) return "Waiting for the built-in gateway."
    if(phase===3) return at+"   /   Stay parked."
    if(phase===4) return "Fault memories "+done+"/6    /    Readings "+samples+"/8"
    if(phase===5 && detail===0) return at+"   /   Connection closed."
    if(phase===5 && detail===-1) return "Head unit timer unavailable."
    if(phase===5 && detail===-2) return "TCP connection failed."
    if(phase===5 && detail===-3) return at+"   /   Send stopped."
    if(phase===5) return at+"   /   "+(detail===10013?"Access denied (10013)":detail===10061?"Refused (10061)":"Socket error "+detail)
    if(phase===6) return at+" timed out. Results may be incomplete."
    if(phase===7 || phase===10) return at+"   /   "+(phase===10?"DoIP NACK":step===3?"UDS NRC":"Routing reply")+" 0x"+hex(detail,2)
    if(phase===8) return at+"   /   Invalid response. Scan stopped."
    if(phase===9) return "Stopped at "+at+". Unread items are unknown."
    if(phase===11) return at+"   /   Header NACK 0x"+hex(detail,2)
    return "Incomplete scan. Unread modules are unknown."
}
