"use strict";
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const context = { Zotero: { Prefs: { get() {} }, logError() {}, Libraries: { userLibraryID: 1 } }, TextEncoder, TextDecoder,
	Services: { io: { newURI(value) { return value; }, newChannelFromURI(uri) { return { uri }; } },
		scriptSecurityManager: { getSystemPrincipal() { return {}; } } },
	Components: { interfaces: { nsILoadInfo: { SEC_ALLOW_CROSS_ORIGIN_SEC_CONTEXT_IS_NULL: 1 }, nsIContentPolicy: { TYPE_OTHER: 1 } } },
    PathUtils: { normalize: path.win32.normalize, filename: path.win32.basename, join: path.win32.join, tempDir: "C:\\temp" } };
vm.createContext(context);
vm.runInContext(fs.readFileSync(path.join(__dirname, "../content/zotlink.js"), "utf8"), context);
const plugin = context.Zotero.ZotLink;
async function run(folder, expectedOK, action) {
    const request = "C:\\ipc\\" + "a".repeat(32) + ".request.json";
    const outputs = [];
    const created = [];
    const selected = [];
    const imported = [];
    context.PathUtils.parent = path.win32.dirname;
    plugin.importWindowsPDF = async (file, id) => {
        assert.equal(selected.length, 0, "Navigation follows a successful import");
        imported.push([file, id]); return 75;
    };
    plugin.locateWindowsPDF = async () => ({itemID:76,collectionID:124});
    plugin.getWindowsFolderMenuDirectory = () => "C:\\ipc";
    plugin.getAttachmentMoveRoot = () => "D:\\Archive";
    plugin.showStatus = () => {};
    plugin.ensureCollectionPath = async (parent, segments) => { created.push(Array.from(segments)); return 123; };
    context.Zotero.getMainWindow = () => ({ windowState:1,STATE_MINIMIZED:2,focus() {}, ZoteroPane: { async selectItem(id){selected.push(id)},getSelectedItems(){return selected.slice(-1)},collectionsView: {
        async selectByID(id) { selected.push(id); return true; }
    } } });
    context.IOUtils = {
        async exists() { return true; }, async getChildren() { return [request]; },
        async stat(target) { return { type: ["locate-pdf","import-pdf"].includes(action) && target === folder ? "regular" : "directory" }; }, async remove() {},
        async read() { return new TextEncoder().encode(JSON.stringify({ path: folder, action, createdAt: Date.now() })); },
        async write(file, bytes) { if (file.endsWith(".response.json")) outputs.push(JSON.parse(new TextDecoder().decode(bytes))); }
    };
    await plugin.processWindowsFolderRequests();
    assert.strictEqual(outputs[0].ok, expectedOK);
    assert.strictEqual(plugin._windowsFolderBusy, false);
    if (!expectedOK) assert.strictEqual(created.length, 0, "Outside-root paths must not create collections");
    return { created, selected, imported };
}
(async () => {
    const written = [];
    const nativeScripts = [];
    context.Zotero.File = { async getContentsAsync(channel, charset) {
        assert.strictEqual(typeof channel, "object", "XPI resources must use a native channel, not HTTP URI parsing");
        assert.strictEqual(charset, "UTF-8");
        if (channel.uri.endsWith("content/windows-folder.ps1")) return "param([string]$Folder)\n# helper";
        assert.ok(channel.uri.includes("content/windows-pdf/") && channel.uri.endsWith(".py"));
        return "# bundled PDF helper";
    } };
    context.IOUtils = { async makeDirectory() {}, async write(file, bytes) { written.push({ file, bytes }); } };
    plugin._rootURI = "jar:file:///plugin.xpi!/";
    plugin.getAttachmentMoveRoot = () => "D:\\Archive";
    plugin.getWindowsFolderMenuDirectory = () => "C:\\ipc";
    plugin.runHiddenPowerShellToOutput = async script => {
        nativeScripts.push(script);
        if (script.includes("01_DOI")) {
            for (const name of ["Update DOI metadata only", "Rename article/book", "Align PDF page labels"]) assert.ok(script.includes(name));
            assert.ok(script.includes("GetValue('')"));
        } else {
            assert.ok(script.includes("HKCU:\\Software\\Classes\\Directory\\shell\\ZotLinkLocateCollection"));
            assert.ok(script.includes("AppliesTo"), "Registration and root updates must apply visibility conditions");
        }
        return "OK";
    };
    await plugin.installWindowsFolderMenu();
    assert.strictEqual(plugin.getWindowsFolderMenuCondition(), '(System.ItemPathDisplay:="D:\\Archive" OR System.ItemPathDisplay:~<"D:\\Archive\\")');
    plugin.getAttachmentMoveRoot = () => "D:\\New Root\\";
    assert.ok(plugin.getWindowsFolderMenuCondition().includes('D:\\New Root\\"'), "Changed roots must replace visibility scope with a directory boundary");
    assert.ok(written.some(entry => entry.file.endsWith("folder.ps1")));
    assert.ok(written.some(entry => entry.file.endsWith("folder.vbs")));
    assert.ok(written.some(entry => entry.file.endsWith("pdf.vbs")));
    assert.ok(written.some(entry => entry.file.endsWith("runner.py")));
    assert.ok(written.some(entry => entry.file.endsWith("root.json") && JSON.parse(new TextDecoder().decode(entry.bytes)).root === "D:\\Archive"));
    assert.ok(written.some(entry => entry.file.endsWith("zotlink-windows-menu-registration-latest.txt")));
    const config = written.find(entry => entry.file.endsWith("rename.json"));
    assert.equal(JSON.parse(new TextDecoder().decode(config.bytes)).template, "ca% y% t% [lt%]");
    const registerScript = nativeScripts.find(script => script.includes("01_DOI"));
    assert.ok(registerScript.includes("-Name 'MUIVerb' -Value 'Add PDF to &Zotero'"));
    assert.ok(registerScript.includes("-Value '定位到Zotero条目(&G)'"));
    assert.equal((registerScript.match(/&G/gi) || []).length, 1);
    const titles = [...registerScript.matchAll(/-Name 'MUIVerb' -Value '([^']+)'/g)].map(m => m[1]);
    assert.deepStrictEqual(titles, ["ZotLink", "&Update DOI metadata only", "&Rename article/book", "&Align PDF page labels", "Add PDF to &Zotero"]);
    assert.ok(registerScript.includes("Remove-Item -LiteralPath $old") && registerScript.includes("rename-plus"));
    assert.ok(registerScript.includes("01_DOI") && registerScript.includes("02_Rename") && registerScript.includes("03_Labels"));
    if (process.argv.includes("--emit-scripts")) {
        const target = path.join(__dirname, "../.tmp-menu-tests");
        fs.mkdirSync(target, { recursive: true });
        nativeScripts.forEach((script, index) => fs.writeFileSync(path.join(target, `${index}.ps1`), Buffer.concat([Buffer.from([255, 254]), Buffer.from(script, "utf16le")])));
        for (const entry of written.filter(entry => entry.file.endsWith(".vbs"))) fs.writeFileSync(path.join(target, path.win32.basename(entry.file)), entry.bytes);
    }
    const scriptsBeforeRemoval = nativeScripts.length;
    context.IOUtils.exists = async () => false;
    context.Zotero.isWin = true;
    // Capture the cleanup script without actually touching the Windows registry.
    const previousExecutor = plugin.runHiddenPowerShellToOutput;
    plugin.runHiddenPowerShellToOutput = async script => { nativeScripts.push(script); return "OK"; };
    await plugin.removeWindowsFolderMenu();
    const cleanupScript = nativeScripts[scriptsBeforeRemoval];
    assert.ok(cleanupScript.includes("SystemFileAssociations\\.pdf\\shell\\ZotLink"));
    assert.ok(cleanupScript.includes("Directory\\shell\\ZotLinkLocateCollection"));
    assert.ok(cleanupScript.includes("Directory\\Background\\shell\\ZotLinkLocateCollection"));
    assert.ok(nativeScripts.some(script => script.includes("Directory\\Background\\shell\\ZotLinkLocateCollection") && script.includes('"%V"')));
    const folderCommands = nativeScripts.find(script => script.includes('"%V"')).split("$key = 'HKCU:").slice(1);
    assert.equal(folderCommands.length, 2);
    for (const command of folderCommands) {
        assert.ok(command.includes("Set-Item -LiteralPath $key -Value '定位到Zotero分类(&Z)'"));
    }
    const backgroundRegistration = nativeScripts.find(script => script.includes('"%V"'))
        .split("Directory\\Background\\shell\\ZotLinkLocateCollection")[1];
    assert.ok(backgroundRegistration.includes("Remove-ItemProperty -LiteralPath $key -Name 'AppliesTo'"));
    assert.ok(!backgroundRegistration.includes("New-ItemProperty -LiteralPath $key -Name 'AppliesTo'"));
    plugin.runHiddenPowerShellToOutput = previousExecutor;
    const match = await run("D:\\Archive\\Parent\\Child", true);
    assert.deepStrictEqual(match.created, [["Parent", "Child"]]);
    assert.deepStrictEqual(match.selected, ["C123"]);
    await run("D:\\ArchiveOther\\Child", false);
    await run("D:\\Outside", false);
    const root = await run("D:\\Archive", true);
    assert.deepStrictEqual(root.created, []);
    assert.deepStrictEqual(root.selected, ["L1"]);
    const pdf = path.win32.join("D:\\Archive", "Parent", "paper.pdf");
    const imported = await run(pdf, true, "import-pdf");
    assert.deepStrictEqual(imported.imported, [[pdf, 123]]);
    assert.deepStrictEqual(imported.selected, ["C123",75]);
    assert.ok(registerScript.includes("ZotLinkLocateItem") && registerScript.includes("locate-pdf"));
    assert.ok(cleanupScript.includes("ZotLinkLocateItem"));
    const located = await run(pdf,true,"locate-pdf");
    assert.deepStrictEqual(located.selected,["C124",76]);
    assert.deepStrictEqual(located.created,[]);
    assert.deepStrictEqual(located.imported,[]);
    await run("D:\\Outside\\file.pdf",false,"locate-pdf");

    const bootstrapSource = fs.readFileSync(path.join(__dirname, "../bootstrap.js"), "utf8");
    for (const reason of [1, 4, 6, 7]) {
        let removed = 0;
        const fakePlugin = { async removeWindowsFolderMenu() { removed++; }, async shutdown() {} };
        const lifecycle = { APP_SHUTDOWN: 1, ADDON_DISABLE: 4, ADDON_UNINSTALL: 6,
            Zotero: { isWin: true, ZotLink: fakePlugin, getMainWindows: () => [], getMainWindow: () => ({}) },
            Services: { scriptloader: { loadSubScript() { lifecycle.Zotero.ZotLink = fakePlugin; } } } };
        vm.createContext(lifecycle);
        vm.runInContext(bootstrapSource, lifecycle);
        await lifecycle.shutdown({}, reason);
        assert.strictEqual(removed, reason === 4 || reason === 6 ? 1 : 0,
            "Disable/uninstall removes menus; normal exit and upgrade preserve registration");
        if (reason === 6) {
            await lifecycle.uninstall({ rootURI: "jar:file:///test!/" }, 6);
            assert.strictEqual(removed, 2, "Uninstall fallback must clean even after shutdown removed the plugin object");
        }
    }
    console.log("Windows folder routing regressions passed");
})().catch(error => { console.error(error); process.exitCode = 1; });
