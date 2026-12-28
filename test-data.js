const assert=require("node:assert/strict"),vm=require("node:vm"),fs=require("node:fs");
let d={};
vm.runInNewContext(fs.readFileSync("Data.js","utf8"),d);
[308,753,126,65531,98,101,8432,8192].forEach((raw,i)=>{
    assert.equal(d.convert(i,raw),["12.70","75.3","12.6","-5","21.3","20.8","8432","0.00"][i])
});
assert.equal(d.convert(1,65535),null);
assert.equal(d.convert(3,32767),null);
assert.equal(d.convert(0,0xFFFF),null);
assert.equal(d.convert(0,NaN),null);
assert.equal(d.hex(0x30100,6),"030100");
assert.match(d.status(9),/Failed.*Confirmed/);
assert.match(d.note(4,0,6,0),/6\/6.*0\/8/);
assert.match(d.note(5,10013,0),/denied/);
assert.match(d.note(5,0,0),/closed/);
assert.match(d.note(5,-1,0),/timer/);
console.log("Pass: eight measurements, invalid data, status flags, partial results");
