"""DOI priority and PDF writes for the independently bundled Windows tools."""
from __future__ import annotations

import os
import re
import shutil
import tempfile
from pathlib import Path

import pikepdf
from importlib.metadata import PackageNotFoundError, version


def extract_pdf_doi(path: Path | str, max_pages: int = 20) -> str | None:
    install = 'py -3 -m pip install --upgrade "pydfdoi>=0.1.4"'
    try:
        installed = version("pydfdoi")
        release = re.match(r"^(\d+)\.(\d+)\.(\d+)", installed)
        if not release or tuple(map(int, release.groups())) < (0, 1, 4):
            raise RuntimeError(f"当前 pydfdoi 版本为 {installed}，请运行 {install}")
        from pydfdoi import extract_doi
    except (PackageNotFoundError, ImportError) as error:
        raise RuntimeError(f"缺少可用的 pydfdoi，请运行 {install}") from error
    return extract_doi(path, max_pages=max_pages)


def commit_pdf(path: Path, temporary: Path) -> None:
    """Validate output and write through the existing file to keep its file ID."""
    with pikepdf.open(temporary) as pdf:
        if not len(pdf.pages):
            raise ValueError("输出 PDF 没有页面")
    backup_fd, backup_name = tempfile.mkstemp(prefix="zotlink-backup-", suffix=".pdf", dir=path.parent)
    os.close(backup_fd)
    backup = Path(backup_name)
    preserve_backup = False
    try:
        shutil.copyfile(path, backup)
        try:
            with temporary.open("rb") as source, path.open("r+b") as destination:
                shutil.copyfileobj(source, destination)
                destination.truncate()
                destination.flush()
                os.fsync(destination.fileno())
        except Exception as error:
            try:
                shutil.copyfile(backup, path)
            except Exception as rollback:
                preserve_backup = True
                raise RuntimeError(f"PDF 写入失败且无法恢复；备份保留于 {backup}: {rollback}") from error
            raise
    finally:
        if not preserve_backup:
            backup.unlink(missing_ok=True)


def lookup_document_title(doi, item=None):
    from .citation import document_title
    from .crossref import fetch_crossref_item as lookup

    if not doi:
        return None
    if item is None:
        try:
            item = lookup(doi)
        except Exception:
            return None
    return document_title(item, doi)


def write_pdf_metadata(path: Path | str, doi: str, *, crossref_item=None, title_from_filename: bool = False, title: str | None = None) -> bool:
    path = Path(path)
    full_title = lookup_document_title(doi, crossref_item)
    fd, name = tempfile.mkstemp(prefix="zotlink-write-", suffix=".pdf", dir=path.parent)
    os.close(fd)
    temporary = Path(name)
    try:
        with pikepdf.open(path) as pdf:
            expected = {"/doi": doi, "/doiURL": f"https://doi.org/{doi}"}
            if full_title:
                expected["/Title"] = full_title
            changed = any(str(pdf.docinfo.get(key, "")) != value for key, value in expected.items())
            action = pdf.Root.get("/OpenAction")
            correct_action = (isinstance(action, pikepdf.Array) and len(action) == 2 and len(pdf.pages)
                              and getattr(action[0], "objgen", None) == pdf.pages[0].obj.objgen
                              and str(action[1]) == "/Fit")
            preferences = pdf.Root.get("/ViewerPreferences", {})
            changed = changed or not correct_action or preferences.get("/DisplayDocTitle") is not False
            if "/Metadata" in pdf.Root:
                with pdf.open_metadata(set_pikepdf_as_editor=False, update_docinfo=False) as metadata:
                    for key in list(metadata):
                        name = key.rsplit(":", 1)[-1].casefold()
                        if name == "doi" and str(metadata[key]) != doi:
                            changed = True
                        elif name == "doiurl" and str(metadata[key]) != f"https://doi.org/{doi}":
                            changed = True
            if not changed:
                return False
            pdf.docinfo["/doi"] = doi
            pdf.docinfo["/doiURL"] = f"https://doi.org/{doi}"
            for key in list(pdf.docinfo):
                tail = re.split(r"[/}:#]", str(key))[-1].casefold()
                if tail in {"doi", "doiurl"}:
                    pdf.docinfo[key] = doi if tail == "doi" else f"https://doi.org/{doi}"
            if full_title:
                pdf.docinfo["/Title"] = full_title
            if len(pdf.pages):
                pdf.Root.OpenAction = pikepdf.Array([pdf.pages[0].obj, pikepdf.Name("/Fit")])
            if "/ViewerPreferences" not in pdf.Root:
                pdf.Root.ViewerPreferences = pikepdf.Dictionary()
            pdf.Root.ViewerPreferences.DisplayDocTitle = False
            # Keep any existing XMP DOI fields consistent with the authoritative Info DOI.
            if "/Metadata" in pdf.Root:
                with pdf.open_metadata(set_pikepdf_as_editor=False, update_docinfo=False) as metadata:
                    for key in list(metadata):
                        if key.rsplit(":", 1)[-1].casefold() == "doi":
                            metadata[key] = doi
                        elif key.rsplit(":", 1)[-1].casefold() == "doiurl":
                            metadata[key] = f"https://doi.org/{doi}"
            pdf.save(temporary, fix_metadata_version=False)
        commit_pdf(path, temporary)
        return True
    finally:
        temporary.unlink(missing_ok=True)
