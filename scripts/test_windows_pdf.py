"""Independent bundled-PDF tests, with no network requests or local pydfdoi."""
import sys
import tempfile
import unittest
import json
import shutil
import subprocess
from pathlib import Path
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1] / "content" / "windows-pdf"
sys.path.insert(0, str(BASE))
from pypdf import PdfReader, PdfWriter
from zotlink_pdf.pdf import extract_pdf_doi as extract_doi, write_pdf_metadata
from zotlink_pdf.page_labels import update_pdf_page_labels_from_crossref
from zotlink_pdf.page_labels import _infer_article_start_index, parse_crossref_page_range
from zotlink_pdf.citation import build_citation_filename
from runner import run, main, write_json, drain_tasks


class PDFTests(unittest.TestCase):
    def test_operation_notice_settings(self):
        from runner import operation_notices_enabled
        with patch("runner.__file__", str(self.path.parent / "runner.py")):
            self.assertTrue(operation_notices_enabled())
            for settings, expected in [({"template":"t%"}, True), ({"showOperationNotices":False}, False), ({"showOperationNotices":True}, True)]:
                write_json(self.path.parent / "rename.json", settings)
                self.assertEqual(operation_notices_enabled(), expected)

    def test_crossref_network_errors_are_actionable(self):
        import requests
        from zotlink_pdf.crossref import fetch_crossref_item
        for error, message in [(requests.exceptions.Timeout(), "超时"),
                               (requests.exceptions.ConnectionError(), "无法连接")]:
            fetch_crossref_item.cache_clear()
            with patch("zotlink_pdf.crossref._SESSION.get", side_effect=error) as get:
                with self.assertRaisesRegex(RuntimeError, message):
                    fetch_crossref_item("10.1000/network-test")
                self.assertEqual(get.call_count, 1)
                self.assertEqual(get.call_args.kwargs["timeout"], (5.0, 20.0))

    def setUp(self):
        offline = patch("zotlink_pdf.crossref._SESSION.get", side_effect=OSError("offline"))
        offline.start()
        self.addCleanup(offline.stop)
        self.directory = tempfile.TemporaryDirectory(prefix="zotlink-pdf-test-")
        self.path = Path(self.directory.name) / "Original.pdf"

    def tearDown(self):
        self.directory.cleanup()

    def pdf(self, pages=3, metadata=None, texts=None):
        from pypdf.generic import NameObject, DictionaryObject, DecodedStreamObject
        writer = PdfWriter()
        for index in range(pages):
            page = writer.add_blank_page(300, 400)
            if texts:
                font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"), NameObject("/BaseFont"): NameObject("/Helvetica")})
                page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})})
                stream = DecodedStreamObject()
                stream.set_data(f"BT /F1 12 Tf 20 100 Td ({texts[index]}) Tj ET".encode("ascii"))
                page[NameObject("/Contents")] = writer._add_object(stream)
        if metadata:
            writer.add_metadata(metadata)
        writer.write(self.path)

    def test_metadata_priority_never_scans_pages(self):
        self.pdf(metadata={"/doi": "10.4018/978-1-61350-447-5.ch005", "/doiURL": "https://doi.org/10.9999/wrong"})
        with patch("pydfdoi.pdf.extract_doi_from_text", side_effect=AssertionError("must not scan")):
            self.assertEqual(extract_doi(self.path), "10.4018/978-1-61350-447-5.ch005")

    def test_missing_doi_uses_url_without_scanning(self):
        for url in ["https://doi.org/10.4018/978-1.ch005", "http://dx.doi.org/10.4018/978-1.ch005"]:
            self.pdf(metadata={"/doiURL": url})
            with patch("pydfdoi.pdf.extract_doi_from_text", side_effect=AssertionError("must not scan")):
                self.assertEqual(extract_doi(self.path), "10.4018/978-1.ch005")

    def test_invalid_url_uses_existing_text_fallback(self):
        self.pdf(metadata={"/doiURL": "invalid DOI URL"})
        with patch("pydfdoi.pdf.extract_doi_from_text", return_value="10.1000/from-pages"):
            self.assertEqual(extract_doi(self.path), "10.1000/from-pages")

    def test_url_backfill_through_all_windows_commands(self):
        item = {"DOI": "10.1000/from-url", "type": "journal-article", "page": "100-102",
                "title": ["Example"], "author": [{"family": "Smith"}], "published": {"date-parts": [[2024]]}}
        for mode in ["doi-metadata-only", "rename", "page-labels"]:
            self.pdf(metadata={"/doiURL": "https://doi.org/10.1000/from-url"})
            with patch("pydfdoi.pdf.extract_doi_from_text", side_effect=AssertionError("must not scan")), \
                 patch("zotlink_pdf.crossref.fetch_crossref_item", return_value=item) as lookup:
                result = run(self.path, mode)
            target = Path(result["path"])
            self.assertEqual(PdfReader(target).metadata["/doi"], "10.1000/from-url")
            self.assertEqual(PdfReader(target).metadata["/doiURL"], "https://doi.org/10.1000/from-url")
            self.assertEqual(PdfReader(target).metadata["/Title"], "Example")
            lookup.assert_called_once_with("10.1000/from-url")

    def test_xmp_only_is_outside_pydfdoi_014_support(self):
        import pikepdf
        self.pdf()
        with pikepdf.open(self.path, allow_overwriting_input=True) as pdf:
            with pdf.open_metadata(set_pikepdf_as_editor=False, update_docinfo=False) as meta:
                meta["pdfx:doiURL"] = "https://doi.org/10.1000/xmp-url"
            pdf.save(self.path)
        self.assertIsNone(extract_doi(self.path))

    def test_frontiers_text_doi_and_page_limit(self):
        doi = "10.3389/fninf.2015.00016"
        self.pdf(pages=2, texts=[f"doi: {doi}", "Second page"])
        self.assertIsNone(extract_doi(self.path, max_pages=0))
        self.assertEqual(extract_doi(self.path, max_pages=1), doi)
        item = {"DOI": doi, "type": "journal-article", "title": ["Example"],
                "author": [{"family": "Smith"}], "published": {"date-parts": [[2015]]}}
        with patch("zotlink_pdf.crossref.fetch_crossref_item", return_value=item) as lookup:
            result = run(self.path, "rename-plus")
        lookup.assert_called_once_with(doi)
        self.assertEqual(Path(result["path"]).name, "Smith 2015 Example [J].pdf")

    def test_write_metadata_keeps_identity_and_corrects_url(self):
        self.pdf(metadata={"/doi": "10.1000/example", "/doiURL": "wrong"})
        before = self.path.stat().st_ino
        write_pdf_metadata(self.path, "10.1000/example")
        self.assertEqual(self.path.stat().st_ino, before)
        reader = PdfReader(self.path)
        self.assertEqual(reader.metadata["/doiURL"], "https://doi.org/10.1000/example")
        self.assertEqual(len(reader.pages), 3)
        self.assertEqual(reader.trailer["/Root"]["/ViewerPreferences"]["/DisplayDocTitle"], False)

    def test_already_matching_metadata_is_not_rewritten(self):
        self.pdf(metadata={"/doi": "10.1000/example"})
        self.assertTrue(write_pdf_metadata(self.path, "10.1000/example"))
        before = self.path.read_bytes(), self.path.stat().st_mtime_ns
        self.assertFalse(write_pdf_metadata(self.path, "10.1000/example"))
        self.assertEqual((self.path.read_bytes(), self.path.stat().st_mtime_ns), before)

    def test_component_types_page_labels(self):
        for kind in ["journal-article", "proceedings-article", "book-chapter", "book-section"]:
            with self.subTest(kind=kind):
                self.pdf()
                before = self.path.stat().st_ino
                plan = update_pdf_page_labels_from_crossref(self.path, crossref_item={"type": kind, "page": "100-101"}, extra_placement="front")
                self.assertIsNotNone(plan)
                self.assertEqual(PdfReader(self.path).page_labels, ["cover page", "100", "101"])
                self.assertEqual(before, self.path.stat().st_ino)

    def test_multiple_front_pages_begin_with_cover_page(self):
        self.pdf(pages=4)
        update_pdf_page_labels_from_crossref(self.path, crossref_item={"type": "book-chapter", "page": "100-101"}, extra_placement="front")
        self.assertEqual(PdfReader(self.path).page_labels, ["cover page", "Frontmatter-2", "100", "101"])

    def test_auto_locates_two_front_and_two_back_pages(self):
        self.pdf(pages=6, texts=["Publisher cover", "Publisher notice", "100 First article page", "101 Last article page", "Publisher advertising", "Terms"])
        plan = update_pdf_page_labels_from_crossref(self.path, crossref_item={"type": "journal-article", "page": "100-101"})
        self.assertEqual(plan.front_extra_pages, 2)
        self.assertEqual(plan.back_extra_pages, 2)
        self.assertEqual(PdfReader(self.path).page_labels, ["cover page", "Frontmatter-2", "100", "101", "Endmatter-1", "Endmatter-2"])

    def test_body_first_page_after_sparse_second_cover(self):
        title = "A detailed study of language markers in clinical populations"
        self.pdf(pages=7, texts=["Taylor & Francis To cite this article To link to this article", "Downloaded 2026", title + " Abstract clinical study DOI 10.1080/example", "101 body", "102 body", "103 body", "104 body"])
        plan = update_pdf_page_labels_from_crossref(self.path, doi="10.1080/example", crossref_item={"type": "journal-article", "page": "100-104", "publisher": "Taylor & Francis", "title": [title]})
        self.assertEqual(plan.front_extra_pages, 2)
        self.assertEqual(PdfReader(self.path).page_labels[:3], ["cover page", "Frontmatter-2", "100"])

    def test_edge_inspection_never_reads_middle_pages(self):
        class Page:
            def __init__(self, index): self.index = index
            def extract_text(self):
                called.append(self.index)
                if self.index not in {0, 1, 2, 17, 18, 19}:
                    raise AssertionError("Middle-page text extraction is forbidden")
                return {0: "Publisher cover", 1: "Sparse notice", 2: "100 First content page", 17: "115 Last content page", 18: "ProQuest Copyright reproduced with permission", 19: "EBSCO copyright may not be copied"}[self.index]
        called = []
        reader = type("Reader", (), {"pages": [Page(index) for index in range(20)]})()
        start = _infer_article_start_index(reader, parse_crossref_page_range("100-115"), 16)
        self.assertEqual(start, 2)
        self.assertEqual(set(called), {0, 1, 2, 17, 18, 19})

    def test_jstor_first_page_is_not_body_despite_quoted_page_range(self):
        title = "Exploring robust features for linguistic analysis"
        self.pdf(pages=4, texts=["JSTOR stable URL 100 102 " + title, "100 " + title + " Abstract", "101 Body", "102 Last body page"])
        plan = update_pdf_page_labels_from_crossref(self.path, doi="10.2307/example", crossref_item={"type": "journal-article", "page": "100-102", "title": [title]})
        self.assertEqual(plan.front_extra_pages, 1)

    def test_alignment_discovers_and_writes_doi(self):
        self.pdf(texts=["Publisher cover", "100 DOI 10.1000/example", "101 Last article page"])
        with patch("zotlink_pdf.crossref.fetch_crossref_item", return_value={"DOI": "10.1000/example", "type": "journal-article", "page": "100-101"}):
            result = run(self.path, "page-labels")
        self.assertTrue(result["changed"])
        reader = PdfReader(self.path)
        self.assertEqual(reader.metadata["/doi"], "10.1000/example")
        self.assertEqual(reader.metadata["/doiURL"], "https://doi.org/10.1000/example")
        self.assertEqual(reader.page_labels, ["cover page", "100", "101"])

    def test_alignment_uses_existing_doi_and_repairs_url(self):
        self.pdf(metadata={"/doi": "10.1000/example", "/doiURL": "wrong"})
        with patch("pydfdoi.pdf.extract_doi_from_text", side_effect=AssertionError("must not rescan DOI")), \
             patch("zotlink_pdf.crossref.fetch_crossref_item", return_value={"DOI": "10.1000/example", "type": "journal-article", "page": "100-101"}):
            run(self.path, "page-labels")
        self.assertEqual(PdfReader(self.path).metadata["/doiURL"], "https://doi.org/10.1000/example")

    def test_containers_and_article_numbers_unchanged(self):
        self.pdf()
        original = self.path.read_bytes()
        for item in [{"type": "book", "page": "1-3"}, {"type": "proceedings", "page": "1-3"}, {"type": "journal-article", "page": "e123"}]:
            self.assertIsNone(update_pdf_page_labels_from_crossref(self.path, crossref_item=item))
            self.assertEqual(self.path.read_bytes(), original)

    def test_short_pdf_not_modified(self):
        self.pdf(pages=1)
        original = self.path.read_bytes()
        with self.assertRaises(ValueError):
            update_pdf_page_labels_from_crossref(self.path, crossref_item={"type": "journal-article", "page": "1-20"})
        self.assertEqual(self.path.read_bytes(), original)

    def test_rename_with_crossref_and_url_repair(self):
        self.pdf(metadata={"/doi": "10.1000/example", "/doiURL": "wrong"})
        item = {"DOI": "10.1000/example", "type": "journal-article", "title": ["Main title"], "subtitle": ["Subtitle"], "author": [{"family": "Smith"}], "published-print": {"date-parts": [[2025]]}}
        with patch("zotlink_pdf.crossref.fetch_crossref_item", return_value=item):
            result = run(self.path, "rename")
        renamed = Path(result["path"])
        self.assertEqual(renamed.name, "Smith 2025 Main title  Subtitle.pdf")
        self.assertEqual(PdfReader(renamed).metadata["/Title"], "Main title: Subtitle")
        self.assertFalse(self.path.exists())
        self.assertEqual(PdfReader(renamed).metadata["/doiURL"], "https://doi.org/10.1000/example")
        before = renamed.read_bytes(), renamed.stat().st_mtime_ns
        with patch("zotlink_pdf.crossref.fetch_crossref_item", return_value=item), \
             patch("pathlib.Path.rename", side_effect=AssertionError("already matched files must not rename")):
            repeated = run(renamed, "rename")
        self.assertFalse(repeated["renamed"])
        self.assertTrue(repeated["skipped"])
        self.assertIn("已与目标相符", repeated["message"])
        self.assertEqual((renamed.read_bytes(), renamed.stat().st_mtime_ns), before)

    def test_rename_modes_omit_zero_edition(self):
        for mode, edition, suffix in (
            ("rename", 0, ""),
            ("rename-plus", "0", " [M]"),
        ):
            with self.subTest(mode=mode):
                self.pdf(metadata={"/doi": "10.1000/example"})
                item = {
                    "DOI": "10.1000/example",
                    "type": "book",
                    "title": ["Main title"],
                    "author": [{"family": "Smith"}],
                    "published-print": {"date-parts": [[2025]]},
                    "edition-number": edition,
                }
                with patch("zotlink_pdf.crossref.fetch_crossref_item", return_value=item):
                    renamed = Path(run(self.path, mode)["path"])
                self.assertEqual(renamed.name, f"Smith 2025 Main title{suffix}.pdf")

    def test_rename_plus_keeps_type_marker_last_on_collision(self):
        self.pdf(metadata={"/doi": "10.1000/example"})
        item = {"DOI": "10.1000/example", "type": "book-chapter", "title": ["Main title"],
                "author": [{"family": "Smith"}], "published-print": {"date-parts": [[2025]]}}
        occupied = self.path.with_name("Smith 2025 Main title [C].pdf")
        occupied.write_bytes(b"existing")
        with patch("zotlink_pdf.crossref.fetch_crossref_item", return_value=item):
            renamed = Path(run(self.path, "rename-plus")["path"])
            self.assertEqual(renamed.name, "Smith 2025 Main title (2) [C].pdf")
            self.assertFalse(run(renamed, "rename-plus")["renamed"])
        self.assertEqual(occupied.read_bytes(), b"existing")

    def test_batch_deduplicates_and_reports_once_without_zotero(self):
        base = Path(self.directory.name)
        self.pdf(metadata={"/doi": "10.1000/example"})
        task = {"mode": "doi-metadata-only", "files": [str(self.path)], "silent": False}
        write_json(base / ("a" * 32 + ".pdf-task.json"), task)
        write_json(base / ("b" * 32 + ".pdf-task.json"), task)
        reports, notice = drain_tasks(base, idle_seconds=0.01)
        self.assertEqual(len(reports), 1)
        self.assertTrue(notice)
        # The runner uses only its own files; no Zotero process or IPC is required for processing.
        with patch("runner.notify") as notification:
            self.assertEqual(main(["--mode", "doi-metadata-only", str(self.path)], base=base), 0)
            notification.assert_called_once()
        self.assertFalse((base / "pdf-batch.lock").exists())
        self.assertEqual(len(json.loads((base / "pdf-report-latest.json").read_text(encoding="utf-8"))), 1)

    def test_two_independent_processes_share_batch_without_zotero(self):
        base = Path(self.directory.name)
        runtime = base / "runtime"
        shutil.copytree(BASE, runtime / "pdf", ignore=shutil.ignore_patterns("__pycache__"))
        self.pdf(metadata={"/doi": "10.1000/example"})
        other = base / "Another.pdf"
        shutil.copyfile(self.path, other)
        command = [sys.executable, str(runtime / "pdf" / "runner.py"), "--mode", "doi-metadata-only", "--no-dialog"]
        processes = [subprocess.Popen(command + [str(pdf)], cwd=base, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for pdf in [self.path, other]]
        for process in processes:
            output, error = process.communicate(timeout=30)
            self.assertEqual(process.returncode, 0, (output + error).decode(errors="replace"))
        reports = json.loads((runtime / "pdf-report-latest.json").read_text(encoding="utf-8"))
        self.assertEqual(len(reports), 2)
        self.assertFalse((runtime / "pdf-batch.lock").exists())
        for pdf in [self.path, other]:
            self.assertEqual(PdfReader(pdf).metadata["/doiURL"], "https://doi.org/10.1000/example")

    def test_rename_plan_matches_shell_and_preserves_source(self):
        self.pdf(metadata={"/doi": "10.1000/example"})
        original = self.path.read_bytes()
        item = {"DOI": "10.1000/example", "type": "journal-article", "title": ["Main: Sub"],
                "author": [{"family": name} for name in ["Li", "Smith", "Park"]],
                "published-print": {"date-parts": [[2025]]}}
        output = self.path.parent / "plan.json"
        write_json(self.path.parent / "rename.json", {"template": "[lt%] fa%_ca% (y%) t%"})
        with patch("runner.__file__", str(self.path.parent / "runner.py")), patch(
                "zotlink_pdf.crossref.fetch_crossref_item", return_value=item):
            main(["--plan-rename", str(self.path), item["DOI"], str(output)])
            plan = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(plan["filename"], "[J] Li_Li et al. (2025) Main  Sub.pdf")
            self.assertEqual(original, self.path.read_bytes())
            self.assertEqual(Path(run(self.path, "rename-plus")["path"]).name, plan["filename"])

    def test_utf16_limits_and_collisions(self):
        from zotlink_pdf.citation import render_filename, DEFAULT_TEMPLATE, path_units
        args = dict(parent=self.path.parent, ca="Smith", fa="Smith", title="📚" * 240,
                    year=2022, subtitle="drop this", code="J", current=self.path)
        with patch.object(Path, "exists", side_effect=[True, False]):
            name = render_filename(DEFAULT_TEMPLATE, **args)
        self.assertTrue(name.endswith(" (2) [J].pdf"))
        self.assertNotIn("drop this", name)
        self.assertLessEqual(path_units(str(self.path.parent / name)), 259)
        self.assertLessEqual(path_units(name), 255)

    def test_template_validation_and_type_optional(self):
        from zotlink_pdf.citation import render_filename
        args = dict(parent=self.path.parent, ca="Li & Ma", fa="Li", year=2023, title="Title")
        self.assertEqual(render_filename("t%_fa%", **args), "Title_Li.pdf")
        for bad in ["bad%", "t%/fa%", "CON", "t%.pdf", "t% [lt%]", "t%: y%"]:
            with self.assertRaises(ValueError):
                render_filename(bad, **args)

    def test_plan_rejects_different_doi(self):
        self.pdf()
        with patch("zotlink_pdf.crossref.fetch_crossref_item", return_value={"DOI":"10.1000/wrong"}):
            with self.assertRaisesRegex(ValueError, "不同 DOI"):
                run(self.path, "rename-plus", plan_only=True, effective_doi="10.1000/right")

    def test_book_editor_edition_and_path_limit(self):
        item = {"type": "book", "title": ["Main title"], "subtitle": ["x" * 300], "editor": [{"family": "Smith"}], "edition-number": 2, "created": {"date-parts": [[2020]]}}
        name = build_citation_filename(item, parent=self.path.parent)
        self.assertIn("(ed.)", name)
        self.assertIn("(2nd ed.)", name)
        self.assertLessEqual(len(str(self.path.parent / name)), 259)


if __name__ == "__main__":
    unittest.main()


def test_legacy_title_arguments_preserve_info_and_xmp(tmp_path):
    import pikepdf
    from zotlink_pdf.pdf import write_pdf_metadata

    for i, original in enumerate((None, "", "Publisher title")):
        path = tmp_path / f"source{i}.pdf"
        with pikepdf.new() as pdf:
            pdf.add_blank_page()
            if original is not None:
                pdf.docinfo["/Title"] = original
            with pdf.open_metadata(update_docinfo=False, set_pikepdf_as_editor=False) as meta:
                meta["dc:title"] = "Independent XMP title"
            pdf.save(path)
        write_pdf_metadata(path, "10.1000/example", title="New name", title_from_filename=True, crossref_item={})
        target = path.rename(tmp_path / f"renamed{i}.pdf")
        with pikepdf.open(target) as pdf:
            assert ("/Title" in pdf.docinfo) == (original is not None)
            if original is not None:
                assert str(pdf.docinfo["/Title"]) == original
            assert pdf.open_metadata()["dc:title"] == "Independent XMP title"
            assert pdf.Root.ViewerPreferences.DisplayDocTitle is False
            assert str(pdf.docinfo["/doiURL"]) == "https://doi.org/10.1000/example"
