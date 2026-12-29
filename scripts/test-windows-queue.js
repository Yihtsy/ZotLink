const vm=require("vm"), fs=require("fs"), assert=require("assert"), path=require("path").win32;
let now=1000000, files=new Map(), calls=[], resume, started;
const first=new Promise(resolve=>started=resolve);
const context={Zotero:{logError(){}},Date:{now:()=>now},TextEncoder,TextDecoder,
 PathUtils:{filename:path.basename,normalize:path.normalize,parent:path.dirname},
 IOUtils:{exists:async f=>f==="ipc"||files.has(f),getChildren:async()=>[...files.keys()],
 read:async f=>new TextEncoder().encode(JSON.stringify(files.get(f))),
 write:async(f,b)=>files.set(f,JSON.parse(new TextDecoder().decode(b))),remove:async f=>files.delete(f),
 stat:async f=>({type:f.endsWith(".pdf")?"regular":"directory"})}};
vm.runInNewContext(fs.readFileSync(__dirname+"/../content/zotlink.js","utf8"),context);
const p=context.Zotero.ZotLink;
Object.assign(p,{getWindowsFolderMenuDirectory:()=>"ipc",getAttachmentMoveRoot:()=>"D:\\Root",
 focusWindowsItem:async()=>{},importWindowsPDF:async f=>{
 calls.push(f);
 if(calls.length===1){started();await new Promise(r=>resume=r)}
 if(f.endsWith("9.pdf"))throw Error("synthetic failure");
 return 1;
}});
const key=(i,k)=>String(i).padStart(32,"0")+"."+k+".json";
function add(i,time=now){files.set(key(i,"request"),{action:"import-pdf",path:"D:\\Root\\"+i+".pdf",createdAt:time})}
(async()=>{
 add(1);const work=p.processWindowsFolderRequests();await first;
 for(let i=2;i<=8;i++)add(i);
 await p.processWindowsFolderRequests();
 for(let n=0;n<15;n++){now+=5000;await p.processWindowsFolderRequests();
 assert.deepEqual(files.get(key(8,"status")),{phase:"queued",time:now});}
 assert.equal(calls.length,1);
 resume();await work;await p.processWindowsFolderRequests();
 for(let i=1;i<=8;i++)assert.equal(files.get(key(i,"response")).ok,true);
 assert.equal(calls.length,8);assert.equal(new Set(calls).size,8);
 add(9);add(10,now-60001);add(11);files.set(key(11,"status"),{phase:"running"});
 await p.processWindowsFolderRequests();
 assert.equal(files.get(key(9,"response")).message,"synthetic failure");
 for(let i of [10,11])assert.equal(files.get(key(i,"response")).ok,false);
 assert.equal(calls.length,9);
 console.log("Queue: 8 single imports, 75s wait, failure, stale and restart guards passed");
})().catch(e=>{console.error(e);process.exitCode=1});
