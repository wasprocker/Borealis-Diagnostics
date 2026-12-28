// Display conversion for the eight read-only identifiers. A null result is never zero.
var modules=["ECM","TCM","CEM","DIM","CCM","BCM"]
var names=["Engine","Transmission","Central electronics","Driver display","Climate","Brakes"]
var fields=["Starter battery","Charge","Auxiliary battery","Gearbox oil","Boost air","Cabin","Since service","Battery current"]
var sources=["CEM  40CD","CEM  4028","CEM  417E","TCM  DA3B","ECM  0341","CCM  9843","DIM  D903","CEM  4090"]
var units=["V","%","V","°C","°C","°C","km","A"]
function hex(x,n) { return ("00000000"+x.toString(16).toUpperCase()).slice(-n) }
function convert(i,x) {
    if (i<0 || i>=8 || x<0 || x>65535 || Math.floor(x)!==x) return null
    if ((i===2 || i===4 || i===5) && x>255) return null
    var y=[5+x/40,x/10,x/10,x>32767?x-65536:x,x*5/8-40,x*0.8-60,x,x/16-512][i]
    if (y< [0,0,0,-60,-40,-60,0,-512][i] || y> [25,100,25,220,119,144,65535,1000][i]) return null
    return y.toFixed([2,1,1,0,1,1,0,2][i])
}
function status(s) {
    var a=[]
    if(s&1) a.push("Failed")
    if(s&4) a.push("Pending")
    if(s&8) a.push("Confirmed")
    if(s&128) a.push("Warning")
    return (a.length?a.join(" / ")+"   ":"")+"0x"+hex(s,2)
}
function message(phase,detail) {
    var states=["Ready to read","Connecting to gateway","Requesting access","Reading modules","Scan finished",
        "Connection unavailable","No response in time","Access refused","Unexpected response","Scan stopped","Route rejected"]
    return states[phase] || "Unavailable"
}
function note(phase,detail,done,samples) {
    if(phase===0) return "Park before scanning. No codes will be cleared."
    if(phase===1 || phase===2) return "Waiting for the built-in gateway."
    if(phase===3) return "Stay parked until the scan stops."
    if(phase===4) return "Fault memories "+done+"/6    /    Readings "+samples+"/8"
    if(phase===5 && detail===0) return "Gateway closed the connection."
    if(phase===5 && detail===-1) return "Head unit timer unavailable."
    if(phase===5) return detail===10013?"Network access denied (10013).":"Socket "+detail+"   /   Built-in diagnostics unavailable."
    if(phase===6) return "Timed out at "+(!detail?"gateway":detail<=6?modules[detail-1]:sources[detail-7])+". Results may be incomplete."
    if(phase===7 || phase===10) return "Request refused with code 0x"+hex(detail,2)+"."
    return "Incomplete scan. Unread modules are unknown."
}
