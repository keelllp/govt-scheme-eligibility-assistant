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

    first = fetch_document("https://example.gov.in/a", cache_dir=tmp_path, render=False)
    second = fetch_document("https://example.gov.in/a", cache_dir=tmp_path, render=False)

    assert first.text == "Applicant must be 60 years or above."
    assert second.text == first.text
    assert calls == ["https://example.gov.in/a"], "second call must come from cache"


def test_refresh_bypasses_the_cache(tmp_path, monkeypatch):
    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        return _Response(200, "<p>text</p>")

    monkeypatch.setattr("scheme_assistant.ingest.fetch._http_get", fake_get)
    fetch_document("https://example.gov.in/b", cache_dir=tmp_path, render=False)
    fetch_document("https://example.gov.in/b", cache_dir=tmp_path, refresh=True, render=False)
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
    doc = fetch_document("https://example.gov.in/d", cache_dir=tmp_path, render=False)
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
    assert fetch_document("https://example.gov.in/x", cache_dir=tmp_path, render=False).text == "page x"
    assert fetch_document("https://example.gov.in/y", cache_dir=tmp_path, render=False).text == "page y"


SHELL = "<body><app-root></app-root></body>"
FULL = "<body><p>" + ("Eligibility criteria text. " * 60) + "</p></body>"
RENDERED = "<body><p>" + ("Rendered eligibility text. " * 60) + "</p></body>"


def _static(html):
    return lambda url, **kwargs: _Response(200, html)


def test_rich_static_page_does_not_invoke_the_renderer(tmp_path, monkeypatch):
    rendered = []
    monkeypatch.setattr("scheme_assistant.ingest.fetch._http_get", _static(FULL))
    monkeypatch.setattr(
        "scheme_assistant.ingest.fetch._render_html",
        lambda url, **kw: rendered.append(url) or RENDERED,
    )
    doc = fetch_document("https://example.gov.in/rich", cache_dir=tmp_path)
    assert rendered == []
    assert doc.rendered is False
    assert "Eligibility criteria text." in doc.text


def test_empty_shell_falls_back_to_the_renderer(tmp_path, monkeypatch):
    rendered = []
    monkeypatch.setattr("scheme_assistant.ingest.fetch._http_get", _static(SHELL))
    monkeypatch.setattr(
        "scheme_assistant.ingest.fetch._render_html",
        lambda url, **kw: rendered.append(url) or RENDERED,
    )
    doc = fetch_document("https://example.gov.in/spa", cache_dir=tmp_path)
    assert rendered == ["https://example.gov.in/spa"]
    assert doc.rendered is True
    assert "Rendered eligibility text." in doc.text


def test_render_false_never_invokes_the_renderer(tmp_path, monkeypatch):
    rendered = []
    monkeypatch.setattr("scheme_assistant.ingest.fetch._http_get", _static(SHELL))
    monkeypatch.setattr(
        "scheme_assistant.ingest.fetch._render_html",
        lambda url, **kw: rendered.append(url) or RENDERED,
    )
    doc = fetch_document("https://example.gov.in/spa2", cache_dir=tmp_path, render=False)
    assert rendered == []
    assert doc.rendered is False


def test_render_true_skips_the_static_fetch(tmp_path, monkeypatch):
    static_calls = []

    def fake_get(url, **kwargs):
        static_calls.append(url)
        return _Response(200, FULL)

    monkeypatch.setattr("scheme_assistant.ingest.fetch._http_get", fake_get)
    monkeypatch.setattr("scheme_assistant.ingest.fetch._render_html", lambda url, **kw: RENDERED)
    doc = fetch_document("https://example.gov.in/forced", cache_dir=tmp_path, render=True)
    assert static_calls == []
    assert doc.rendered is True


def test_renderer_failure_raises_fetch_error_naming_the_url(tmp_path, monkeypatch):
    def boom(url, **kwargs):
        raise RuntimeError("browser crashed")

    monkeypatch.setattr("scheme_assistant.ingest.fetch._http_get", _static(SHELL))
    monkeypatch.setattr("scheme_assistant.ingest.fetch._render_html", boom)
    with pytest.raises(FetchError, match="example.gov.in/broken"):
        fetch_document("https://example.gov.in/broken", cache_dir=tmp_path)


def test_rendered_document_is_cached_and_not_re_rendered(tmp_path, monkeypatch):
    rendered = []
    monkeypatch.setattr("scheme_assistant.ingest.fetch._http_get", _static(SHELL))
    monkeypatch.setattr(
        "scheme_assistant.ingest.fetch._render_html",
        lambda url, **kw: rendered.append(url) or RENDERED,
    )
    fetch_document("https://example.gov.in/cached-spa", cache_dir=tmp_path)
    again = fetch_document("https://example.gov.in/cached-spa", cache_dir=tmp_path)
    assert len(rendered) == 1
    assert again.rendered is True


def test_legacy_cache_entry_without_rendered_field_still_loads(tmp_path, monkeypatch):
    """Cache files written before the rendered flag existed must not break."""
    import json

    from scheme_assistant.ingest.fetch import _cache_path

    url = "https://example.gov.in/legacy"
    path = _cache_path(url, tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"url": url, "text": "old cached text", "sha256": "0" * 64}),
        encoding="utf-8",
    )
    doc = fetch_document(url, cache_dir=tmp_path, render=False)
    assert doc.text == "old cached text"
    assert doc.rendered is False


def test_tls_verification_uses_the_os_trust_store_and_stays_enabled():
    """Several .gov.in hosts serve chains certifi rejects.

    The fix must be the OS trust store, never verify=False, which would
    accept any certificate presented.
    """
    import ssl

    from scheme_assistant.ingest.fetch import _ssl_context

    ctx = _ssl_context()
    assert isinstance(ctx, ssl.SSLContext)
    assert ctx.verify_mode is ssl.CERT_REQUIRED
    assert ctx.check_hostname is True


def test_ssl_context_is_reused():
    from scheme_assistant.ingest.fetch import _ssl_context

    assert _ssl_context() is _ssl_context()
