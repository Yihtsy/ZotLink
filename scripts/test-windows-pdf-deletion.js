"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs"), vm = require("node:vm"), path = require("node:path").win32;
async function run(mode) {
 const root = "D:\\库", sid = "S-1-5-21-20", file = root+"\\A\\例.pdf", target = root+"\\B\\例.pdf";
 const bin="D:\\$Recycle.Bin\\"+sid, recycled=bin+"\\$R123.pdf";
 const files = new Map([[root+"\\A","dir"],[root+"\\B","dir"],[recycled,"file"]]);
 if(mode==="collision") files.set(target,"other");
 if(mode==="folder") files.delete(root+"\\A");
 if(mode==="save") files.set(file,"replacement");
 const original=Buffer.from((mode==="mismatch"?target:file)+"\0","utf16le");
 const info=Buffer.alloc(28+original.length);info.writeUInt32LE(2);
 info.writeBigUInt64LE(BigInt(Date.now()+11644473600000)*10000n,16);original.copy(info,28);
 let trashed=[], mirrors=0, repaired=0, confirmed=0, errors=[];
 let parent={id:2,ids:["multi","collision","rollback","missing"].includes(mode)?[1,2]:[1],
  getCollections(){return this.ids.slice()},setCollections(ids){this.ids=ids},async save(){if(mode==="rollback")throw Error("db")}};
 const a={id:3,key:"K",libraryID:1,attachmentLinkMode:2,isFileAttachment:()=>true,parentItem:parent,
    attachmentPath:file,getFilePath(){return this.attachmentPath},setField(){},async save(){}};
 const Zotero={Libraries:{userLibraryID:1},Attachments:{LINK_MODE_LINKED_FILE:2},Items:{getAsync:async()=>a,trashTx:async ids=>trashed.push(...ids)},
   Collections:{get:()=>({})},DB:{executeTransaction:fn=>fn()},logError:e=>errors.push(e.message)};
 const IOUtils={exists:async p=>files.has(p),read:async()=>info,getChildren:async p=>p===bin && !["missing","move","permanent","cancel"].includes(mode)?[recycled]:[],
   move:async (src,dst,opt)=>{assert.ok(opt.noOverwrite && files.has(src) && !files.has(dst));files.set(dst,files.get(src));files.delete(src)}};
 const ctx={Zotero,IOUtils,PathUtils:{join:path.join,filename:path.basename},TextDecoder};
 vm.runInNewContext(fs.readFileSync(require("node:path").join(__dirname,"../content/zotlink.js"),"utf8"),ctx);
 const p=Zotero.ZotLink,session={root,removed:new Map(),created:new Map()};
 Object.assign(p,{_started:true,_windowsWatchSession:session,getWindowsCollectionFolderIndex:()=>({}),getAttachmentMoveRoot:()=>root,
  _attachmentIndex:{K:{itemID:3,key:"K",fileID:"file",path:file}},
  getBoolPref:k=>k==="syncWindowsPDFDeletes" && mode!=="off",getCollectionPathByID:id=>[id===1?"A":"B"],
  isPrimaryPDFAttachment:async()=>mode!=="supplement",getWindowsFileID:async p=>({fileID:files.get(p)}),
  getWindowsFileIDsWithPython:async paths=>new Map(paths.map(x=>[p.normalizePathForCompare(x),{fileID:files.get(x)}])),
  confirmPreferenceAction(){confirmed++;return mode==="permanent"},showStatus(){},
  buildFileIDMap:async()=>new Map(mode==="move"?[["file",target]]:[]),repairAttachmentLinkByFileID:async()=>repaired++,
  recordAttachmentFileID:async(a,path)=>assert.equal(path,target),syncAttachmentMirrors:async()=>mirrors++});
 await p.applyWindowsWatchEvents(session,[{kind:"Deleted",path:mode==="lnk"?file+".lnk":file,sid}]);
 if(["off","lnk"].includes(mode))return assert.ok(!session.pendingPDFDeletes?.size);
 await p.checkWindowsPDFDeletes(session);assert.equal(trashed.length,0);
 session.pendingPDFDeletes.get("K").time-=5000;
 await p.checkWindowsPDFDeletes(session);
 assert.deepEqual(trashed,mode==="supplement"?[3]:["single","permanent"].includes(mode)?[2]:[],mode);
 assert.equal(confirmed,Number(["cancel","permanent","mismatch"].includes(mode)),mode);
 assert.equal(repaired,Number(mode==="move"));assert.equal(mirrors,Number(mode==="multi"));
 assert.equal(errors.length,Number(["missing","collision","rollback"].includes(mode)),mode);
 if(mode==="multi"){assert.equal(files.get(target),"file");assert.equal(a.attachmentPath,target);assert.deepEqual(parent.ids,[2])}
 if(mode==="rollback")assert.equal(files.get(recycled),"file");
 if(mode==="collision")assert.equal(files.get(target),"other");
}
(async()=>{for(let mode of ["single","supplement","multi","missing","collision","cancel","permanent","move","folder","save","lnk","off","mismatch","rollback"])await run(mode);
 console.log("14 PDF deletion scenarios passed")})().catch(e=>{console.error(e);process.exitCode=1});
