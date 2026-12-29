"""CNKI fallback regressions with synthetic PDFs and in-memory HTML fixtures."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "content" / "windows-pdf"))
from pypdf import PdfWriter, PdfReader
from runner import run
from zotlink_pdf.cnki import (read_cnki_identifiers, parse_cnki_record, fetch_cnki_record,
                             build_cnki_filename, RECORD_URL)

TITLE = "失语症患者语言能力评估路径"
AUTHORS = ["常辉", "孙奇玉", "朱正才"]
HTML = f"""<!doctype html><html><head><meta charset="UTF-8"><title>{TITLE}</title></head>
<body><p class="title-one">{TITLE}</p><h3 id="authorpart">
<span>常辉<sup>1</sup></span><span>孙奇玉</span><span>朱正才</span></h3>
<div class="top-tip">外语外文研究 . <a>2024 (04)</a></div>
<input id="paramfilename" value="WYWJ202404006"></body></html>"""
RECORD = {"title": TITLE, "authors": AUTHORS, "year": "2024"}
DOI_ITEM = {"DOI": "10.1000/example", "title": ["DOI title"], "type": "journal-article",
            "author": [{"family": "Author"}], "published": {"date-parts": [[2024]]}}


class CNKITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="zotlink-cnki-test-")
        self.path = Path(self.temp.name) / "Original.pdf"
        fetch_cnki_record.cache_clear()

    def tearDown(self):
        self.temp.cleanup()

    def pdf(self, metadata=None):
        writer = PdfWriter()
        writer.add_blank_page(300, 400)
        writer.add_metadata(metadata or {})
        writer.write(self.path)

    def metadata(self):
        return {"/doi": "10.1000/example", "/cnkiDbcode": "CJFQ", "/cnkiFilename": "WYWJ202404006"}

    def test_thesis_and_preprint_codes(self):
        from zotlink_pdf.kinds import citation_type_code
        for kind, expected in [("thesis","DT"), ("dissertation","DT"), ("preprint","PP"),
                               ("working-paper","U"), ("unpublished-manuscript","U"), ("book","M")]:
            self.assertEqual(citation_type_code({"type":kind}), expected)
        for subtype, expected in [("Preprint","PP"), ("working-paper","U"), ("","U"),
                                  ("manuscript","U"), ("other",None)]:
            self.assertEqual(citation_type_code({"type":"posted-content","subtype":subtype}), expected)

    def test_cnki_degree_label(self):
        for code in ("CDFD", "CMFD"):
            self.pdf({"/cnkiDbcode":code, "/cnkiFilename":"WYWJ202404006"})
            with patch("zotlink_pdf.cnki.fetch_cnki_record", return_value=RECORD):
                result = run(self.path, "rename-plus", plan_only=True)
                self.assertTrue(result["filename"].endswith(" [DT].pdf"))

    def test_shared_template_cnki(self):
        metadata = self.metadata()
        del metadata["/doi"]
        self.pdf(metadata)
        with patch("runner.rename_template", return_value="fa%_y% t% [lt%]"), patch(
                "zotlink_pdf.cnki.fetch_cnki_record", return_value=RECORD):
            result = run(self.path, "rename-plus", plan_only=True)
            self.assertEqual(result["filename"], f"常辉_2024 {TITLE} [J].pdf")
            self.assertTrue(self.path.exists())
            self.assertEqual(Path(run(self.path, "rename-plus")["path"]).name, result["filename"])

    def test_doi_success_never_reads_or_queries_cnki(self):
        self.pdf(self.metadata())
        with patch("zotlink_pdf.crossref.fetch_crossref_item", return_value=DOI_ITEM), \
             patch("zotlink_pdf.cnki.read_cnki_identifiers", side_effect=AssertionError("must not read CNKI")), \
             patch("zotlink_pdf.cnki.fetch_cnki_record", side_effect=AssertionError("must not query CNKI")):
            result = run(self.path, "rename")
        self.assertEqual(Path(result["path"]).name, "Author 2024 DOI title.pdf")

    def test_failed_doi_falls_back_and_preserves_pdf_bytes_and_id(self):
        self.pdf(self.metadata())
        before = self.path.read_bytes(), self.path.stat().st_ino
        with patch("zotlink_pdf.crossref.fetch_crossref_item", return_value=None), \
             patch("zotlink_pdf.cnki.fetch_cnki_record", return_value=RECORD) as fetch:
            result = run(self.path, "rename")
        fetch.assert_called_once_with("CJFQ", "WYWJ202404006")
        target = Path(result["path"])
        self.assertEqual(target.name, "常辉 等 2024 失语症患者语言能力评估路径.pdf")
        self.assertEqual((target.read_bytes(), target.stat().st_ino), before)
        self.assertEqual(PdfReader(target).metadata["/doi"], "10.1000/example")

    def test_no_doi_and_complete_cnki_fields(self):
        self.pdf({"/cnkiDbcode": "CJFQ", "/cnkiFilename": "WYWJ202404006"})
        with patch("pydfdoi.pdf.extract_doi_from_text", side_effect=lambda reader, max_pages: None if max_pages == 0 else self.fail("must not scan page text")), \
             patch("zotlink_pdf.cnki.fetch_cnki_record", return_value=RECORD):
            self.assertEqual(run(self.path, "rename")["metadataSource"], "cnki")

    def test_no_metadata_and_incomplete_cnki_uses_page_doi_fallback(self):
        self.pdf({"/cnkiDbcode": "CJFQ"})
        with patch("pydfdoi.pdf.extract_doi_from_text", side_effect=lambda reader, max_pages: "10.1000/example" if max_pages else None) as scan, \
             patch("zotlink_pdf.cnki.fetch_cnki_record", side_effect=AssertionError("missing CNKI field")), \
             patch("zotlink_pdf.crossref.fetch_crossref_item", return_value=DOI_ITEM) as lookup:
            result = run(self.path, "rename")
        self.assertEqual([call.kwargs['max_pages'] for call in scan.call_args_list], [0, 20])
        lookup.assert_called_once_with("10.1000/example")
        self.assertEqual(Path(result["path"]).name, "Author 2024 DOI title.pdf")

    def test_doi_url_metadata_has_priority_over_cnki(self):
        self.pdf({"/doiURL": "https://doi.org/10.1000/example", "/cnkiDbcode": "CJFQ", "/cnkiFilename": "WYWJ202404006"})
        with patch("pydfdoi.pdf.extract_doi_from_text", side_effect=lambda reader, max_pages: None if max_pages == 0 else self.fail("must not scan page text")), \
             patch("zotlink_pdf.cnki.fetch_cnki_record", side_effect=AssertionError("DOI metadata has priority")), \
             patch("zotlink_pdf.crossref.fetch_crossref_item", return_value=DOI_ITEM):
            result = run(self.path, "rename")
        self.assertEqual(Path(result["path"]).name, "Author 2024 DOI title.pdf")

    def test_incomplete_doi_metadata_can_fall_back(self):
        self.pdf(self.metadata())
        for failure in [None, {"DOI": "10.1000/example", "title": ["Missing authors"]}, RuntimeError("timeout")]:
            kwargs = {"side_effect": failure} if isinstance(failure, Exception) else {"return_value": failure}
            with patch("zotlink_pdf.crossref.fetch_crossref_item", **kwargs), \
                 patch("zotlink_pdf.cnki.fetch_cnki_record", return_value=RECORD):
                result = run(self.path, "rename")
                self.assertEqual(result["metadataSource"], "cnki")
                Path(result["path"]).rename(self.path)

    def test_each_missing_field_and_bare_dbcode_never_query(self):
        for missing in ["/cnkiDbcode", "/cnkiFilename"]:
            metadata = self.metadata()
            del metadata[missing]
            self.pdf(metadata)
            before = self.path.read_bytes()
            with patch("zotlink_pdf.crossref.fetch_crossref_item", return_value=None), \
                 patch("zotlink_pdf.cnki.fetch_cnki_record", side_effect=AssertionError("missing field must not query")):
                with self.assertRaises(ValueError):
                    run(self.path, "rename")
            self.assertEqual(self.path.read_bytes(), before)
        self.pdf({"/dbcode": "CJFQ", "/cnkiFilename": "WYWJ202404006"})
        self.assertIsNone(read_cnki_identifiers(self.path))

    def test_page_labels_and_metadata_commands_never_use_cnki(self):
        self.pdf(self.metadata())
        with patch("zotlink_pdf.crossref.fetch_crossref_item", return_value=None), \
             patch("zotlink_pdf.cnki.read_cnki_identifiers", side_effect=AssertionError("rename only")):
            with self.assertRaises(ValueError):
                run(self.path, "page-labels")
            self.assertTrue(run(self.path, "doi-metadata-only")["ok"])

    def test_collision_and_already_matching_name(self):
        self.pdf(self.metadata())
        target = self.path.parent / "常辉 等 2024 失语症患者语言能力评估路径.pdf"
        original = self.path.read_bytes()
        target.write_bytes(b"existing target must not be overwritten")
        with patch("zotlink_pdf.crossref.fetch_crossref_item", return_value=None), \
             patch("zotlink_pdf.cnki.fetch_cnki_record", return_value=RECORD):
            result = run(self.path, "rename")
            self.assertEqual(Path(result["path"]).name, "常辉 等 2024 失语症患者语言能力评估路径 (2).pdf")
            self.assertEqual(Path(result["path"]).read_bytes(), original)
            self.assertEqual(target.read_bytes(), b"existing target must not be overwritten")
            target.unlink()
            Path(result["path"]).rename(target)
            result = run(target, "rename")
            self.assertTrue(result["skipped"])
            self.assertEqual(target.read_bytes(), original)

    def test_case_variants_and_conflicts(self):
        self.pdf({"/cnkiDbCode": "cJfQ", "/CNKIFILENAME": "wywj202404006"})
        self.assertEqual(read_cnki_identifiers(self.path), ("CJFQ", "WYWJ202404006"))
        self.pdf({"/cnkiDbcode": "CJFQ", "/cnkiDbCode": "CMFD", "/cnkiFilename": "WYWJ202404006"})
        with self.assertRaisesRegex(ValueError, "冲突"):
            read_cnki_identifiers(self.path)

    def test_real_layout_fixture_and_author_rules(self):
        self.assertEqual(parse_cnki_record(HTML, filename="WYWJ202404006"), RECORD)
        for authors, label in [(["常辉"], "常辉"), (["常辉", "孙奇玉"], "常辉 孙奇玉"), (AUTHORS, "常辉 等")]:
            record = {**RECORD, "authors": authors}
            self.assertEqual(build_cnki_filename(record, parent=self.path.parent), f"{label} 2024 {TITLE}.pdf")

    def test_invalid_pages_never_rename_or_modify(self):
        self.pdf(self.metadata())
        before = self.path.read_bytes()
        pages = ["<title>安全验证</title>", HTML.replace(TITLE, "\ufffd"),
                 HTML.replace('class="top-tip"', 'class="not-a-date"'),
                 HTML.replace("WYWJ202404006", "OTHER2024001"),
                 HTML + '<form id="captcha"></form>']
        for page in pages:
            with patch("zotlink_pdf.crossref.fetch_crossref_item", return_value=None), \
                 patch("zotlink_pdf.cnki.fetch_cnki_record", side_effect=lambda *args: parse_cnki_record(page, filename="WYWJ202404006")):
                with self.assertRaises(ValueError):
                    run(self.path, "rename")
            self.assertEqual(self.path.read_bytes(), before)

    def test_request_is_stable_verified_https_and_in_memory(self):
        response = MagicMock()
        response.url = "https://oversea.cnki.net/kcms2/article/abstract?v=transient"
        response.iter_content.return_value = [HTML.encode("utf-8")]
        response.__enter__.return_value = response
        with patch("zotlink_pdf.cnki.requests.get", return_value=response) as request:
            self.assertEqual(fetch_cnki_record("CJFQ", "WYWJ202404006"), RECORD)
        self.assertEqual(request.call_args.args, (RECORD_URL,))
        self.assertEqual(request.call_args.kwargs["params"], {"dbcode": "CJFQ", "filename": "WYWJ202404006"})
        self.assertNotIn("verify", request.call_args.kwargs, "TLS verification must remain enabled")
        self.assertEqual(list(self.path.parent.iterdir()), [], "HTML must never be saved")

    def test_network_failure_and_path_limits(self):
        import requests
        self.pdf(self.metadata())
        before = self.path.read_bytes()
        with patch("zotlink_pdf.crossref.fetch_crossref_item", return_value=None), \
             patch("zotlink_pdf.cnki.requests.get", side_effect=requests.Timeout()):
            with self.assertRaisesRegex(ValueError, "超时"):
                run(self.path, "rename")
        self.assertEqual(self.path.read_bytes(), before)
        long_name = build_cnki_filename({**RECORD, "title": TITLE * 80}, parent=self.path.parent)
        self.assertLessEqual(len(str(self.path.parent / long_name)), 259)
        self.assertLessEqual(len(long_name), 255)
        self.assertTrue(long_name.startswith("常辉 等 2024 "))

    def test_http_404_retry_and_precise_diagnostics(self):
        import requests
        response = MagicMock()
        response.url = "https://oversea.cnki.net/kcms2/article/abstract?v=transient"
        response.iter_content.return_value = [HTML.encode("utf-8")]
        response.__enter__.return_value = response
        missing = MagicMock()
        missing.status_code = 404
        response.raise_for_status.side_effect = [requests.HTTPError(response=missing), None]
        with patch("zotlink_pdf.cnki.requests.get", return_value=response) as request, \
             patch("zotlink_pdf.cnki.time.sleep"):
            self.assertEqual(fetch_cnki_record("CJFQ", "WYWJ202404006"), RECORD)
            self.assertEqual(request.call_count, 2)
        fetch_cnki_record.cache_clear()
        response.raise_for_status.side_effect = requests.HTTPError(response=missing)
        with patch("zotlink_pdf.cnki.requests.get", return_value=response) as request, \
             patch("zotlink_pdf.cnki.time.sleep"), patch("zotlink_pdf.cnki._configured_windows_proxy", return_value=None), \
             self.assertRaisesRegex(ValueError, "HTTP 404"):
            fetch_cnki_record("CJFQ", "WYWJ202404006")
        self.assertEqual(request.call_count, 2)

    def test_404_uses_configured_windows_proxy_without_changing_system_settings(self):
        import requests
        missing = MagicMock()
        missing.status_code = 404
        bad = MagicMock()
        bad.__enter__.return_value = bad
        bad.raise_for_status.side_effect = requests.HTTPError(response=missing)
        good = MagicMock()
        good.__enter__.return_value = good
        good.url = "https://oversea.cnki.net/kcms2/article/abstract?v=transient"
        good.iter_content.return_value = [HTML.encode("utf-8")]
        with patch("zotlink_pdf.cnki.requests.get", side_effect=[bad, bad, good]) as request, \
             patch("zotlink_pdf.cnki.time.sleep"), \
             patch("zotlink_pdf.cnki._configured_windows_proxy", return_value="http://127.0.0.1:12345"):
            self.assertEqual(fetch_cnki_record("CJFQ", "WYWJ202404006"), RECORD)
        self.assertNotIn("proxies", request.call_args_list[0].kwargs)
        self.assertNotIn("proxies", request.call_args_list[1].kwargs)
        self.assertEqual(request.call_args_list[2].kwargs["proxies"],
                         {"http": "http://127.0.0.1:12345", "https": "http://127.0.0.1:12345"})
        self.assertNotIn("verify", request.call_args_list[2].kwargs)

    def test_proxy_failure_explains_both_routes(self):
        import requests
        missing = MagicMock()
        missing.status_code = 404
        bad = MagicMock()
        bad.__enter__.return_value = bad
        bad.raise_for_status.side_effect = requests.HTTPError(response=missing)
        with patch("zotlink_pdf.cnki.requests.get", side_effect=[bad, bad, requests.ConnectionError()]), \
             patch("zotlink_pdf.cnki.time.sleep"), \
             patch("zotlink_pdf.cnki._configured_windows_proxy", return_value="http://127.0.0.1:12345"), \
             self.assertRaisesRegex(ValueError, "默认访问返回 HTTP 404.*无法连接.*系统代理"):
            fetch_cnki_record("CJFQ", "WYWJ202204008")

    def test_timeout_and_ssl_error_have_distinct_messages(self):
        import requests
        for error, message, attempts in [(requests.Timeout(), "超时", 2),
                                         (requests.exceptions.SSLError(), "证书验证失败", 1)]:
            fetch_cnki_record.cache_clear()
            with patch("zotlink_pdf.cnki.requests.get", side_effect=error) as request, \
                 patch("zotlink_pdf.cnki.time.sleep"), self.assertRaisesRegex(ValueError, message):
                fetch_cnki_record("CJFQ", "WYWJ202404006")
            self.assertEqual(request.call_count, attempts)


if __name__ == "__main__":
    unittest.main()
