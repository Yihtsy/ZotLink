"""Strict CNKI record fallback using PDF Info identifiers, never saved HTML."""
from __future__ import annotations

from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path
import re
import time
import unicodedata
import urllib.request
from urllib.parse import urlsplit

from pypdf import PdfReader
import requests

from .citation import render_filename, DEFAULT_TEMPLATE, PLAIN_TEMPLATE

RECORD_URL = "https://oversea.cnki.net/openlink/detail"
MAX_HTML_BYTES = 2 * 1024 * 1024


def read_cnki_identifiers(path: Path) -> tuple[str, str] | None:
    values = {"cnkidbcode": set(), "cnkifilename": set()}
    for key, value in (PdfReader(str(path)).metadata or {}).items():
        name = str(key).lstrip("/").casefold()
        if name in values and str(value or "").strip():
            values[name].add(str(value).strip().upper())
    if not all(values.values()):
        return None
    if any(len(entries) != 1 for entries in values.values()):
        raise ValueError("CNKI 元数据的大小写变体存在冲突，未重命名")
    dbcode, filename = (next(iter(values[key])) for key in ("cnkidbcode", "cnkifilename"))
    if not re.fullmatch(r"[A-Z]{2,12}", dbcode) or not re.fullmatch(r"[A-Z0-9][A-Z0-9_.-]{0,119}", filename):
        raise ValueError("CNKI 元数据标识格式无效，未重命名")
    return dbcode, filename


class _Node:
    def __init__(self, tag: str = "", attrs: dict | None = None):
        self.tag = tag
        self.attrs = attrs or {}
        self.children: list[_Node | str] = []

    def text(self) -> str:
        if self.tag in {"script", "style", "sup"}:
            return ""
        return " ".join(child.text() if isinstance(child, _Node) else child for child in self.children)

    def nodes(self):
        yield self
        for child in self.children:
            if isinstance(child, _Node):
                yield from child.nodes()


class _Document(HTMLParser):
    def __init__(self, text: str):
        super().__init__(convert_charrefs=True)
        self.root = _Node()
        self.stack = [self.root]
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        node = _Node(tag, dict(attrs))
        self.stack[-1].children.append(node)
        if tag not in {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].children.append(_Node(tag, dict(attrs)))

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def _text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _valid_text(value: str) -> bool:
    return bool(value) and not any(unicodedata.category(char) in {"Cc", "Cs", "Co"} for char in value) and not any(
        marker in value for marker in ("\ufffd", "锟斤拷", "ï¿½")
    )


def parse_cnki_record(html: str, *, filename: str = "") -> dict:
    nodes = list(_Document(html).root.nodes())
    metas: dict[str, list[str]] = {}
    for node in nodes:
        if node.tag == "meta":
            name = (node.attrs.get("name") or node.attrs.get("property") or "").casefold()
            metas.setdefault(name, []).append(_text(node.attrs.get("content") or ""))
    heading = " ".join(node.text() for node in nodes if node.tag == "title")
    if re.search(r"验证码|安全验证|访问验证|登录|captcha|access denied|sign in|verify", heading, re.I) or any(
        node.tag == "form" and re.search(r"captcha|verify|login", str(node.attrs), re.I) for node in nodes
    ):
        raise ValueError("CNKI 返回验证或登录页面，未重命名")
    returned_ids = [node.attrs.get("value", "").strip().upper() for node in nodes if node.attrs.get("id", "").lower() == "paramfilename"]
    if filename and returned_ids and any(value != filename.upper() for value in returned_ids if value):
        raise ValueError("CNKI 返回了不同记录，未重命名")

    def first_meta(*keys):
        return next((value for key in keys for value in metas.get(key, []) if value), "")

    title = first_meta("citation_title", "dc.title") or next(
        (_text(node.text()) for node in nodes if "title-one" in node.attrs.get("class", "").split()), ""
    )
    authors = metas.get("citation_author") or metas.get("dc.creator") or []
    if not authors:
        author_node = next((node for node in nodes if node.attrs.get("id", "").lower() == "authorpart"), None)
        if author_node:
            author_nodes = [node for node in author_node.children if isinstance(node, _Node) and node.tag == "span"]
            if not author_nodes:
                author_nodes = [node for node in author_node.nodes() if node.tag == "a"]
            authors = [_text(node.text()) for node in author_nodes]
    authors = list(dict.fromkeys(_text(name) for author in authors for name in re.split(r"[;；]", author) if _text(name)))
    date = first_meta("citation_publication_date", "citation_date", "dc.date", "citation_year") or next(
        (_text(node.text()) for node in nodes if "top-tip" in node.attrs.get("class", "").split()), ""
    )
    years = set(re.findall(r"(?<!\d)(?:18|19|20|21)\d{2}(?!\d)", date))
    if (not _valid_text(title) or len(title) < 2 or not re.search(r"[\u3400-\u9fff]", title)
            or not authors or any(not _valid_text(author) or len(author) > 80
                                  or not any(char.isalpha() for char in author)
                                  or author.casefold() in {"unknown", "author", "作者", "佚名"} for author in authors)
            or len(years) != 1):
        raise ValueError("CNKI 作者、年份或中文标题缺失、乱码或存在歧义，未重命名")
    return {"title": title, "authors": authors, "year": next(iter(years))}


def _fetch_cnki_record_once(dbcode: str, filename: str, *, proxy: str | None = None) -> dict:
    try:
        proxy_options = {"proxies": {"http": proxy, "https": proxy}} if proxy else {}
        with requests.get(RECORD_URL, params={"dbcode": dbcode, "filename": filename},
                          headers={"User-Agent": "Mozilla/5.0 (compatible; ZotLink/0.8.6)", "Accept-Language": "zh-CN,zh;q=0.9"},
                          timeout=(5, 20), stream=True, **proxy_options) as response:
            response.raise_for_status()
            location = urlsplit(response.url)
            host = location.hostname or ""
            if location.scheme != "https" or not (host == "cnki.net" or host.endswith(".cnki.net")):
                raise ValueError("CNKI 跳转到未知网站，未重命名")
            if re.search(r"login|passport|captcha|verify", location.path, re.I):
                raise ValueError("CNKI 要求登录或验证，未重命名")
            data = bytearray()
            for chunk in response.iter_content(65536):
                data.extend(chunk)
                if len(data) > MAX_HTML_BYTES:
                    raise ValueError("CNKI 响应超过大小限制，未重命名")
            try:
                text = data.decode("utf-8-sig")
            except UnicodeDecodeError:
                declared = str(response.encoding or "").lower().replace("-", "")
                if declared not in {"gbk", "gb2312", "gb18030"} and not re.search(
                        rb"charset\s*=\s*['\"]?(?:gbk|gb2312|gb18030)", data[:8192], re.I):
                    raise
                text = data.decode("gb18030")
            return parse_cnki_record(text, filename=filename)
    except UnicodeError as error:
        raise ValueError("CNKI 页面编码无法可靠解析，未重命名") from error


def _configured_windows_proxy() -> str | None:
    """Read the enabled Windows proxy without applying the per-host bypass list."""
    getter = getattr(urllib.request, "getproxies_registry", None)
    if getter is None:
        return None
    try:
        values = getter()
        proxy = values.get("https") or values.get("http")
        if not proxy:
            return None
        if "://" not in proxy:
            proxy = "http://" + proxy
        parsed = urlsplit(proxy)
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
            return None
        return proxy
    except (OSError, ValueError, TypeError):
        return None


def _fetch_via_windows_proxy(dbcode: str, filename: str, proxy: str) -> dict:
    try:
        return _fetch_cnki_record_once(dbcode, filename, proxy=proxy)
    except requests.exceptions.SSLError as error:
        raise ValueError("CNKI 默认访问返回 HTTP 404，系统代理的证书验证失败；未重命名") from error
    except requests.exceptions.HTTPError as error:
        status = error.response.status_code if error.response is not None else None
        raise ValueError(f"CNKI 默认访问返回 HTTP 404，系统代理返回 HTTP {status or '未知'}；未重命名") from error
    except requests.exceptions.Timeout as error:
        raise ValueError("CNKI 默认访问返回 HTTP 404，系统代理查询超时；未重命名") from error
    except requests.exceptions.ConnectionError as error:
        raise ValueError("CNKI 默认访问返回 HTTP 404，无法连接已配置的系统代理；未重命名") from error
    except requests.exceptions.RequestException as error:
        raise ValueError("CNKI 默认访问返回 HTTP 404，系统代理请求失败；未重命名") from error


@lru_cache(maxsize=128)
def fetch_cnki_record(dbcode: str, filename: str) -> dict:
    for attempt in range(2):
        try:
            return _fetch_cnki_record_once(dbcode, filename)
        except requests.exceptions.SSLError as error:
            raise ValueError("CNKI 证书验证失败，请检查网络环境；未重命名") from error
        except requests.exceptions.HTTPError as error:
            status = error.response.status_code if error.response is not None else None
            if attempt == 0 and status in {404, 429, 500, 502, 503, 504}:
                time.sleep(0.5)
                continue
            if status == 404:
                proxy = _configured_windows_proxy()
                if proxy:
                    return _fetch_via_windows_proxy(dbcode, filename, proxy)
                raise ValueError("CNKI 返回 HTTP 404（已重试），记录可能暂不可用；请核对 cnkiDbcode、cnkiFilename 或稍后重试；未重命名") from error
            raise ValueError(f"CNKI 返回 HTTP {status or '未知'}；请检查访问权限或稍后重试；未重命名") from error
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as error:
            if attempt == 0:
                time.sleep(0.5)
                continue
            reason = "查询超时" if isinstance(error, requests.exceptions.Timeout) else "连接失败"
            raise ValueError(f"CNKI {reason}，请检查网络后重试；未重命名") from error
        except requests.exceptions.RequestException as error:
            raise ValueError("CNKI 网络请求失败，请稍后重试；未重命名") from error
    raise RuntimeError("CNKI 查询异常，未重命名")


def build_cnki_filename(record, *, parent, extension=".pdf", template=PLAIN_TEMPLATE, code=None, current=None):
    authors = record["authors"]
    author = authors[0] if len(authors) == 1 else " ".join(authors) if len(authors) == 2 else authors[0] + " 等"
    return render_filename(template, parent=parent, ca=author, fa=authors[0], year=record["year"],
                           title=record["title"], code=code, extension=extension, current=current)


def try_cnki_rename(path: Path, *, doi: str | None, reason: str, plus=False, template=None, plan_only=False) -> dict | None:
    identifiers = read_cnki_identifiers(path)
    if identifiers is None:
        return None
    template = template or (DEFAULT_TEMPLATE if plus else PLAIN_TEMPLATE)
    code = {"CJFQ": "J", "CJFD": "J", "CDFD": "DT", "CMFD": "DT", "CPFD": "P", "CCND": "N"}.get(identifiers[0].upper())
    if "lt%" in template and not code:
        raise ValueError("CNKI 文献类型无法映射，未重命名")
    record = fetch_cnki_record(*identifiers)
    filename = build_cnki_filename(record, parent=path.parent, extension=path.suffix,
                                   template=template, code=code, current=path)
    if plan_only:
        return {"filename": filename}
    target = path.with_name(filename)
    renamed = target != path
    if renamed:
        path.rename(target)
    return {"ok": True, "skipped": not renamed, "changed": renamed, "renamed": renamed,
            "path": str(target), "oldPath": str(path), "doi": doi, "metadataSource": "cnki",
            "message": "已通过 CNKI 回退重命名" if renamed else "文件名已与 CNKI 目标相符，不做重命名",
            "fallbackReason": reason, "cnkiDbcode": identifiers[0], "cnkiFilename": identifiers[1]}
