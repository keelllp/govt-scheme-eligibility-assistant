import pytest

from scheme_assistant.ingest.fetch import Document, FetchError, fetch_document, html_to_text


class _Response:
    def __init__(self, status_code: int, text: str):
        self.status_code = status_code
        self.text = text


def test_html_to_text_strips_tags_and_collapses_whitespace():
    html = "<html><body><p>Applicant must be   18\n\nyears</p></body></html>"
    assert html_to_text(html) == "Applicant must be 18 years"


def test_html_to_text_drops_script_and_style_content():
    html = "<body><script>var x = 'eligible';</script><style>.a{}</style><p>Real text</p></body>"
    assert html_to_text(html) == "Real text"


def test_fetch_writes_and_reuses_the_cache(tmp_path, monkeypatch):
    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        return _Response(200, "<p>Applicant must be 60 years or above.</p>")

    monkeypatch.setattr("scheme_assistant.ingest.fetch._http_get", fake_get)

    first = fetch_document("https://example.gov.in/a", cache_dir=tmp_path)
    second = fetch_document("https://example.gov.in/a", cache_dir=tmp_path)

    assert first.text == "Applicant must be 60 years or above."
    assert second.text == first.text
    assert calls == ["https://example.gov.in/a"], "second call must come from cache"


def test_refresh_bypasses_the_cache(tmp_path, monkeypatch):
    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        return _Response(200, "<p>text</p>")

    monkeypatch.setattr("scheme_assistant.ingest.fetch._http_get", fake_get)
    fetch_document("https://example.gov.in/b", cache_dir=tmp_path)
    fetch_document("https://example.gov.in/b", cache_dir=tmp_path, refresh=True)
    assert len(calls) == 2


def test_non_200_raises_naming_the_url(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "scheme_assistant.ingest.fetch._http_get",
        lambda url, **kwargs: _Response(403, ""),
    )
    with pytest.raises(FetchError, match="example.gov.in/c"):
        fetch_document("https://example.gov.in/c", cache_dir=tmp_path)


def test_network_failure_raises_naming_the_url(tmp_path, monkeypatch):
    def boom(url, **kwargs):
        raise OSError("dns failure")

    monkeypatch.setattr("scheme_assistant.ingest.fetch._http_get", boom)
    with pytest.raises(FetchError, match="example.gov.in/e"):
        fetch_document("https://example.gov.in/e", cache_dir=tmp_path)


def test_document_records_a_content_hash(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "scheme_assistant.ingest.fetch._http_get",
        lambda url, **kwargs: _Response(200, "<p>stable</p>"),
    )
    doc = fetch_document("https://example.gov.in/d", cache_dir=tmp_path)
    assert isinstance(doc, Document)
    assert len(doc.sha256) == 64


def test_different_urls_do_not_share_a_cache_entry(tmp_path, monkeypatch):
    pages = {
        "https://example.gov.in/x": "<p>page x</p>",
        "https://example.gov.in/y": "<p>page y</p>",
    }
    monkeypatch.setattr(
        "scheme_assistant.ingest.fetch._http_get",
        lambda url, **kwargs: _Response(200, pages[url]),
    )
    assert fetch_document("https://example.gov.in/x", cache_dir=tmp_path).text == "page x"
    assert fetch_document("https://example.gov.in/y", cache_dir=tmp_path).text == "page y"
