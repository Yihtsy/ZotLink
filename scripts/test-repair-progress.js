const fs=require("fs"),vm=require("vm"),assert=require("assert"),path=require("path");
const history=[],status={set textContent(v){history.push(v)}};
let resume, batches=0;
const ctx={Zotero:{isWin:true,logError(e){throw e}},setInterval,clearInterval,setTimeout,
 IOUtils:{exists:async()=>true},PathUtils:{...path.win32,filename:path.win32.basename}};
vm.runInNewContext(fs.readFileSync(__dirname+"/../content/zotlink.js","utf8"),ctx);
const p=ctx.Zotero.ZotLink,items=Array.from({length:129},(_,i)=>({key:String(i),getFilePath:()=>"D:\\root\\"+i+".pdf",isFileAttachment:()=>true}));
const index=Object.fromEntries(items.map(a=>[a.key,{fileID:"abc",primaryPath:a.getFilePath()}]));
Object.assign(p,{_started:true,_windowsReconcileTask:new Promise(r=>resume=r),refreshWindowsCollectionFolderIndex:async()=>{},
 getAttachmentMoveRoot:()=>"D:\\root",getAllUserFileAttachments:async()=>items,getAttachmentFileIndex:()=>index,
 getWindowsFileIDsWithPython:async paths=>{batches++;return new Map(paths.map(x=>[p.normalizePathForCompare(x),{fileID:"abc"}]))},
 getDesiredAttachmentPathRecords:a=>[{path:a.getFilePath()}],setAttachmentFileIndex:async()=>{},showSoftReport(){},
 reconcileShortcutFiles:async()=>53});
const button={ownerDocument:{getElementById:()=>status},getAttribute:()=>"check",setAttribute(){}};
(async()=>{
 const task=p.handlePreferenceAction("repairAllLibraryLinks",button);
 assert(history.at(-1).includes("等待启动"));resume();await task;
 assert.equal(batches,2);assert.equal(button.disabled,false);
 assert(history.some(x=>x.includes("129/129")));
 assert(history.at(-1).includes("53 个")&&history.at(-1).includes("无法定位 0 个"),history.at(-1));
 console.log("Progress, batching and completion passed");
})().catch(e=>{console.error(e);process.exitCode=1});
