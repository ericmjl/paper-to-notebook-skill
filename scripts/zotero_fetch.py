# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Find a paper in the user's local Zotero library and copy out its PDF.

The script talks to the local API of the Zotero desktop app (Zotero 7 or
later) at http://127.0.0.1:23119. Zotero must be running on the same computer,
with Settings → Advanced → "Allow other applications on this computer to
communicate with Zotero" turned on. The script only reads. It never changes
the library, and it never changes the files in Zotero's storage folder.

Subcommands:
1. search - List matching papers: key, year, whether a PDF is attached, first
   author, and title. A DOI query keeps only papers whose DOI matches exactly.
2. fetch  - Take an item key from `search` and write these files to --out:
     paper.pdf             a copy of the paper's PDF
     zotero_metadata.json  title, authors, year, venue, DOI, link
     paper.txt             Zotero's own full-text index of the PDF, if it has one

Privacy: the outputs hold bibliographic fields and the paper itself, nothing
else. The script never asks Zotero for notes or annotations, and it drops any
stand-alone note that a search returns. Tags, collections, and local file
paths are dropped too. A notebook built from these outputs can be shared
without exposing the user's research notes.

Usage:
    uv run scripts/zotero_fetch.py search "mcinnes umap"
    uv run scripts/zotero_fetch.py search 10.48550/arXiv.1802.03426
    uv run scripts/zotero_fetch.py fetch ABCD2345 --out work/umap
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from urllib.request import url2pathname

DEFAULT_BASE_URL = "http://127.0.0.1:23119"
PREFIX = "/api/users/0"

# Zotero object keys are eight characters from this alphabet.
KEY_RE = re.compile(r"^[23456789ABCDEFGHIJKLMNPQRSTUVWXYZ]{8}$")
DOI_RE = re.compile(r"\b(10\.\d{4,9}/\S+)", re.IGNORECASE)
# Item types that are not a paper with metadata of its own.
NOT_PAPERS = {"note", "annotation", "attachment"}
VENUE_FIELDS = ("publicationTitle", "proceedingsTitle", "repository")

ENABLE_HINT = (
    'In Zotero, open Settings → Advanced and turn on "Allow other applications '
    'on this computer to communicate with Zotero".'
)


class ZoteroError(Exception):
    """A problem that the user can fix. The message says how."""


def api_get(base_url: str, path: str, params: dict | None = None):
    """GET a local API path.

    :param base_url: Zotero's local server, for example ``http://127.0.0.1:23119``
    :param path: API path, starting with ``/api/``
    :param params: query parameters
    :return: ``(status, body bytes)``; HTTP errors come back as a status
    :raises ZoteroError: when Zotero can't be reached or the local API is off
    """
    url = base_url.rstrip("/") + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"Zotero-API-Version": "3"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as err:
        body = err.read() or b""
        if err.code == 403 and b"not enabled" in body.lower():
            raise ZoteroError(f"Zotero's local API is turned off. {ENABLE_HINT}") from None
        return err.code, body
    except (urllib.error.URLError, ConnectionError, TimeoutError) as err:
        raise ZoteroError(
            f"Could not reach Zotero at {base_url} ({getattr(err, 'reason', err)}). "
            "Open the Zotero desktop app (version 7 or later) on this computer. "
            f"{ENABLE_HINT}"
        ) from None


def api_json(base_url: str, path: str, params: dict | None = None):
    """GET a local API path and decode the JSON body.

    :return: the decoded JSON, or None for a 404
    :raises ZoteroError: for any other status that is not 200
    """
    status, body = api_get(base_url, path, params)
    if status == 404:
        return None
    if status != 200:
        raise ZoteroError(f"Zotero returned HTTP {status} for {path}: {body[:200]!r}")
    return json.loads(body.decode("utf-8"))


def check_api(base_url: str) -> None:
    """Fail early, with a fix, when the local API can't be used."""
    status, body = api_get(base_url, "/api/")
    if status != 200:
        raise ZoteroError(f"Zotero's local API answered HTTP {status}: {body[:200]!r}")


def find_doi(text: str) -> str | None:
    """The first DOI in ``text``, lowercased, or None."""
    match = DOI_RE.search(text or "")
    return match.group(1).rstrip(".,;)").lower() if match else None


def authors(data: dict) -> list[str]:
    """Author names, in order, for one-field or two-field names."""
    names = []
    for creator in data.get("creators") or []:
        if creator.get("creatorType") != "author":
            continue
        name = creator.get("name") or " ".join(
            p for p in (creator.get("firstName"), creator.get("lastName")) if p
        )
        if name.strip():
            names.append(name.strip())
    return names


def pdf_key(item: dict) -> str | None:
    """Key of the paper's best attachment when that attachment is a PDF.

    Zotero lists a PDF first whenever the paper has one.
    """
    best = (item.get("links") or {}).get("attachment") or {}
    if best.get("attachmentType") != "application/pdf" or not best.get("href"):
        return None
    return best["href"].rstrip("/").rsplit("/", 1)[-1]


def summary_row(item: dict) -> dict:
    """One search-result row.

    :param item: item JSON from the local API
    :return: dict with ``key``, ``year``, ``first_author``, ``title``, ``doi``,
        and ``pdf`` (True when a PDF is attached)
    """
    data = item.get("data") or {}
    return {
        "key": item.get("key"),
        "year": ((item.get("meta") or {}).get("parsedDate") or "")[:4] or None,
        "first_author": (item.get("meta") or {}).get("creatorSummary") or "",
        "title": data.get("title") or "(untitled)",
        "doi": find_doi(data.get("DOI") or ""),
        "pdf": pdf_key(item) is not None,
    }


def metadata(item: dict) -> dict:
    """Bibliographic fields only. Tags, collections, relations, and notes stay out.

    :param item: item JSON from the local API
    :return: the fields written to ``zotero_metadata.json``
    """
    data = item.get("data") or {}
    doi = find_doi(data.get("DOI") or "")
    return {
        "item_key": item.get("key"),
        "title": data.get("title"),
        "authors": authors(data),
        "year": ((item.get("meta") or {}).get("parsedDate") or "")[:4] or None,
        "venue": next((data[f] for f in VENUE_FIELDS if data.get(f)), None),
        "volume": data.get("volume") or None,
        "issue": data.get("issue") or None,
        "pages": data.get("pages") or None,
        "doi": doi,
        "url": data.get("url") or None,
        "link": f"https://doi.org/{doi}" if doi else data.get("url") or None,
    }


def search(base_url: str, query: str, *, limit: int = 20) -> list[dict]:
    """Papers that match the query in Zotero's quick search.

    Words are matched against title, creators, and year. A DOI query (bare or
    as a ``https://doi.org/…`` link) searches all fields for the bare DOI and
    keeps only exact matches.

    :param base_url: Zotero's local server
    :param query: words or a DOI
    :param limit: maximum number of papers to return
    :return: item JSON for each match
    """
    doi = find_doi(query)
    params = {"q": doi, "qmode": "fields"} if doi else {"q": query, "qmode": "titleCreatorYear"}
    found = api_json(base_url, f"{PREFIX}/items/top", params) or []
    papers = [i for i in found if (i.get("data") or {}).get("itemType") not in NOT_PAPERS]
    if doi:
        papers = [i for i in papers if find_doi((i.get("data") or {}).get("DOI") or "") == doi]
    return papers[:limit]


def local_path(base_url: str, attachment_key: str) -> Path:
    """Where the attachment's file lives on this computer (it may not exist)."""
    status, body = api_get(base_url, f"{PREFIX}/items/{attachment_key}/file/view/url")
    url = body.decode("utf-8").strip() if status == 200 else ""
    if not url.startswith("file:"):
        raise ZoteroError(f"Zotero did not report a file location for attachment {attachment_key}.")
    parsed = urllib.parse.urlparse(url)
    raw = parsed.path if not parsed.netloc else f"//{parsed.netloc}{parsed.path}"
    return Path(url2pathname(raw))  # url2pathname also percent-decodes


def save_fulltext(base_url: str, attachment_key: str, out_dir: Path) -> bool | None:
    """Write Zotero's full-text index of the PDF to ``paper.txt``.

    :return: True when Zotero indexed every page, False when it indexed only
        some, None when it has no index (no ``paper.txt`` is written)
    """
    text = api_json(base_url, f"{PREFIX}/items/{attachment_key}/fulltext")
    if not text or not (text.get("content") or "").strip():
        return None
    (out_dir / "paper.txt").write_text(text["content"], encoding="utf-8")
    indexed, total = text.get("indexedPages"), text.get("totalPages")
    return bool(total) and indexed is not None and indexed >= total


def fetch(base_url: str, key: str, out_dir: Path) -> dict:
    """Copy one paper's PDF and metadata into ``out_dir``.

    :param base_url: Zotero's local server
    :param key: the paper's item key, from :func:`search`
    :param out_dir: output directory, created when missing
    :return: the metadata that was written to ``zotero_metadata.json``
    :raises ZoteroError: when the key is wrong or there is no usable PDF
    """
    key = key.strip()
    if not KEY_RE.match(key):
        raise ZoteroError(f"{key!r} is not a Zotero item key. Run `search` and pass a key.")
    item = api_json(base_url, f"{PREFIX}/items/{key}")
    if item is None:
        raise ZoteroError(f"No item with key {key} in this library.")
    item_type = (item.get("data") or {}).get("itemType")
    if item_type in NOT_PAPERS:
        raise ZoteroError(
            f"{key} is a Zotero {item_type}, not a paper. Pass the key of the paper itself."
        )
    attachment_key = pdf_key(item)
    if attachment_key is None:
        raise ZoteroError(
            f"Item {key} has no PDF attached. Attach the PDF in Zotero, "
            "or give the skill the PDF directly."
        )
    source = local_path(base_url, attachment_key)
    if not source.is_file():
        raise ZoteroError(
            f"Zotero lists a PDF for item {key}, but the file is not on this computer. "
            "Open the item in Zotero to download it, or give the skill the PDF directly."
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / "paper.pdf"
    shutil.copyfile(source, target)
    if target.read_bytes()[:5] != b"%PDF-":
        raise ZoteroError(f"The attachment for item {key} is not a valid PDF.")

    record = metadata(item)
    record["paper_txt_complete"] = save_fulltext(base_url, attachment_key, out_dir)
    (out_dir / "zotero_metadata.json").write_text(
        json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return record


def cmd_search(args: argparse.Namespace) -> int:
    papers = search(args.base_url, args.query)
    if not papers:
        print(f"No papers match {args.query!r}.")
    for row in map(summary_row, papers):
        title = row["title"] if len(row["title"]) <= 80 else row["title"][:77] + "..."
        print(
            f"{row['key']}  {row['year'] or '----'}  {'pdf' if row['pdf'] else '-  '}  "
            f"{row['first_author'][:24]:<24}  {title}"
        )
    return 0


def cmd_fetch(args: argparse.Namespace) -> int:
    record = fetch(args.base_url, args.key, args.out)
    print(f"{record['title']} ({record['year'] or 'n.d.'})")
    print(f"  link:     {record['link'] or 'none found'}")
    print(f"  file:     {args.out / 'paper.pdf'}")
    print(f"  metadata: {args.out / 'zotero_metadata.json'}")
    coverage = {True: "complete", False: "PARTIAL", None: None}[record["paper_txt_complete"]]
    if coverage:
        print(f"  text:     {args.out / 'paper.txt'} (Zotero index, {coverage})")
    else:
        print("  text:     none (Zotero has not indexed this PDF)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.set_defaults(base_url=DEFAULT_BASE_URL)
    subparsers = parser.add_subparsers(dest="subcommand", required=True)

    p_search = subparsers.add_parser("search", help="List papers that match words or a DOI")
    p_search.add_argument("query", help="Title words, author and year, or a DOI")
    p_search.set_defaults(func=cmd_search)

    p_fetch = subparsers.add_parser("fetch", help="Copy one paper's PDF and metadata")
    p_fetch.add_argument("key", help="Item key from `search`")
    p_fetch.add_argument("--out", required=True, type=Path, help="Output directory")
    p_fetch.set_defaults(func=cmd_fetch)

    args = parser.parse_args(argv)
    try:
        check_api(args.base_url)
        return args.func(args)
    except ZoteroError as err:
        print(f"FAIL: {err}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
