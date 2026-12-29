"use strict";
const assert = require("assert");
const fs = require("fs");
const os = require("os");
const path = require("path");
const { execFileSync } = require("child_process");
const source = fs.readFileSync(path.join(__dirname, "../content/zotlink.js"), "utf8");
function embedded(name) {
    const start = source.indexOf(`async ${name}(`);
    const arrayStart = source.indexOf("[", source.indexOf("let script = [", start));
    const end = source.indexOf('].join("\\n");', arrayStart);
    assert.ok(start >= 0 && end >= 0);
    return Function(`return (${source.slice(arrayStart, end + 1)});`)().join("\n");
}
const directory = fs.mkdtempSync(path.join(os.tmpdir(), "zotlink-doi-url-test-"));
const writer = path.join(directory, "writer.py");
const extractor = path.join(directory, "extractor.py");
const pdf = path.join(directory, "example.pdf");
const output = path.join(directory, "result.json");
fs.writeFileSync(writer, embedded("writePDFDOIMetadataWithPikepdf"));
fs.writeFileSync(extractor, embedded("extractIdentifierFromPDFMetadata"));
function python(args) { execFileSync("py", ["-3", ...args], { stdio: "inherit", windowsHide: true }); }
const create = "import json,sys,pikepdf\npdf=pikepdf.Pdf.new()\npdf.add_blank_page()\ninfo,xmp=json.loads(sys.argv[2])\nfor key,value in info.items(): pdf.docinfo[key]=value\nif xmp:\n    with pdf.open_metadata(set_pikepdf_as_editor=False,update_docinfo=False) as meta:\n        for key,value in xmp.items(): meta[key]=value\npdf.save(sys.argv[1])\npdf.close()";
try {
    const cases = [
        [{ "/doiURL": "https://doi.org/10.1000/from-url" }, {}, "10.1000/wrong-parent", "10.1000/from-url"],
        [{ "/doi": "10.1000/first", "/doiURL": "https://doi.org/10.1000/second" }, {}, "10.1000/third", "10.1000/first"],
        [{ "/DOIURL": "http://dx.doi.org/10.4018%2F978-1.ch005?x=1#top" }, {}, "", "10.4018/978-1.ch005"],
        [{}, { "pdfx:doiURL": "https://doi.org/10.1000/xmp" }, "10.1000/parent", "10.1000/xmp"],
        [{}, {}, "10.1000/from-parent", "10.1000/from-parent"],
        [{ "/doi": "invalid", "/doiURL": "https://doi.org/10.1000/no-override" }, {}, "", null],
        [{ "/doiURL": "https://example.com/10.1000/not-doi-org" }, {}, "", null]
    ];
    for (const [info, xmp, parent, expected] of cases) {
        python(["-c", create, pdf, JSON.stringify([info, xmp])]);
        const before = fs.readFileSync(pdf);
        python([extractor, pdf, output]);
        const found = fs.readFileSync(output, "utf8").trim();
        if (expected && (Object.keys(info).length || Object.keys(xmp).length)) assert.equal(found, `doi\t${expected}`);
        if (!expected) assert.equal(found, "");
        python([writer, pdf, parent, output]);
        const result = JSON.parse(fs.readFileSync(output, "utf8"));
        assert.equal(result.ok, Boolean(expected));
        if (expected) {
            assert.equal(result.effectiveDOI, expected);
            python(["-c", "import pikepdf,sys\nwith pikepdf.open(sys.argv[1]) as pdf:\n assert str(pdf.docinfo['/doi'])==sys.argv[2]\n assert str(pdf.docinfo['/doiURL'])=='https://doi.org/'+sys.argv[2]", pdf, expected]);
            python([writer, pdf, parent, output]);
            assert.equal(JSON.parse(fs.readFileSync(output, "utf8")).changed, false, "second update is idempotent");
        } else assert.ok(fs.readFileSync(pdf).equals(before), "invalid identifiers do not modify the PDF");
    }
    console.log("Embedded Zotero DOI writer/extractor passed: URL recovery, precedence, XMP, invalid values and idempotence");
} finally {
    for (const file of [writer, extractor, pdf, output]) if (fs.existsSync(file)) fs.unlinkSync(file);
    fs.rmdirSync(directory);
}
