const assert = require("assert"), vm=require("vm"), fs=require("fs"), path=require("path").win32;
const root="D:\\Root", primary=root+"\\A\\paper.pdf", source=root+"\\B\\paper.pdf.lnk", dest=root+"\\C\\alias.lnk";
async function check(mode) {
 const files=new Map([[primary,"main"],[source,"mirror"]]);
 const context={PathUtils:{...path,filename:path.basename},Zotero:{logError(e){throw e}},
 IOUtils:{exists:async f=>files.has(f)||f===path.dirname(source),remove:async f=>{assert.notEqual(f,primary);files.delete(f)}}};
 vm.runInNewContext(fs.readFileSync(__dirname+"/../content/zotlink.js","utf8"),context);
 const p=context.Zotero.ZotLink;
 let membership=[1,2,4], saves=0;
 const parent={getCollections:()=>membership,setCollections:ids=>membership=ids,saveTx:async()=>saves++};
 const a={id:1,key:"K",parentItem:parent,getFilePath:()=>primary};
 let index={K:{key:"K",itemID:1,path:primary,primaryPath:primary,fileID:"main",shortcutPaths:[source]}};
 const other=root+"\\C\\paper.pdf.lnk";
 if(mode==="duplicate"){membership.push(3);files.set(other,"second");index.K.shortcutPaths.push(other)}
 Object.assign(p,{_started:true,getAttachmentMoveRoot:()=>root,getAttachmentFileIndex:()=>({...index}),
 setAttachmentFileIndex:async x=>index=x,getIndexedAttachment:async()=>a,
 getCollectionPathByID:id=>["ABCD"[id-1]],ensureCollectionPath:async(_,parts)=>{assert.equal(parts.join("/"),"C");return 3},
 getShortcutTargetPath:async()=>mode==="wrong"?"other":primary,
 getExistingPathWithFileID:async(f,id)=>files.get(f)===id?f:"",
 getWindowsFileIDsWithPython:async paths=>new Map(paths.filter(f=>files.has(f)).map(f=>[p.normalizePathForCompare(f),{fileID:files.get(f)}])),
 findFileOutsideRootByRecordedID:async()=>"",listFilesRecursive:async()=>[...files.keys()]});
 if(mode.startsWith("legacy")){
  const next=root+"\\Group\\B\\paper.pdf.lnk";
  membership=[1,2]; files.delete(source);files.set(next,"mirror");
  p.getCollectionPathByID=id=>id===2?["Group","B"]:["ABCD"[id-1]];
  p.getWindowsFileIDQuiet=async f=>({fileID:files.get(f)});
  if(mode==="legacyWrong")p.getShortcutTargetPath=async()=>"unrelated";
  await p.reconcileShortcutFiles(root);
  assert.equal(saves,0);
  assert.equal(index.K.shortcutPaths[0],mode==="legacy"?next:source);
  if(mode==="legacy")assert.equal(index.K.shortcutFiles[0].fileID,"mirror");
  return;
 }
 await p.reconcileShortcutFiles(root);
 assert.equal(index.K.shortcutFiles[0].collectionID,2);
 const target=mode==="primary"?primary+".lnk":dest;
 if(mode!=="copy")files.delete(source);
 files.set(target,mode==="copy"?"copy":"mirror");
 await p.reconcileShortcutFiles(root,mode==="offline"?null:[{kind:mode==="rename"?"Renamed":"Created",path:target}]);
 const skip=["copy","wrong"].includes(mode);
 assert.equal(saves,skip?0:1);
 assert.deepEqual([...membership].sort(),skip?[1,2,4]:mode==="primary"?[1,4]:[1,3,4]);
 assert.equal(files.has(target),!["duplicate","primary"].includes(mode));
 assert.equal(index.K.primaryPath,primary);
 if(!skip&&files.has(target))assert.equal(index.K.shortcutFiles[0].path,target);
}
(async()=>{for(const mode of ["legacy","legacyWrong","move","rename","offline","copy","wrong","duplicate","primary"])await check(mode);
 console.log("9 shortcut scenarios passed")})().catch(e=>{console.error(e);process.exitCode=1});
