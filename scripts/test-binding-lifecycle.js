"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
let rows = [], messages = [], files = {};
const context = {
  Zotero: { DB: { queryAsync: async sql => {
    // Reproduce Zotero 10.0.3 DBConnection.queryAsync command detection.
    const op = sql.match(/^[^a-z]*[^ ]+/i)?.toString().toLowerCase();
    return op === "select" ? rows : undefined;
  } }, Notifier: { registerObserver: () => 1 }, logError: e => {throw e;} },
  PathUtils: { profileDir: "test", join: path.join },
  IOUtils: { writeUTF8: async (key, value) => files[key] = value,
    exists: async key => key in files, readUTF8: async key => files[key] }
};
vm.runInNewContext(fs.readFileSync(path.join(__dirname, "../content/zotlink.js"), "utf8"), context);
const p = context.Zotero.ZotLink;
p.showStatus = msg => messages.push(msg);
p.buildCollectionPathSnapshot = () => new Map();
p.buildCollectionPathSnapshotAsync = async () => new Map();
p.scheduleAttachmentFileIDIndexing = () => {};
p.registerAttachmentFileIDObserver();
const notify = async (event,id) => {
  p._attachmentFileIDObserver.notify(event,"item",[id],{});
  await p._bindingCheck;
};
const row = (attachmentKey,attachmentID) => ({attachmentKey,attachmentID,parentID:attachmentID+10});
const record = (key,itemID,fileID) => ({key,itemID,fileID,path:"D:/test.pdf"});
(async () => {
  rows = [row("A",1),row("C",3)];
  p._attachmentIndex = { A:record("A",1,"123"), C:record("C",3,"456"), stale:record("stale",4,"789") };
  await p.reconcileAttachmentBindings();
  assert.deepEqual(Object.keys(p.getAttachmentFileIndex()),["A","C"]);
  const old = p.getAttachmentFileIndex();
  rows[0].parentTrashID = 11;
  await notify("trash",11);
  assert.equal(p.getAttachmentFileIndex().A,undefined);
  old.A = {...old.A,fileID:"wrong"};
  await p.setAttachmentFileIndex(old);
  assert.equal(p._attachmentIndex.A.fileID,"123");
  delete rows[0].parentTrashID;
  await notify("modify",11);
  assert.ok(p.getAttachmentFileIndex().A);
  rows[0].trashID = 1;
  await notify("trash",1);
  const index = p.getAttachmentFileIndex();
  index.B = record("B",2,"123");
  rows.push(row("B",2));
  await p.setAttachmentFileIndex(index);
  delete rows[0].trashID;
  await notify("modify",1);
  assert.equal(p._attachmentIndex.A.bindingPaused,"conflict");
  assert.equal((await p.syncAttachmentMirrors({key:"A"})).changed,false);
  await p.loadAttachmentFileIndex();
  await p.reconcileAttachmentBindings();
  assert.equal(messages.length,1);
  assert.ok(p.getAttachmentFileIndex().B);
  rows.shift();
  await notify("delete",1);
  assert.ok(!p._attachmentIndex.A && p._attachmentIndex.B && p._attachmentIndex.C);
  rows = null;
  await assert.rejects(p.reconcileAttachmentBindings());
  assert.ok(p._attachmentIndex.B);
  console.log("Binding lifecycle passed");
})().catch(e => {console.error(e); process.exitCode=1;});
