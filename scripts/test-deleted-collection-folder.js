"use strict";
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const folders = new Map(), notices = [], removed = [];
const context = {
  Zotero: { logError() {} },
  PathUtils: { join: path.win32.join, normalize: path.win32.normalize },
  IOUtils: {
    async exists(p) { return folders.has(p); },
    async stat() { return { type: "directory" }; },
    async getChildren(p) { return folders.get(p); },
    async remove(p, options) {
      assert.ok(!options || options.recursive !== true);
      assert.strictEqual(folders.get(p).length, 0);
      folders.delete(p); removed.push(p);
      const parent = path.win32.dirname(p);
      if (folders.has(parent)) folders.set(parent, folders.get(parent).filter(x => x !== p));
    }
  }
};
vm.createContext(context);
vm.runInContext(fs.readFileSync(path.join(__dirname, "../content/zotlink.js"), "utf8"), context);
const plugin = context.Zotero.ZotLink;
plugin.getAttachmentMoveRoot = () => "D:\\Library";
plugin.showSoftReport = message => notices.push(message);
plugin.getWindowsFileIDQuiet = async () => ({ fileID: "0x00000001:0x0000000000000001" });
plugin.fileIDsEqual = (a, b) => a === b;
const previous = new Map([
  [1, { path: ["A"], parentID: null }],
  [2, { path: ["A", "Empty"], parentID: 1 }],
  [3, { path: ["A", "Files"], parentID: 1 }],
  [4, { path: ["Shared"], parentID: null }]
]);
const current = new Map([[5, { path: ["Shared"], parentID: null }]]);
folders.set("D:\\Library\\A", ["D:\\Library\\A\\Empty", "D:\\Library\\A\\Files"]);
folders.set("D:\\Library\\A\\Empty", []);
folders.set("D:\\Library\\A\\Files", ["paper.pdf"]);
folders.set("D:\\Library\\Shared", []);
(async () => {
  plugin._collectionPathSnapshot = previous;
  plugin.buildCollectionPathSnapshotAsync = async () => current;
  await plugin.handleCollectionStructureChange("modify", [1, 4]);
  assert.deepStrictEqual(removed, ["D:\\Library\\A\\Empty"]);
  assert.ok(folders.has("D:\\Library\\A\\Files"));
  assert.ok(folders.has("D:\\Library\\A"));
  assert.ok(folders.has("D:\\Library\\Shared"));
  assert.strictEqual(notices.length, 2);
  const locked = "D:\\Library\\Locked";
  folders.set(locked, []);
  const originalRemove = context.IOUtils.remove;
  context.IOUtils.remove = async () => { throw new Error("ACCESS_DENIED"); };
  let fallbackCalled = false;
  plugin.removeEmptyDirectoryWithPython = async (folder, fileID) => {
    assert.strictEqual(folder, locked);
    assert.strictEqual(fileID, "0x00000001:0x0000000000000001");
    fallbackCalled = true;
    folders.delete(folder);
    return { removed: true };
  };
  await plugin.removeEmptyFoldersForDeletedCollections([6], new Map([[6, { path: ["Locked"] }]]), new Map());
  assert.ok(fallbackCalled, "access-denied cleanup must reuse identity-checked fallback");
  assert.strictEqual(notices.length, 2, "successful fallback must not show a failure");
  context.IOUtils.remove = originalRemove;
  const duplicate = "D:\\Library\\Duplicate";
  folders.set(duplicate, ["paper.pdf"]);
  plugin._collectionPathSnapshot = new Map([[7, { path: ["Duplicate"] }]]);
  plugin.buildCollectionPathSnapshotAsync = async () => {
    await new Promise(resolve => setTimeout(resolve, 5));
    return new Map();
  };
  const countBefore = notices.length;
  await Promise.all([
    plugin.queueCollectionStructureChange("modify", [7]),
    plugin.queueCollectionStructureChange("trash", [7]),
    plugin.queueCollectionStructureChange("delete", [7])
  ]);
  assert.strictEqual(notices.length - countBefore, 1, "overlapping notifications for the same deletion produce one notice");
  console.log("Deleted collection: empty, nonempty, subcollection and shared-path checks passed");
})().catch(error => { console.error(error); process.exitCode = 1; });
