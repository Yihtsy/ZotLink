JOURNAL_TYPES = frozenset({"journal-article", "journal-issue", "journal-volume"})
BOOK_TYPES = frozenset({"book", "book-chapter", "book-part", "book-section", "edited-book", "monograph", "reference-book"})


def citation_type_code(item: dict) -> str | None:
    kind = str(item.get("type") or "").strip().lower()
    if kind == "posted-content":
        kind = str(item.get("subtype") or "").strip().lower()
        if not kind:
            return "U"
        if kind not in {"preprint", "working-paper", "unpublished", "unpublished-manuscript", "manuscript"}:
            return None
    if kind in {"unpublished", "unpublished-manuscript", "manuscript", "working-paper"}:
        return "U"
    if kind == "book" and item.get("editor") and not item.get("author"):
        return "V"
    return {
        "journal-article": "J", "book": "M", "monograph": "M", "edited-book": "V",
        "book-chapter": "C", "book-part": "C", "book-section": "C",
        "proceedings-article": "P", "dissertation": "DT", "thesis": "DT", "preprint": "PP", "reference-entry": "E",
        "report": "R", "software": "S", "newspaper-article": "N",
    }.get(kind)
