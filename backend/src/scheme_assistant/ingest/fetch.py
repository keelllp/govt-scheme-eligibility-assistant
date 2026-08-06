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
from pathlib import Path

import httpx
from pydantic import BaseModel
from selectolax.parser import HTMLParser

DEFAULT_CACHE_DIR = Path(__file__).resolve().parents[3] / "data" / "cache"

_USER_AGENT = "scheme-assistant/0.1 (educational project)"


class FetchError(RuntimeError):
    pass


class Document(BaseModel):
    url: str
    text: str
    sha256: str


def _http_get(url: str, **kwargs):
    return httpx.get(
        url,
        follow_redirects=True,
        timeout=30.0,
        headers={"User-Agent": _USER_AGENT},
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


def fetch_document(url: str, cache_dir: Path | None = None, refresh: bool = False) -> Document:
    cache_dir = cache_dir or DEFAULT_CACHE_DIR
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = _cache_path(url, cache_dir)

    if path.exists() and not refresh:
        return Document.model_validate(json.loads(path.read_text(encoding="utf-8")))

    try:
        response = _http_get(url)
    # Broad on purpose: DNS failures, timeouts and TLS errors all surface
    # as one FetchError naming the url. Government portals fail in varied ways.
    except Exception as exc:
        raise FetchError(f"could not fetch {url}: {exc}") from exc

    if response.status_code != 200:
        raise FetchError(f"could not fetch {url}: HTTP {response.status_code}")

    text = html_to_text(response.text)
    document = Document(
        url=url,
        text=text,
        sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
    )
    path.write_text(document.model_dump_json(indent=2), encoding="utf-8")
    return document
