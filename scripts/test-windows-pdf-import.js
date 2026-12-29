"use strict";
const assert = require("assert");
const fs = require("fs");
const vm = require("vm");
const path = require("path");
const context = { Zotero: { logError() {}, Items: {} }, PathUtils: { filename: path.win32.basename }, TextEncoder, TextDecoder };
vm.createContext(context);
vm.runInContext(fs.readFileSync(path.join(__dirname, "../content/zotlink.js"), "utf8"), context);
const plugin = context.Zotero.ZotLink;
const file = "D:\\Archive\\topic\\article.pdf";
let matched = null, identifier = { type: "doi", value: "10.1234/test" }, existingId = null;
let calls = [];
plugin.getAttachmentFileIndex = () => ({});
plugin.getWindowsFileIDsWithPython = async () => new Map([[file, { fileID: "123" }]]);
plugin.normalizePathForCompare = p => p;
plugin.getIndexedAttachmentItemMapByFileID = async () => new Map();
plugin.findIndexedAttachmentItemByFileID = async () => matched;
plugin.refreshFileIDMatchedAttachmentPath = async () => calls.push("refresh");
plugin.addExistingItemToCollection = async () => calls.push("collection");
plugin.extractIdentifierFromPDFMetadata = async () => identifier;
plugin.getLibraryIdentifierItemMap = async () => new Map(existingId ? [[identifier.value, existingId]] : []);
plugin.normalizeIdentifierValues = x => [x.value];
plugin.attachOrMirrorPDFForExistingItem = async () => calls.push("existing");
plugin.createLinkedPDFItemFromIdentifier = async () => { calls.push("create"); return {id:8}; };
plugin.setAttachmentFileIndex = () => calls.push("save");
plugin.showStatus = () => {};
(async () => {
  matched = { itemID: 4, attachment: {} };
  assert.equal(await plugin.importWindowsPDF(file, 5),4);
  assert.deepStrictEqual(calls, ["refresh", "collection", "save"]);
  matched = null; calls = []; existingId = 7;
  assert.equal(await plugin.importWindowsPDF(file, 5),7);
  assert.deepStrictEqual(calls, ["existing", "save"]);
  calls = []; existingId = null;
  assert.equal(await plugin.importWindowsPDF(file, 5),8);
  assert.deepStrictEqual(calls, ["create", "save"]);
  calls = []; identifier = { value: "" };
  await assert.rejects(plugin.importWindowsPDF(file, 5), /DOI.*ISBN/);
  assert.deepStrictEqual(calls, []);
  let extra = "DOI: 10.1234/test\r\nRemark: old\r\nOther: keep";
  let saves = 0;
  context.Zotero.Items.getAsync = async () => ({
    isRegularItem: () => true,
    getField: () => extra,
    setField: (_, value) => { extra = value; },
    saveTx: async () => { saves++; }
  });
  identifier = { type: "doi", value: "10.1234/test" };
  existingId = 7;
  await plugin.importWindowsPDF(path.win32.join(path.win32.dirname(file), "二语_Author_Title.pdf"), 5);
  assert.equal(extra, "DOI: 10.1234/test\r\nremark: 二语\r\nOther: keep");
  await plugin.importWindowsPDF(file, 5);
  assert.equal(saves, 1, "Filename without a prefix must preserve the existing remark");
  console.log("Windows PDF import regressions passed");
})().catch(error => { console.error(error); process.exitCode = 1; });
