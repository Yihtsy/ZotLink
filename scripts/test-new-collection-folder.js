"use strict";
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const created = [], errors = [], notices = [];
const context = {
    Zotero: { logError(error) { errors.push(error); } },
    PathUtils: { join: path.win32.join, normalize: path.win32.normalize },
    IOUtils: { async makeDirectory(folder, options) { created.push({ folder, options }); } }
};
vm.createContext(context);
vm.runInContext(fs.readFileSync(path.join(__dirname, "../content/zotlink.js"), "utf8"), context);
const plugin = context.Zotero.ZotLink;
const snapshot = new Map([
    [1, { path: ["Parent"], name: "Parent" }],
    [2, { path: ["Parent", "Child"], name: "Child" }],
    [3, { path: ["Other", "Child"], name: "Child" }]
]);
plugin.buildCollectionPathSnapshotAsync = async () => snapshot;
plugin.getAttachmentMoveRoot = () => "D:\\Library";
plugin.showSoftReport = message => notices.push(message);
plugin.processCollectionPathChanges = async () => { throw new Error("new collections must not trigger moves"); };
(async () => {
    await plugin.handleCollectionStructureChange("add", [2, 2, 3, 999]);
    assert.deepEqual(created.map(entry => entry.folder), ["D:\\Library\\Parent\\Child", "D:\\Library\\Other\\Child"]);
    assert.ok(created.every(entry => entry.options.createAncestors && entry.options.ignoreExisting));
    assert.equal(plugin._collectionPathSnapshot, snapshot);
    assert.equal(errors.length, 0);
    plugin.getAttachmentMoveRoot = () => "";
    await plugin.handleCollectionStructureChange("add", [1]);
    assert.equal(created.length, 2, "no configured root means no creation");
    plugin.getAttachmentMoveRoot = () => "D:\\Library";
    context.IOUtils.makeDirectory = async () => { throw new Error("access denied"); };
    await plugin.handleCollectionStructureChange("add", [2, 3]);
    assert.equal(errors.length, 2);
    assert.equal(notices.length, 2, "failure is visible and later collection IDs are still attempted");
    console.log("New collection folders: nested paths, distinct parents, deduplication, missing root and failures passed");
})().catch(error => { console.error(error); process.exitCode = 1; });
