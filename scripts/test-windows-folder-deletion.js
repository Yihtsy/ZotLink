"use strict";
const assert = require("node:assert/strict");
const vm = require("node:vm"), fs = require("node:fs"), path = require("node:path").win32;
const root = "D:\\Library", old = root+"\\A", dest = root+"\\B\\main.pdf", sid = "S-1-5-21-10";
const bin = "D:\\$Recycle.Bin\\"+sid, recycled = bin+"\\$RABC";
async function scenario(mode) {
 const dirs = new Map([[root,"root"],[root+"\\B","B"]]);
 if (!["cut","cancel","permanent"].includes(mode)) {
   dirs.set(recycled,"folder"); dirs.set(recycled+"\\main.pdf","pdf");
 }
 if(mode==="cut") dirs.set(root+"\\X","folder");
 if(mode==="collision") dirs.set(dest,"other");
 if(mode==="recreated") dirs.set(old,"new");
 let trashed=[], synced=0, moved=0, confirmed=0, messages=[];
 const item=(id,ids)=>({id,getCollections(){return ids.slice()},setCollections(next){ids=next},isRegularItem:()=>true,
   getAttachments:()=>id===3?[30]:[],async save(){}});
 const single=item(1,[1,2]), mirror=item(2,[1,3]), primary=item(3,[1,3]);
 const a={key:"ATT",id:30,parentItem:primary,attachmentPath:old+"\\main.pdf",getFilePath(){return this.attachmentPath},
   isFileAttachment:()=>true,attachmentLinkMode:2,setField(){},async save(){}};
 const top={name:"A",libraryID:1,getChildItems:()=>[single,mirror,primary],async save(){if(mode==="rollback") throw Error("failed")}};
 const children={getChildItems:()=>[single]};
 const Zotero={Libraries:{userLibraryID:1},Collections:{get:id=>id===1?top:children},Attachments:{LINK_MODE_LINKED_FILE:2},
   Items:{getAsync:async ids=>ids.length?[a]:[],trash:async ids=>trashed.push(...ids)},DB:{executeTransaction:fn=>fn()},
   logError(e){if(mode!=="rollback") throw e}};
 const IOUtils={exists:async p=>dirs.has(p),stat:async()=>({type:"directory",lastModified:Date.now()}),getChildren:async p=>p===bin?[recycled].filter(x=>dirs.has(x)):[],
   makeDirectory:async()=>{},move:async (src,to,opt)=>{assert.ok(opt.noOverwrite && !dirs.has(to) && dirs.has(src));dirs.set(to,dirs.get(src));dirs.delete(src)}};
 const context={Zotero,IOUtils,PathUtils:{join:path.join,filename:path.basename}};
 vm.runInNewContext(fs.readFileSync(require("node:path").join(__dirname,"../content/zotlink.js"),"utf8"),context);
 const p=Zotero.ZotLink, session={root,removed:new Map(),created:new Map()};
 Object.assign(p,{_started:true,_windowsWatchSession:session,_attachmentIndex:{ATT:{fileID:"pdf",path:a.attachmentPath}},
   getParentPath:path.dirname,getAttachmentMoveRoot:()=>root,getBoolPref:()=>mode!=="off",
   getWindowsCollectionFolderIndex:()=>({1:{path:old,fileID:"folder"}}),
   buildCollectionPathSnapshotAsync:async()=>new Map([[1,{path:["A"]}],[2,{path:["A","sub"],parentID:1}],[3,{path:["B"]}]]),
   getCollectionPathByID:()=>["A"], getWindowsFileIDsWithPython:async paths=>new Map(paths.map(x=>[p.normalizePathForCompare(x),{fileID:dirs.get(x)}])),
   getWindowsFileID:async x=>({fileID:dirs.get(x)}),listFilesRecursive:async()=>[root+"\\X"],
   reconcileWindowsPathsOnStartup:async()=>moved++,confirmPreferenceAction:()=>{confirmed++;return mode==="permanent"},
   recordAttachmentFileID:async()=>{},syncAttachmentMirrors:async()=>synced++,showStatus:m=>messages.push(m)});
 await p.applyWindowsWatchEvents(session,[{kind:"Deleted",path:old,sid}]);
 await p.checkWindowsFolderDeletes(session);
 assert.equal(top.deleted,undefined);
 if(mode==="off") return assert.ok(!session.pendingDeletes);
 session.pendingDeletes.get(1).time-=5000;
 await p.checkWindowsFolderDeletes(session);
 if(mode==="rollback") return assert.equal(dirs.get(recycled+"\\main.pdf"),"pdf");
 if(["cut","cancel","recreated"].includes(mode)){
   assert.equal(top.deleted,undefined);assert.equal(moved,Number(mode==="cut"));assert.equal(confirmed,Number(mode==="cancel"));return;
 }
 assert.equal(top.deleted,true);assert.deepEqual(trashed,[1]);assert.deepEqual(mirror.getCollections(),[3]);assert.deepEqual(primary.getCollections(),[3]);
 assert.equal(synced,Number(mode==="normal"));
 if(mode==="normal"){assert.equal(a.attachmentPath,dest);assert.equal(dirs.get(dest),"pdf");assert.equal(confirmed,0)}
 else assert.match(messages[0],/手动恢复/);
 if(mode==="collision") assert.equal(dirs.get(dest),"other");
}
(async()=>{for(const mode of ["off","normal","cut","cancel","permanent","collision","recreated","rollback"]) await scenario(mode);
 console.log("8 Windows folder deletion scenarios passed");})().catch(e=>{console.error(e);process.exitCode=1});
