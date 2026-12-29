const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");
let focused=false, callback, notices=[];
const win={windowState:3,STATE_MINIMIZED:2,document:{readyState:"complete",hasFocus:()=>focused}};
const context={Zotero:{getMainWindow:()=>win,debug(){},DB:{queryAsync:async()=>[
 {attachmentKey:"A",trashID:1},{attachmentKey:"B",parentTrashID:2},
 {attachmentKey:"C"},{attachmentKey:"D"}]}},
 setTimeout(fn){callback=fn;return 1}, clearTimeout(){callback=null}};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,"../content/zotlink.js"),"utf8"),context);
const p=context.Zotero.ZotLink;
Object.assign(p,{_started:true,_startupTime:Date.now(),_attachmentIndex:{A:{},B:{bindingPaused:"trash"},C:{fileID:"1"},D:{fileID:"1"},E:{}},
 async setAttachmentFileIndex(index){this._attachmentIndex=index},
 showStatus(text,ms){notices.push({text,ms});return {}}});
(async()=>{
 p._startupBindings=await p.reconcileAttachmentBindings(true);
 assert.equal(notices.length,0);
 p.reportStartupCheck("修复 2 个附件链接。");
 callback();assert.equal(notices.length,0);
 focused=true;win.windowState=2;callback();assert.equal(notices.length,0);
 win.windowState=3;callback();
 assert.equal(notices.length,1);
 assert.equal(notices[0].ms,8000);
 assert.match(notices[0].text,/清理失效索引 1 条.*回收站暂停绑定 2 条.*重复绑定已暂停 1 条.*修复 2 个附件链接.*总耗时/);
 p._startupBindings={cleaned:0,trashed:0,conflicts:0};
 p.getAttachmentMoveRoot=()=>"";
 await p.pollWindowsWatch();callback();
 assert.match(notices[1].text,/部分完成.*清理失效索引 0 条.*跳过路径检查/);
 p._startupBindings={cleaned:0,trashed:0,conflicts:0};
 p.reportStartupCheck("修复 0 个附件链接。");callback();
 assert.match(notices[2].text,/启动检查完成.*修复 0 个附件链接/);
 console.log("Startup notice passed");
})().catch(e=>{console.error(e);process.exitCode=1});
