const assert=require("assert"),vm=require("vm"),fs=require("fs");
const rows=["L1","C1","C2"], open=new Set(["L1","C1"]);
const tree={get rowCount(){return rows.length},getRow:i=>({id:rows[i]}),
 getParentIndex:i=>[ -1,0,0,2,3,2 ][i], getRowIndexByID:id=>rows.indexOf(id),
 isContainerOpen:i=>open.has(rows[i]),toggleOpenState:async i=>open.delete(rows[i])};
const c={Zotero:{getMainWindow:()=>({ZoteroPane:{collectionsView:tree}})}};
vm.runInNewContext(fs.readFileSync(__dirname+"/../content/zotlink.js","utf8"),c);
const p=c.Zotero.ZotLink, snapshot=p.snapshotWindowsTree();
rows.push("C3","C4","C5");for(const id of rows)open.add(id);
p.restoreWindowsTree(snapshot,4).then(()=>{
 assert.deepEqual([...open],["L1","C1","C2","C3"]);
 console.log("Path-only expansion passed");
}).catch(e=>{console.error(e);process.exitCode=1});
