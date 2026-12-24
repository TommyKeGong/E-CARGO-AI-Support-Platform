from hashlib import sha256
from html.parser import HTMLParser

from app.evidence.receipts import render
from app.evidence.service import Evidence


class Reader(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.fragments = [], []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)

    def handle_data(self, data):
        self.fragments.append(data)


def test_readable_receipt_exact_text_including_punctuation_and_non_ascii():
    quoted = "A <team> & a second “group”.\n  Conditions differ."
    evidence = Evidence(
        "fixture",
        "edition-b",
        "p1:0-48",
        'A & B: "C"',
        quoted,
        "https://example.invalid/paper#page=1",
        1,
        attribution="A. Researcher & B. Writer",
        license_url="https://creativecommons.org/licenses/by/4.0/",
    )
    html = render(evidence.document())
    reader = Reader()
    reader.feed(html)
    reader.close()
    assert quoted in reader.fragments
    assert evidence.title in reader.fragments
    assert evidence.attribution in reader.fragments
    assert sha256(quoted.encode()).hexdigest() in reader.fragments
    assert "team" not in reader.tags and reader.tags.count("a") == 1


def test_local_only_canonical_uri_is_not_an_external_source():
    ev = Evidence("x", "v1", "p4", "Fixture", "Test.", "http://127.0.0.1/x")
    html = render(ev.document())
    assert "<a " not in html and "No public publisher link" in html
    assert "Not recorded" in html
