"use strict";
const assert = require("assert"), fs = require("fs"), path = require("path"), vm = require("vm");
const context = { Zotero: { Attachments: { LINK_MODE_LINKED_FILE: 2 }, Libraries: { userLibraryID: 1 } }, PathUtils: { join: path.win32.join },
    IOUtils: { async exists() { return true; } } };
vm.createContext(context);
vm.runInContext(fs.readFileSync(path.join(__dirname, "../content/zotlink.js"), "utf8"), context);
const plugin = context.Zotero.ZotLink;
const parent = { id: 1, isRegularItem: () => true, getField: () => "" };
const attachment = { attachmentLinkMode: 2, libraryID: 1, isFileAttachment: () => true, parentItem: parent, getFilePath: () => "D:\\Example.pdf" };
let indexed = 0, lookedUp;
plugin.indexAttachmentFileID = async () => { indexed++; };
plugin.writePDFDOIMetadataWithPikepdf = async (file, fallback) => {
    assert.equal(fallback, "");
    return { ok: true, changed: true, effectiveDOI: "10.1000/from-pdf-url" };
};
plugin.getWindowsFolderMenuDirectory = () => "C:\\ipc";
plugin.getTempTextPath = () => "C:\\temp\\plan.txt";
context.IOUtils.remove = async () => {};
plugin.execDiagnosticCommand = async (_, args) => {
    assert.equal(args[2], "--plan-rename");
    assert.equal(args[3], attachment.getFilePath());
    lookedUp = args[4];
    return { ok: true, text: JSON.stringify({filename:"Example.pdf"}) };
};
plugin.getParentPath = () => "D:\\";
plugin.pathsEqual = () => true;
(async () => {
    const write = await plugin.writeAttachmentPDFDOIMetadata(attachment, { silent: true });
    assert.equal(write.effectiveDOI, "10.1000/from-pdf-url", "a missing parent DOI must not skip PDF metadata recovery");
    assert.equal(indexed, 1);
    const renamed = await plugin.renameAttachmentByCitation(attachment, { metadata: { DOI: "10.1000/wrong-cache" } });
    assert.equal(lookedUp, "10.1000/from-pdf-url", "rename uses the final effective DOI, not stale cached metadata");
    assert.equal(renamed.ok, true);
    plugin.execDiagnosticCommand = async () => ({ ok: true, text: JSON.stringify({ reason: "DOI mismatch" }) });
    const mismatch = await plugin.renameAttachmentByCitation(attachment);
    assert.equal(mismatch.ok, false);
    console.log("Zotero PDF metadata and rename DOI priority passed");
})().catch(error => { console.error(error); process.exitCode = 1; });
