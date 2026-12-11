import re
from html.parser import HTMLParser


class _VisibleTextParser(HTMLParser):
    """Extract visible article text while ignoring script/style markup."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self._hidden_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag.lower() in {"script", "style", "noscript", "template"}:
            self._hidden_depth += 1

    def handle_endtag(self, tag):
        if tag.lower() in {"script", "style", "noscript", "template"} and self._hidden_depth:
            self._hidden_depth -= 1

    def handle_data(self, data):
        if not self._hidden_depth and data.strip():
            self.parts.append(data)


def clean_article_text(value):
    """Convert feed HTML into readable, whitespace-normalized article text."""
    raw = str(value or "")
    parser = _VisibleTextParser()
    try:
        parser.feed(raw)
        parser.close()
        visible = " ".join(parser.parts) if parser.parts else raw
    except Exception:
        visible = re.sub(r"<[^>]*>", " ", raw)
    return re.sub(r"\s+", " ", visible).strip()
