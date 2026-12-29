const fs = require("fs"), vm = require("vm"), assert = require("node:assert/strict");
let count = 0, enabled, callback, config;
const context = {TextEncoder,PathUtils:require("path").win32,
    IOUtils:{write:async(file,data)=>{config=JSON.parse(new TextDecoder().decode(data))}},
    setTimeout(fn){callback=fn;return 1},
    Zotero:{debug(){},Prefs:{get(k){if(k.endsWith("showOperationNotices"))return enabled}},
    getMainWindow:()=>({document:{readyState:"complete",hasFocus:()=>true},windowState:1,STATE_MINIMIZED:2}),
    ProgressWindow:class{constructor(){count++} changeHeadline(){} addDescription(){} show(){} startCloseTimer(){}}}};
vm.runInNewContext(fs.readFileSync(__dirname+"/../content/zotlink.js","utf8"),context);
const p=context.Zotero.ZotLink;
p.getWindowsFolderMenuDirectory=()=>"C:\\test";
(async()=>{
    p.showStatus("on"); assert.equal(count,1);
    enabled=false;
    p.showStatus("off"); assert.equal(p.createProgressWindow("off","test"),null);
    assert.equal(count,1);
    p._started=true;p.queueStartupNotice("startup");callback();assert.equal(count,2);
    await p.writeRenameTemplate();assert.equal(config.showOperationNotices,false);
    enabled=true;p.showStatus("again");assert.equal(count,3);
    console.log("Operation notice toggle and startup exemption passed");
})().catch(e=>{console.error(e);process.exitCode=1});
