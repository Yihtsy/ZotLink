"""Citation metadata formatting for filenames."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from .kinds import BOOK_TYPES, JOURNAL_TYPES
from .publishers import publisher_for_doi, publisher_for_name

INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
WHITESPACE_RE = re.compile(r"\s+")
MAX_PATH_LENGTH = 259
MAX_FILENAME_LENGTH = 255


def clean_filename_piece(text: str, *, collapse_whitespace: bool = True) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = INVALID_FILENAME_CHARS.sub(" ", text)
    if collapse_whitespace:
        text = WHITESPACE_RE.sub(" ", text)
    return text.strip(" .")


def _first_text(value: object) -> str | None:
    if isinstance(value, list) and value:
        return str(value[0])
    if isinstance(value, str):
        return value
    return None


def _strip_markup(text: str | None) -> str | None:
    if not text:
        return None
    text = re.sub(r"<[^>]+>", "", text)
    text = WHITESPACE_RE.sub(" ", text).strip()
    text = re.sub(r"\s+®", "®", text)
    return text or None


def _person_family(person: dict) -> str:
    return clean_filename_piece(str(person.get("family") or person.get("name") or "Unknown"))


def _people_cite_form(people: list[dict]) -> str | None:
    if not people:
        return None
    if len(people) == 1:
        return _person_family(people[0])
    if len(people) == 2:
        return f"{_person_family(people[0])} & {_person_family(people[1])}"
    return f"{_person_family(people[0])} et al."


def first_author_label(item: dict) -> str:
    return _people_cite_form(item.get("author") or []) or "Unknown"


def editor_label(item: dict) -> str | None:
    return _people_cite_form(item.get("editor") or [])


def item_years(item: dict) -> dict[str, int]:
    years: dict[str, int] = {}
    for key in ("indexed", "created", "deposited", "published-print", "published-online", "published", "issued"):
        parts = ((item.get(key) or {}).get("date-parts") or [])
        if parts and parts[0] and parts[0][0]:
            years[key] = int(parts[0][0])
    return years


def _publisher_code(doi: str | None, item: dict, publisher: str | None = None) -> str | None:
    if publisher:
        normalized = publisher.casefold().replace(".", "").replace(" ", "")
        if normalized in {"jb", "johnbenjamins", "benjamins"}:
            return "JB"
        if normalized in {"cup", "cambridge", "cambridgeuniversitypress"}:
            return "CUP"
        if normalized in {"routledge", "taylor&francis", "t&f", "taylorfrancis"}:
            return "Routledge"
        if normalized in {"springer", "springernature", "sn", "palgrave", "palgravemacmillan"}:
            return "Springer"
        if normalized in {"dg", "degruyter", "degruyter"}:
            return "dG"
        if normalized in {"bloomsbury"}:
            return "Bloomsbury"
        if normalized in {"oup", "oxford", "oxforduniversitypress"}:
            return "OUP"
        if normalized in {"wiley", "johnwiley", "johnwiley&sons"}:
            return "Wiley"

    publisher = publisher_for_name(item.get("publisher")) or publisher_for_doi(doi)
    if not publisher:
        return None
    name = publisher.name.casefold()
    abbreviation = publisher.abbreviation.casefold()
    if "john benjamins" in name or "john benjamins" in abbreviation:
        return "JB"
    if "cambridge university press" in name or abbreviation == "cup":
        return "CUP"
    if "routledge" in name or "taylor & francis" in name:
        return "Routledge"
    if "springer" in name or "palgrave" in name:
        return "Springer"
    if "de gruyter" in name:
        return "dG"
    if "bloomsbury" in name:
        return "Bloomsbury"
    if "oxford university press" in name or abbreviation == "oup":
        return "OUP"
    if "wiley" in name:
        return "Wiley"
    return publisher.abbreviation


def _document_kind(item: dict, document_type: str | None = None) -> str:
    if document_type == "book":
        return "book"
    if document_type == "journal_article":
        return "journal_article"
    work_type = item.get("type")
    if work_type in BOOK_TYPES:
        return "book"
    if work_type in JOURNAL_TYPES:
        return "journal_article"
    return "book" if item.get("editor") else "journal_article"


def item_year(item: dict, *, doi: str | None = None, publisher: str | None = None, document_type: str | None = None) -> str:
    years = item_years(item)
    if _document_kind(item, document_type=document_type) == "book":
        publisher_code = _publisher_code(doi, item, publisher=publisher)
        if publisher_code in {"Routledge", "JB", "Springer", "Wiley"} and "published-print" in years:
            return str(years["published-print"])
        if publisher_code in {"CUP", "dG", "Bloomsbury", "OUP"} and "created" in years:
            return str(years["created"])
        if "created" in years:
            return str(years["created"])
    else:
        for key in ("published-print", "published", "published-online", "created"):
            if key in years:
                return str(years[key])
    for key in ("published-print", "published", "published-online", "issued", "created", "deposited", "indexed"):
        if key in years:
            return str(years[key])
    return "n.d."


def document_title(item, doi):
    """Return the matching record's complete title without filename filtering."""
    import html
    import re

    if not doi or not isinstance(item, dict) or str(item.get("DOI", "")).strip().casefold() != doi.strip().casefold():
        return None

    def text(key):
        value = item.get(key)
        if isinstance(value, list):
            value = next((v for v in value if isinstance(v, str) and v.strip()), "")
        if not isinstance(value, str):
            return ""
        plain = re.sub(r"</?[a-zA-Z][\w:.-]*(?:\s+[^<>]*)?/?>", "", value)
        return " ".join(html.unescape(plain).split())

    main, sub = text("title"), text("subtitle")
    if not main or main.casefold() in {"untitled", "[no title]", "no title"}:
        return None
    if not sub or main.casefold() == sub.casefold():
        return main
    if re.search(r"(?:[\s:：—–-])" + re.escape(sub) + r"$", main, re.I):
        return main
    sub = sub.lstrip(":： ").strip()
    if not sub:
        return main
    end = main.rstrip("”’\"'）)]")
    separator = " " if end.endswith(("?", "？", "!", "！", ".", "。", "…", ":", "：", "—", "–", ";", "；")) else ": "
    return main + separator + sub


def item_title(item: dict) -> str:
    return clean_filename_piece(_strip_markup(_first_text(item.get("title"))) or "Untitled")


def item_subtitle(item: dict) -> str | None:
    return _strip_markup(_first_text(item.get("subtitle")))


def _split_title(title: str) -> tuple[str, str | None]:
    if ":" not in title:
        return title, None
    main, subtitle = title.split(":", 1)
    main = main.strip()
    subtitle = subtitle.strip()
    return main or title, subtitle or None


def _edition_suffix(item: dict) -> str:
    edition_number = item.get("edition-number")
    try:
        edition = int(edition_number)
    except (TypeError, ValueError):
        return ""
    if edition in (0, 1):
        return ""
    if edition == 2:
        return " (2nd ed.)"
    if edition == 3:
        return " (3rd ed.)"
    return f" ({edition}th ed.)"


def _series_number(doi: str | None, item: dict, *, publisher: str | None = None, document_type: str | None = None) -> str | None:
    if _document_kind(item, document_type=document_type) != "book" or _publisher_code(doi, item, publisher=publisher) != "JB" or not doi:
        return None
    number = doi.split(".")[-1]
    return number if number.isdigit() else None


def _doc_type(item: dict) -> str | None:
    update_to = item.get("update-to") or []
    if update_to:
        return update_to[0].get("type")
    return item.get("type")


DEFAULT_TEMPLATE = "ca% y% t% [lt%]"
PLAIN_TEMPLATE = "ca% y% t%"
TOKEN = re.compile(r"ca%|fa%|lt%|y%|t%")


def path_units(value: str) -> int:
    return len(value.encode("utf-16-le")) // 2


def validate_template(template: str) -> str:
    template = unicodedata.normalize("NFKC", template).strip()
    if (not TOKEN.search(template) or "%" in TOKEN.sub("", template)
            or INVALID_FILENAME_CHARS.search(template) or template.lower().endswith(".pdf")):
        raise ValueError("命名模板无效，请使用 ca%、fa%、y%、t%、lt%，不填扩展名")
    return template


def render_filename(template, *, parent, ca, fa, year, title, subtitle="", code=None,
                    edition="", extension=".pdf", current=None, max_path_chars=MAX_PATH_LENGTH):
    template = validate_template(template)
    if "lt%" in template and not code:
        raise ValueError("文献类型无法映射，请检查题录或移除 lt%")
    fields = {"ca%": ca, "fa%": fa, "y%": str(year), "lt%": code}
    main = clean_filename_piece(title)
    full = main + ("  " + clean_filename_piece(subtitle) if subtitle else "")
    limit = min(MAX_FILENAME_LENGTH, max_path_chars - path_units(str(parent.resolve() / "x")[:-1])) if parent else MAX_FILENAME_LENGTH

    def format_name(text, number):
        fields["t%"] = text.rstrip(" .") + edition
        pattern = template
        if number > 1:
            pos = len(pattern) - 6 if pattern.endswith(" [lt%]") else len(pattern)
            pattern = pattern[:pos] + f" ({number})" + pattern[pos:]
        stem = clean_filename_piece(TOKEN.sub(lambda m: fields[m[0]], pattern), collapse_whitespace=False)
        if not stem or re.match(r"^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]) *(?:\.|$)", stem, re.I):
            raise ValueError("模板生成的文件名为空或为 Windows 保留名")
        return stem + extension

    for number in range(1, 1000):
        name = format_name(full, number)
        if path_units(name) > limit:
            name = format_name(main, number)
            if path_units(name) > limit:
                lo, hi = 0, len(main)
                while lo < hi:
                    mid = (lo + hi + 1) // 2
                    if path_units(format_name(main[:mid], number)) <= limit:
                        lo = mid
                    else:
                        hi = mid - 1
                if not lo or "t%" not in template:
                    raise ValueError("目标路径过长，无法保留模板字段，未重命名")
                name = format_name(main[:lo], number)
        if current is None or parent / name == current or not (parent / name).exists():
            return name
    raise FileExistsError("未找到可用的文件名")


def build_citation_filename(item, *, doi=None, publisher=None, document_type=None,
                            year_override=None, extension=".pdf", parent=None,
                            max_path_chars=MAX_PATH_LENGTH, template=PLAIN_TEMPLATE,
                            current=None, code=None):
    people = item.get("author") or item.get("editor") or []
    ca = _people_cite_form(people)
    if not ca:
        raise ValueError("引用信息没有作者或编者")
    if not item.get("author"):
        ca += " (ed.)" if len(people) == 1 else " (eds.)"
    year = year_override or item_year(item, doi=doi, publisher=publisher, document_type=document_type)
    title = (_strip_markup(_first_text(item.get("title"))) or "Untitled").rstrip("?")
    subtitle = item_subtitle(item)
    if not subtitle:
        title, subtitle = _split_title(title)
    series = _series_number(doi, item, publisher=publisher, document_type=document_type)
    if series and template in (PLAIN_TEMPLATE, DEFAULT_TEMPLATE):
        template = f"{series}. {template}"
    return render_filename(template, parent=parent, ca=ca, fa=_person_family(people[0]),
                           year=year, title=title, subtitle=(subtitle or "").rstrip("?"),
                           edition=_edition_suffix(item), code=code, extension=extension,
                           current=current, max_path_chars=max_path_chars)
