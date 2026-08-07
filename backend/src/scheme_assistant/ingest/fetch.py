"""Fetching and caching official scheme documents.

Caching keeps extraction reproducible: the grounding check in
grounding.py compares quotes against exactly the bytes the extractor saw,
and a portal that goes offline later does not invalidate earlier work.
Plan 1's verification hit exactly that failure when nsap.nic.in was
unreachable.
"""

import hashlib
import json
import re
import ssl
from functools import lru_cache
from pathlib import Path

import httpx
import truststore
from pydantic import BaseModel
from selectolax.parser import HTMLParser

DEFAULT_CACHE_DIR = Path(__file__).resolve().parents[3] / "data" / "cache"

_USER_AGENT = "scheme-assistant/0.1 (educational project)"

# Below this, a page is assumed to be a JavaScript shell rather than content.
# myScheme's empty shell yields ~644 characters; a real scheme page yields
# several thousand. Re-rendering a genuinely short page costs time, not
# correctness.
MIN_TEXT_CHARS = 1000


class FetchError(RuntimeError):
    pass


class Document(BaseModel):
    url: str
    text: str
    sha256: str
    # Defaulted so cache files written before rendering existed still load.
    rendered: bool = False


def _render_html(url: str) -> str:
    from scheme_assistant.ingest.render import render_html

    return render_html(url)


@lru_cache(maxsize=1)
def _ssl_context() -> ssl.SSLContext:
    """Verify TLS against the OS trust store rather than certifi's bundle.

    Several .gov.in and .nic.in hosts serve incomplete certificate chains
    that certifi rejects: nha.gov.in, mudra.org.in and scholarships.gov.in
    all failed with CERTIFICATE_VERIFY_FAILED and all succeed against the
    system store. This keeps verification ON - the alternative of passing
    verify=False would accept any certificate at all.
    """
    return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


def _http_get(url: str, **kwargs):
    return httpx.get(
        url,
        follow_redirects=True,
        timeout=30.0,
        headers={"User-Agent": _USER_AGENT},
        verify=_ssl_context(),
        **kwargs,
    )


def html_to_text(html: str) -> str:
    tree = HTMLParser(html)
    for tag in tree.css("script, style, noscript"):
        tag.decompose()
    body = tree.body if tree.body is not None else tree.root
    text = body.text(separator=" ") if body is not None else ""
    return re.sub(r"\s+", " ", text).strip()


def _cache_path(url: str, cache_dir: Path) -> Path:
    key = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
    return cache_dir / f"{key}.json"


def fetch_document(
    url: str,
    cache_dir: Path | None = None,
    refresh: bool = False,
    render: bool | None = None,
) -> Document:
    """Fetch a document, rendering JavaScript only when it is needed.

    render=None (the default) fetches statically and falls back to a
    headless browser when the result is too short to be real content.
    render=True skips the static attempt; render=False never renders.
    """
    cache_dir = cache_dir or DEFAULT_CACHE_DIR
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = _cache_path(url, cache_dir)

    if path.exists() and not refresh:
        return Document.model_validate(json.loads(path.read_text(encoding="utf-8")))

    text = ""
    was_rendered = False

    if render is not True:
        try:
            response = _http_get(url)
        # Broad on purpose: DNS failures, timeouts and TLS errors all surface
        # as one FetchError naming the url. Government portals fail in varied ways.
        except Exception as exc:
            raise FetchError(f"could not fetch {url}: {exc}") from exc

        if response.status_code != 200:
            raise FetchError(f"could not fetch {url}: HTTP {response.status_code}")

        text = html_to_text(response.text)

    needs_render = render is True or (render is None and len(text) < MIN_TEXT_CHARS)
    if needs_render:
        try:
            text = html_to_text(_render_html(url))
        except Exception as exc:
            raise FetchError(f"could not render {url}: {exc}") from exc
        was_rendered = True

    document = Document(
        url=url,
        text=text,
        sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        rendered=was_rendered,
    )
    path.write_text(document.model_dump_json(indent=2), encoding="utf-8")
    return document
