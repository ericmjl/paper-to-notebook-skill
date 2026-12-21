"""Tests for the Zotero local-library ingest helper.

A small fake of Zotero's local API (http://127.0.0.1:23119/api/) runs in a
thread, so these tests need neither Zotero nor the network.
"""

from __future__ import annotations

import json
import socket
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import zotero_fetch  # noqa: E402
from zotero_fetch import ZoteroError, fetch, main, search  # noqa: E402

PDF_BYTES = b"%PDF-1.7\n% fake paper\n%%EOF\n"
UMAP_DOI = "10.48550/arXiv.1802.03426"
PRIVATE = "SECRET-INSIGHT"


def item(key, data, *, pdf=None, year=None, summary=None):
    out = {"key": key, "data": {"key": key, **data}, "meta": {}, "links": {}}
    if year:
        out["meta"]["parsedDate"] = year
    if summary:
        out["meta"]["creatorSummary"] = summary
    if pdf:
        out["links"]["attachment"] = {
            "href": f"http://127.0.0.1:23119/api/users/0/items/{pdf}",
            "type": "application/json",
            "attachmentType": "application/pdf",
        }
    return out


def build_library(tmp_path: Path) -> dict:
    folder = tmp_path / "Zotero" / "storage" / "PDFA2345"
    folder.mkdir(parents=True)
    pdf = folder / "McInnes 2018 100% UMAP.pdf"
    pdf.write_bytes(PDF_BYTES)
    items = {
        "UMAP2345": item(
            "UMAP2345",
            {
                "itemType": "preprint",
                "title": "UMAP: Uniform Manifold Approximation and Projection for Dimension Reduction",
                "creators": [
                    {"creatorType": "author", "firstName": "Leland", "lastName": "McInnes"},
                    {"creatorType": "author", "firstName": "John", "lastName": "Healy"},
                    {"creatorType": "author", "firstName": "James", "lastName": "Melville"},
                ],
                "date": "2018-02-09",
                "DOI": UMAP_DOI,
                "url": "http://arxiv.org/abs/1802.03426",
                "repository": "arXiv",
                "tags": [{"tag": f"{PRIVATE}-tag"}],
                "collections": ["CLLX2345"],
                "relations": {"dc:relation": "http://zotero.org/users/1/items/PRIV2345"},
            },
            pdf="PDFA2345",
            year="2018-02-09",
            summary="McInnes et al.",
        ),
        "NEAR2345": item(
            "NEAR2345",
            {"itemType": "journalArticle", "title": "A manifold paper whose DOI shares a prefix",
             "DOI": UMAP_DOI + "9"},
            year="2019",
        ),
        "GXNE2345": item(
            "GXNE2345",
            {"itemType": "journalArticle", "title": "File lives on another computer"},
            pdf="GNPD2345",
            year="2017",
        ),
        "NXTE2345": item("NXTE2345", {"itemType": "note", "note": f"<p>{PRIVATE}</p>"}),
        "PDFA2345": item("PDFA2345", {"itemType": "attachment", "contentType": "application/pdf"}),
    }
    return {
        "items": items,
        "top": ["UMAP2345", "NEAR2345", "GXNE2345", "NXTE2345"],
        "files": {
            "PDFA2345": pdf.as_uri(),
            "GNPD2345": (folder.parent / "GNPD2345" / "missing.pdf").as_uri(),
        },
        "fulltext": {"PDFA2345": {"content": "UMAP full text.", "indexedPages": 63, "totalPages": 63}},
        "pdf_path": pdf,
    }


class FakeZotero(BaseHTTPRequestHandler):
    library: dict = {}  # noqa: RUF012
    enabled = True
    requests: list[str] = []  # noqa: RUF012

    def log_message(self, *args):  # keep pytest output quiet
        pass

    def send(self, status, body, content_type="application/json"):
        payload = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):  # noqa: N802
        type(self).requests.append(self.path)
        url = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(url.query)
        lib = type(self).library
        if not type(self).enabled:
            return self.send(403, "Local API is not enabled", "text/plain")
        if url.path == "/api/":
            return self.send(200, "Nothing to see here.", "text/plain")
        if url.path == "/api/users/0/items/top":
            return self.send(200, json.dumps(self._search(lib, params)))
        parts = url.path.split("/")[5:]  # after /api/users/0/items/
        key, rest = parts[0], "/".join(parts[1:])
        if rest == "" and key in lib["items"]:
            return self.send(200, json.dumps(lib["items"][key]))
        if rest == "file/view/url" and key in lib["files"]:
            return self.send(200, lib["files"][key], "text/plain")
        if rest == "fulltext" and key in lib["fulltext"]:
            return self.send(200, json.dumps(lib["fulltext"][key]))
        return self.send(404, "Not found", "text/plain")

    @staticmethod
    def _search(lib, params):
        q = params.get("q", [""])[0].lower()
        mode = params.get("qmode", ["titleCreatorYear"])[0]
        hits = []
        for key in lib["top"]:
            data = lib["items"][key]["data"]
            if mode == "titleCreatorYear":
                names = [c.get("lastName", "") for c in data.get("creators", [])]
                hay = " ".join([data.get("title", ""), data.get("date", ""), *names]).lower()
            else:
                hay = json.dumps(data).lower()
            if all(word in hay for word in q.split()):
                hits.append(lib["items"][key])
        return hits


@pytest.fixture
def zotero(tmp_path, monkeypatch):
    library = build_library(tmp_path)
    FakeZotero.library = library
    FakeZotero.enabled = True
    FakeZotero.requests = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeZotero)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    monkeypatch.setattr(zotero_fetch, "DEFAULT_BASE_URL", base)
    yield base, library
    server.shutdown()
    server.server_close()


def test_cli_search_lists_papers_with_a_pdf_flag(zotero, capsys) -> None:
    assert main(["search", "uniform manifold"]) == 0
    out = capsys.readouterr().out
    assert "UMAP2345  2018  pdf" in out
    assert "McInnes et al." in out
    assert "NEAR2345" not in out


def test_search_skips_notes(zotero) -> None:
    base, _ = zotero
    assert [i["key"] for i in search(base, PRIVATE.lower())] == []


def test_doi_link_search_keeps_exact_matches_only(zotero) -> None:
    base, _ = zotero
    keys = [i["key"] for i in search(base, f"https://doi.org/{UMAP_DOI.upper()}")]
    assert keys == ["UMAP2345"]


def test_fetch_copies_pdf_and_writes_metadata(zotero, tmp_path) -> None:
    base, library = zotero
    out = tmp_path / "work"
    record = fetch(base, "UMAP2345", out)

    assert (out / "paper.pdf").read_bytes() == PDF_BYTES
    assert record == {
        "item_key": "UMAP2345",
        "title": "UMAP: Uniform Manifold Approximation and Projection for Dimension Reduction",
        "authors": ["Leland McInnes", "John Healy", "James Melville"],
        "year": "2018",
        "venue": "arXiv",
        "volume": None,
        "issue": None,
        "pages": None,
        "doi": UMAP_DOI.lower(),
        "url": "http://arxiv.org/abs/1802.03426",
        "link": f"https://doi.org/{UMAP_DOI.lower()}",
        "paper_txt_complete": True,
    }
    assert (out / "paper.txt").read_text(encoding="utf-8") == "UMAP full text."
    assert json.loads((out / "zotero_metadata.json").read_text(encoding="utf-8")) == record
    # The source PDF in Zotero storage is untouched.
    assert library["pdf_path"].read_bytes() == PDF_BYTES


def test_partial_text_index_is_flagged(zotero, tmp_path) -> None:
    base, library = zotero
    library["fulltext"]["PDFA2345"] = {"content": "First pages.", "indexedPages": 100, "totalPages": 250}
    assert fetch(base, "UMAP2345", tmp_path / "long")["paper_txt_complete"] is False


def test_outputs_hold_no_private_data_and_notes_are_never_requested(zotero, tmp_path) -> None:
    base, library = zotero
    out = tmp_path / "work"
    fetch(base, "UMAP2345", out)
    saved = (out / "zotero_metadata.json").read_text(encoding="utf-8")
    for private in (PRIVATE, "CLLX2345", "PRIV2345", str(library["pdf_path"].parent)):
        assert private not in saved
    assert sorted(p.name for p in out.iterdir()) == ["paper.pdf", "paper.txt", "zotero_metadata.json"]
    assert not any("/children" in r or "NXTE2345" in r for r in FakeZotero.requests)


def test_cli_fetch_reports_files(zotero, tmp_path, capsys) -> None:
    assert main(["fetch", "UMAP2345", "--out", str(tmp_path / "cli")]) == 0
    printed = capsys.readouterr().out
    assert "UMAP: Uniform Manifold" in printed
    assert "paper.pdf" in printed
    assert "Zotero index, complete" in printed


@pytest.mark.parametrize(
    ("key", "message"),
    [
        ("umap paper", "not a Zotero item key"),
        ("ZZZZ2345", "No item with key"),
        ("NXTE2345", "not a paper"),
        ("PDFA2345", "not a paper"),
        ("NEAR2345", "no PDF attached"),
        ("GXNE2345", "not on this computer"),
    ],
)
def test_fetch_errors_say_what_to_do(zotero, tmp_path, key, message) -> None:
    base, _ = zotero
    with pytest.raises(ZoteroError, match=message):
        fetch(base, key, tmp_path / "x")
    assert not (tmp_path / "x").exists()


def test_disabled_local_api_says_how_to_turn_it_on(zotero, capsys) -> None:
    FakeZotero.enabled = False
    assert main(["search", "umap"]) == 1
    assert "Settings → Advanced" in capsys.readouterr().out


def test_zotero_not_running(monkeypatch, capsys) -> None:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    monkeypatch.setattr(zotero_fetch, "DEFAULT_BASE_URL", f"http://127.0.0.1:{port}")
    assert main(["search", "umap"]) == 1
    assert "Open the Zotero desktop app" in capsys.readouterr().out


def test_file_url_with_spaces_and_percent_is_decoded(zotero) -> None:
    base, library = zotero
    assert zotero_fetch.local_path(base, "PDFA2345") == library["pdf_path"]
