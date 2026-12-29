"use strict";
const assert=require("node:assert/strict"), vm=require("node:vm"), fs=require("node:fs"),path=require("node:path");
const root="D:\\Archive",pdf=root+"\\子目录\\文献.pdf";
let current=pdf, ids=[], rows=[{storedPath:"attachments:子目录/文献.pdf",attachmentID:2,attachmentKey:"K"}];
const a={isFileAttachment:()=>true,key:"K",parentItemID:1,getFilePath:()=>current};
const Zotero={Libraries:{userLibraryID:1},Attachments:{LINK_MODE_LINKED_FILE:2},Collections:{get:()=>({})},
 Items:{getAsync:async id=>id===2?a:{libraryID:1,getCollections:()=>[33],getAttachments:()=>id===1?[2]:[],getField:()=>"Paper "+id}},
 DB:{queryAsync:async sql=>sql.includes("itemAttachments")?rows:ids.map(itemID=>({itemID,fieldValue:"10.1234/test"}))}};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,"../content/zotlink.js"),"utf8"),{Zotero,IOUtils:{exists:async()=>false},
 PathUtils:{join:path.win32.join,filename:path.win32.basename,parent:path.win32.dirname}});
const p=Zotero.ZotLink;
Object.assign(p,{getAttachmentMoveRoot:()=>root,getCollectionPathByID:()=>["子目录"],_attachmentIndex:{K:{fileID:"abc"}},
 getWindowsFileIDsWithPython:async()=>new Map([[p.normalizePathForCompare(pdf),{fileID:"abc"}]]),
 extractIdentifierFromPDFMetadata:async()=>({type:"doi",value:"10.1234/test"})});
(async()=>{
 const r=await p.locateWindowsPDF(pdf);assert.equal(r.itemID,1);assert.equal(r.collectionID,33);
 current="D:\\Other\\文献.pdf";
 await assert.rejects(p.locateWindowsPDF(pdf),/完整路径/);
 ids=[1];await assert.rejects(p.locateWindowsPDF(pdf),e=>e.message.includes(current)&&e.message.includes("子目录")&&e.message.includes("相同 DOI"));
 ids.push(3);await assert.rejects(p.locateWindowsPDF(pdf),/Paper 3[\s\S]*已登记 PDF：无/);
 rows=[];ids=[];await assert.rejects(p.locateWindowsPDF(pdf),/完整路径/);
 let restored=false,focused=false,selected=[];
 Zotero.getMainWindow=()=>({windowState:2,STATE_MINIMIZED:2,restore(){restored=true},focus(){focused=true},
 ZoteroPane:{collectionsView:{selectByID:async()=>true},selectItem:async(id,opt)=>{if(opt.inLibraryRoot)selected=[id]},getSelectedItems:()=>selected}});
 await p.focusWindowsItem(1,33);assert.ok(restored&&focused);assert.deepEqual(selected,[1]);
 console.log("PDF location passed");
})().catch(e=>{console.error(e);process.exitCode=1});
