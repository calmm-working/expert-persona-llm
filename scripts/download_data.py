"""Download real public source data for configured experts into `data/raw/<expert_id>/`.

Usage:
    uv run python scripts/download_data.py --expert all
    uv run python scripts/download_data.py --expert chip_huyen
    uv run python scripts/download_data.py --expert warren_buffett --delay 1.0
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
import time
from collections import Counter
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.parse import quote, urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

USER_AGENT = "expert-persona-llm-educational/0.1 (+https://github.com/local/expert-persona-llm)"
CHIP_HUYEN_INDEX = "https://huyenchip.com/blog/"
WARREN_BUFFETT_INDEX = "https://www.berkshirehathaway.com/letters/letters.html"

_CHIP_POST_RE = re.compile(r"^/(\d{4})/(\d{2})/(\d{2})/([^/]+)\.html$")
_YEAR_RE = re.compile(r"^\d{4}$")
_SLUG_CLEAN_RE = re.compile(r"[^a-z0-9-]+")

# Non-technical / personal / short announcement slugs excluded per docs/DATA_SPEC.md section 1.1.
_CHIP_EXCLUDED_SLUGS: frozenset[str] = frozenset(
    {
        "personal-growth",
        "books-for-every-engineer",
        "tech-workers-19k-compensation-details",
        "books-that-shaped-my-decade",
        "glassdoor-interview-reviews-tech-hiring-cultures",
        "silicon-valley-misogyny",
        "building-meaningful-relationships",
        "confession",
    }
)


_GH_BLOB = "https://github.com/chiphuyen"
_GH_RAW = "https://raw.githubusercontent.com/chiphuyen"

# Curated public technical Markdown documents from Chip Huyen's official GitHub repos.
_CHIP_GITHUB_DOCS: tuple[dict[str, object], ...] = (
    {
        "doc_id": "ch_2025_aie-book-chapter-summaries",
        "title": "AI Engineering (2025) — Chapter Summaries",
        "source_url": f"{_GH_BLOB}/aie-book/blob/main/chapter-summaries.md",
        "raw_url": f"{_GH_RAW}/aie-book/main/chapter-summaries.md",
        "year": 2025,
    },
    {
        "doc_id": "ch_2025_aie-book-prompt-examples",
        "title": "AI Engineering (2025) — Prompt Examples",
        "source_url": f"{_GH_BLOB}/aie-book/blob/main/prompt-examples.md",
        "raw_url": f"{_GH_RAW}/aie-book/main/prompt-examples.md",
        "year": 2025,
    },
    {
        "doc_id": "ch_2025_aie-book-resources",
        "title": "AI Engineering (2025) — Resources",
        "source_url": f"{_GH_BLOB}/aie-book/blob/main/resources.md",
        "raw_url": f"{_GH_RAW}/aie-book/main/resources.md",
        "year": 2025,
    },
    {
        "doc_id": "ch_2025_aie-book-toc",
        "title": "AI Engineering (2025) — Table of Contents",
        "source_url": f"{_GH_BLOB}/aie-book/blob/main/ToC.md",
        "raw_url": f"{_GH_RAW}/aie-book/main/ToC.md",
        "year": 2025,
    },
    {
        "doc_id": "ch_2022_dmls-book-summary",
        "title": "Designing Machine Learning Systems (2022) — Summary",
        "source_url": f"{_GH_BLOB}/dmls-book/blob/main/summary.md",
        "raw_url": f"{_GH_RAW}/dmls-book/main/summary.md",
        "year": 2022,
    },
    {
        "doc_id": "ch_2022_dmls-book-resources",
        "title": "Designing Machine Learning Systems (2022) — Resources",
        "source_url": f"{_GH_BLOB}/dmls-book/blob/main/resources.md",
        "raw_url": f"{_GH_RAW}/dmls-book/main/resources.md",
        "year": 2022,
    },
    {
        "doc_id": "ch_2022_dmls-book-basic-ml-review",
        "title": "Designing Machine Learning Systems (2022) — Basic ML Review",
        "source_url": f"{_GH_BLOB}/dmls-book/blob/main/basic-ml-review.md",
        "raw_url": f"{_GH_RAW}/dmls-book/main/basic-ml-review.md",
        "year": 2022,
    },
    {
        "doc_id": "ch_2022_dmls-book-mlops-tools",
        "title": "Designing Machine Learning Systems (2022) — MLOps Tools",
        "source_url": f"{_GH_BLOB}/dmls-book/blob/main/mlops-tools.md",
        "raw_url": f"{_GH_RAW}/dmls-book/main/mlops-tools.md",
        "year": 2022,
    },
    {
        "doc_id": "ch_2020_mlsd-design-an-ml-system",
        "title": "Machine Learning Systems Design — Design a Machine Learning System",
        "source_url": (
            f"{_GH_BLOB}/machine-learning-systems-design/blob/master/"
            "content/design-a-machine-learning-system.md"
        ),
        "raw_url": (
            f"{_GH_RAW}/machine-learning-systems-design/master/"
            "content/design-a-machine-learning-system.md"
        ),
        "year": 2020,
    },
    {
        "doc_id": "ch_2020_mlsd-research-vs-production",
        "title": "Machine Learning Systems Design — Research vs. Production",
        "source_url": (
            f"{_GH_BLOB}/machine-learning-systems-design/blob/master/"
            "content/research-vs-production.md"
        ),
        "raw_url": (
            f"{_GH_RAW}/machine-learning-systems-design/master/content/research-vs-production.md"
        ),
        "year": 2020,
    },
    {
        "doc_id": "ch_2020_mlsd-case-studies",
        "title": "Machine Learning Systems Design — Case Studies",
        "source_url": (
            f"{_GH_BLOB}/machine-learning-systems-design/blob/master/content/case-studies.md"
        ),
        "raw_url": f"{_GH_RAW}/machine-learning-systems-design/master/content/case-studies.md",
        "year": 2020,
    },
    {
        "doc_id": "ch_2020_mlsd-exercises",
        "title": "Machine Learning Systems Design — Exercises",
        "source_url": (
            f"{_GH_BLOB}/machine-learning-systems-design/blob/master/content/exercises.md"
        ),
        "raw_url": f"{_GH_RAW}/machine-learning-systems-design/master/content/exercises.md",
        "year": 2020,
    },
)


def _check_robots(client: httpx.Client, base_url: str, target_url: str) -> bool:
    """Return True if robots.txt allows fetching `target_url` (or if robots.txt is absent)."""
    parsed = urlparse(base_url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    rp = RobotFileParser()
    try:
        resp = client.get(robots_url)
        if resp.status_code == 200:
            rp.parse(resp.text.splitlines())
            return rp.can_fetch(USER_AGENT, target_url)
    except httpx.HTTPError as exc:
        logger.warning("Could not fetch %s (%s); proceeding cautiously.", robots_url, exc)
    return True


def _sha256_bytes(data: bytes) -> str:
    """Compute SHA-256 hex digest of raw bytes."""
    return hashlib.sha256(data).hexdigest()


def _sanitize_slug(raw_slug: str) -> str:
    """Normalize a slug to `[a-z0-9-]` per DATA_SPEC section 2.2."""
    slug = _SLUG_CLEAN_RE.sub("-", raw_slug.lower()).strip("-")
    return re.sub(r"-{2,}", "-", slug)


def _download_file(
    client: httpx.Client,
    url: str,
    dest: Path,
    delay: float,
    force: bool,
) -> tuple[bytes, bool]:
    """Download `url` to `dest` (skipping if cached unless `force=True`)."""
    if dest.exists() and not force:
        return dest.read_bytes(), False

    time.sleep(delay)
    resp = client.get(url)
    resp.raise_for_status()
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(resp.content)
    return resp.content, True


def download_chip_huyen(
    client: httpx.Client,
    data_dir: Path,
    delay: float = 1.0,
    force: bool = False,
) -> list[dict[str, object]]:
    """Download Chip Huyen's technical ML/AI blog posts from huyenchip.com/blog/."""
    if not _check_robots(client, CHIP_HUYEN_INDEX, CHIP_HUYEN_INDEX):
        raise RuntimeError(f"Blocked by robots.txt: {CHIP_HUYEN_INDEX}")

    resp = client.get(CHIP_HUYEN_INDEX)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    raw_dir = data_dir / "raw" / "chip_huyen"
    files_dir = raw_dir / "files"
    files_dir.mkdir(parents=True, exist_ok=True)

    seen_urls: set[str] = set()
    entries: list[dict[str, object]] = []

    for link in soup.find_all("a"):
        href = (link.get("href") or "").strip()
        match = _CHIP_POST_RE.match(href)
        if not match:
            continue

        year_s, month_s, day_s, raw_slug = match.groups()
        slug = _sanitize_slug(raw_slug)
        if slug in _CHIP_EXCLUDED_SLUGS:
            continue

        source_url = urljoin(CHIP_HUYEN_INDEX, href)
        if source_url in seen_urls:
            continue
        seen_urls.add(source_url)

        if not _check_robots(client, CHIP_HUYEN_INDEX, source_url):
            logger.warning("Skipping %s (disallowed by robots.txt)", source_url)
            continue

        doc_id = f"ch_{year_s}_{slug}"
        local_rel = f"files/{doc_id}.html"
        dest = raw_dir / local_rel
        title = link.get_text(" ", strip=True) or slug
        pub_date = date(int(year_s), int(month_s), int(day_s)).isoformat()

        content, fetched = _download_file(client, source_url, dest, delay=delay, force=force)
        logger.info("%s %s", "Downloaded" if fetched else "Cached", doc_id)

        entries.append(
            {
                "doc_id": doc_id,
                "expert_id": "chip_huyen",
                "title": title,
                "source_url": source_url,
                "local_path": local_rel,
                "format": "html",
                "published_date": pub_date,
                "year": int(year_s),
                "downloaded_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                "sha256": _sha256_bytes(content),
            }
        )

    for spec in _CHIP_GITHUB_DOCS:
        doc_id = str(spec["doc_id"])
        local_rel = f"files/{doc_id}.md"
        dest = raw_dir / local_rel
        content, fetched = _download_file(
            client, str(spec["raw_url"]), dest, delay=delay, force=force
        )
        logger.info("%s %s (markdown)", "Downloaded" if fetched else "Cached", doc_id)
        entries.append(
            {
                "doc_id": doc_id,
                "expert_id": "chip_huyen",
                "title": str(spec["title"]),
                "source_url": str(spec["source_url"]),
                "local_path": local_rel,
                "format": "markdown",
                "published_date": None,
                "year": int(spec["year"]),
                "downloaded_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                "sha256": _sha256_bytes(content),
            }
        )

    entries.extend(
        _download_chip_ml_interviews_chapters(
            client=client, raw_dir=raw_dir, delay=delay, force=force
        )
    )

    _write_manifest(raw_dir / "manifest.jsonl", entries)
    return entries


def _download_chip_ml_interviews_chapters(
    client: httpx.Client,
    raw_dir: Path,
    delay: float,
    force: bool,
) -> list[dict[str, object]]:
    """Download English technical Markdown chapters from `chiphuyen/ml-interviews-book`."""
    tree_url = (
        "https://api.github.com/repos/chiphuyen/ml-interviews-book/git/trees/master?recursive=1"
    )
    resp = client.get(tree_url)
    resp.raise_for_status()
    tree = resp.json().get("tree", [])

    chapter_entries: list[dict[str, object]] = []
    seen_ids: set[str] = set()
    for item in tree:
        path = str(item.get("path", ""))
        size = int(item.get("size", 0) or 0)
        if (
            item.get("type") != "blob"
            or not path.startswith("contents/")
            or not path.lower().endswith(".md")
            or size < 1200
        ):
            continue
        stem = Path(path).stem
        if stem.startswith("0-acknowledgments") or stem.startswith("0-about-the-"):
            continue

        slug = _sanitize_slug(stem)
        doc_id = f"ch_2020_mlib-{slug}"
        if doc_id in seen_ids:
            continue
        seen_ids.add(doc_id)

        encoded_path = "/".join(quote(part) for part in path.split("/"))
        raw_url = f"{_GH_RAW}/ml-interviews-book/master/{encoded_path}"
        source_url = f"{_GH_BLOB}/ml-interviews-book/blob/master/{encoded_path}"
        local_rel = f"files/{doc_id}.md"
        dest = raw_dir / local_rel

        content, fetched = _download_file(client, raw_url, dest, delay=delay, force=force)
        logger.info("%s %s (ml-interviews-book)", "Downloaded" if fetched else "Cached", doc_id)

        readable_title = stem.replace("-", " ").strip().title()
        chapter_entries.append(
            {
                "doc_id": doc_id,
                "expert_id": "chip_huyen",
                "title": f"ML Interviews Book — {readable_title}",
                "source_url": source_url,
                "local_path": local_rel,
                "format": "markdown",
                "published_date": None,
                "year": 2020,
                "downloaded_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                "sha256": _sha256_bytes(content),
            }
        )
    return chapter_entries


def _resolve_interstitial_url(html_bytes: bytes, page_url: str) -> str | None:
    """If a Berkshire HTML page is a short wrapper page, return the real PDF/HTML letter URL."""
    if len(html_bytes) > 4000:
        return None
    soup = BeautifulSoup(html_bytes.decode("cp1252", errors="replace"), "html.parser")
    pdf_candidate: str | None = None
    html_candidate: str | None = None
    for link in soup.find_all("a"):
        href = (link.get("href") or "").strip()
        label = link.get_text(" ", strip=True).lower()
        if not href or "adobe" in href.lower() or "letter" not in label:
            continue
        resolved = urljoin(page_url, href)
        suffix = Path(urlparse(resolved).path).suffix.lower()
        if suffix == ".pdf" and pdf_candidate is None:
            pdf_candidate = resolved
        elif suffix in {".html", ".htm"} and html_candidate is None:
            html_candidate = resolved
    return pdf_candidate or html_candidate


_WB_ARCHIVE_BLOB = "https://github.com/user-4401/warren-buffett-archive/blob/main"
_WB_ARCHIVE_RAW = "https://raw.githubusercontent.com/user-4401/warren-buffett-archive/main"

# Curated public Q&A sessions and interviews for conversational voice & reasoning.
_WB_QA_DOCS: tuple[dict[str, object], ...] = (
    {
        "doc_id": "wb_qa_2015_ivey",
        "title": "Warren Buffett Q&A — Ivey Business School Students (2015)",
        "path": "07-speeches-and-testimony/2015-02-27-ivey-business-school-students-qa.md",
        "year": 2015,
    },
    {
        "doc_id": "wb_qa_2013_maryland",
        "title": "Warren Buffett Q&A — University of Maryland Smith School (2013)",
        "path": "07-speeches-and-testimony/2013-11-15-university-of-maryland-smith-school-qa.md",
        "year": 2013,
    },
    {
        "doc_id": "wb_qa_2010_rice",
        "title": "Warren Buffett Q&A — Rice University Students (2010)",
        "path": "07-speeches-and-testimony/2010-rice-university-students-qa.md",
        "year": 2010,
    },
    {
        "doc_id": "wb_qa_2010_ivey",
        "title": "Warren Buffett Q&A — Ivey Business School Students (2010)",
        "path": "07-speeches-and-testimony/2010-02-26-ivey-business-school-students-qa.md",
        "year": 2010,
    },
    {
        "doc_id": "wb_qa_2009_wharton",
        "title": "Warren Buffett Q&A — Wharton Trek (2009)",
        "path": "07-speeches-and-testimony/2009-03-13-wharton-trek-qa.md",
        "year": 2009,
    },
    {
        "doc_id": "wb_qa_2009_emory",
        "title": "Warren Buffett Q&A — Emory Goizueta Business School (2009)",
        "path": "07-speeches-and-testimony/2009-02-26-emory-goizueta-business-school-qa.md",
        "year": 2009,
    },
    {
        "doc_id": "wb_qa_2008_ivey",
        "title": "Warren Buffett Q&A — Ivey Business School Students (2008)",
        "path": "07-speeches-and-testimony/2008-03-31-ivey-business-school-students-qa.md",
        "year": 2008,
    },
    {
        "doc_id": "wb_qa_2008_emory",
        "title": "Warren Buffett Q&A — Emory University Students (2008)",
        "path": "07-speeches-and-testimony/2008-02-15-emory-university-students-qa.md",
        "year": 2008,
    },
    {
        "doc_id": "wb_qa_2006_wharton",
        "title": "Warren Buffett Q&A — Wharton Business School (2006)",
        "path": "07-speeches-and-testimony/2006-02-17-wharton-business-school-qa.md",
        "year": 2006,
    },
    {
        "doc_id": "wb_qa_2001_georgia",
        "title": "Warren Buffett Q&A — University of Georgia Terry College (2001)",
        "path": "07-speeches-and-testimony/2001-07-18-university-of-georgia-terry-college-qa.md",
        "year": 2001,
    },
    {
        "doc_id": "wb_interview_2022_charlie_rose",
        "title": "Warren Buffett Interview — Charlie Rose Conversation (2022)",
        "path": "05-interviews/2022-04-12-charlie-rose-conversation.md",
        "year": 2022,
    },
    {
        "doc_id": "wb_interview_2021_cnbc_success",
        "title": "Warren Buffett Interview — CNBC Success and Happiness (2021)",
        "path": "05-interviews/2021-cnbc-interview-success-and-happiness.md",
        "year": 2021,
    },
    {
        "doc_id": "wb_interview_2020_cnbc_solomon",
        "title": "Warren Buffett Interview — CNBC Squawk Box with David Solomon (2020)",
        "path": "05-interviews/2020-12-15-cnbc-squawk-box-with-david-solomon.md",
        "year": 2020,
    },
    {
        "doc_id": "wb_interview_2026_cnbc_squawk",
        "title": "Warren Buffett Interview — CNBC Squawk Box with Becky Quick (2026)",
        "path": "05-interviews/2026-03-31-cnbc-squawk-box-becky-quick.md",
        "year": 2026,
    },
)


def _load_existing_manifest(path: Path) -> list[dict[str, object]]:
    """Load existing manifest entries if present."""
    if not path.exists():
        return []
    out: list[dict[str, object]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(json.loads(line))
    return out


def download_warren_buffett(
    client: httpx.Client,
    data_dir: Path,
    delay: float = 1.0,
    force: bool = False,
) -> list[dict[str, object]]:
    """Download Warren Buffett's shareholder letters, Owner's Manual, and Q&A transcripts."""
    raw_dir = data_dir / "raw" / "warren_buffett"
    files_dir = raw_dir / "files"
    files_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = raw_dir / "manifest.jsonl"

    seen_years: set[int] = set()
    entries: list[dict[str, object]] = []

    try:
        if not _check_robots(client, WARREN_BUFFETT_INDEX, WARREN_BUFFETT_INDEX):
            raise RuntimeError(f"Blocked by robots.txt: {WARREN_BUFFETT_INDEX}")

        resp = client.get(WARREN_BUFFETT_INDEX)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        for link in soup.find_all("a"):
            label = link.get_text(" ", strip=True)
            href = (link.get("href") or "").strip()
            if not _YEAR_RE.match(label) or not href:
                continue

            year = int(label)
            if year in seen_years:
                continue
            seen_years.add(year)

            source_url = urljoin(WARREN_BUFFETT_INDEX, href)
            suffix = Path(urlparse(source_url).path).suffix.lower()
            if suffix == ".pdf":
                fmt = "pdf"
                ext = ".pdf"
            elif suffix in {".html", ".htm"}:
                fmt = "html"
                ext = ".html"
            else:
                logger.warning("Skipping unknown format for %s: %s", year, source_url)
                continue

            doc_id = f"wb_letter_{year}"
            local_rel = f"files/{doc_id}{ext}"
            dest = raw_dir / local_rel

            content, fetched = _download_file(client, source_url, dest, delay=delay, force=force)

            if fmt == "html":
                real_url = _resolve_interstitial_url(content, source_url)
                if real_url is not None:
                    dest.unlink(missing_ok=True)
                    source_url = real_url
                    real_suffix = Path(urlparse(source_url).path).suffix.lower()
                    fmt = "pdf" if real_suffix == ".pdf" else "html"
                    ext = ".pdf" if fmt == "pdf" else ".html"
                    local_rel = f"files/{doc_id}{ext}"
                    dest = raw_dir / local_rel
                    content, fetched = _download_file(
                        client, source_url, dest, delay=delay, force=force
                    )

            logger.info("%s %s (%s)", "Downloaded" if fetched else "Cached", doc_id, fmt)

            entries.append(
                {
                    "doc_id": doc_id,
                    "expert_id": "warren_buffett",
                    "title": f"Berkshire Hathaway Shareholder Letter {year}",
                    "source_url": source_url,
                    "local_path": local_rel,
                    "format": fmt,
                    "published_date": None,
                    "year": year,
                    "downloaded_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                    "sha256": _sha256_bytes(content),
                }
            )

        # Berkshire Hathaway Owner's Manual (PDF)
        ownman_url = "https://www.berkshirehathaway.com/ownman.pdf"
        ownman_rel = "files/wb_owners_manual.pdf"
        ownman_content, ownman_fetched = _download_file(
            client, ownman_url, raw_dir / ownman_rel, delay=delay, force=force
        )
        logger.info("%s wb_owners_manual (pdf)", "Downloaded" if ownman_fetched else "Cached")
        entries.append(
            {
                "doc_id": "wb_owners_manual",
                "expert_id": "warren_buffett",
                "title": "Berkshire Hathaway Owner's Manual",
                "source_url": ownman_url,
                "local_path": ownman_rel,
                "format": "pdf",
                "published_date": None,
                "year": 1996,
                "downloaded_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                "sha256": _sha256_bytes(ownman_content),
            }
        )
    except httpx.HTTPError as exc:
        existing = [
            e
            for e in _load_existing_manifest(manifest_path)
            if str(e.get("doc_id", "")).startswith(("wb_letter_", "wb_owners_manual"))
        ]
        if not existing:
            raise
        logger.warning(
            "Could not reach berkshirehathaway.com (%s); reusing %d cached letter/manual entries.",
            exc,
            len(existing),
        )
        entries.extend(existing)

    # Curated Q&A sessions and interviews (Markdown)
    for spec in _WB_QA_DOCS:
        qa_id = str(spec["doc_id"])
        rel_path = str(spec["path"])
        raw_url = f"{_WB_ARCHIVE_RAW}/{rel_path}"
        source_url = f"{_WB_ARCHIVE_BLOB}/{rel_path}"
        local_rel = f"files/{qa_id}.md"
        qa_content, qa_fetched = _download_file(
            client, raw_url, raw_dir / local_rel, delay=delay, force=force
        )
        logger.info("%s %s (markdown)", "Downloaded" if qa_fetched else "Cached", qa_id)
        entries.append(
            {
                "doc_id": qa_id,
                "expert_id": "warren_buffett",
                "title": str(spec["title"]),
                "source_url": source_url,
                "local_path": local_rel,
                "format": "markdown",
                "published_date": None,
                "year": int(spec["year"]),
                "downloaded_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                "sha256": _sha256_bytes(qa_content),
            }
        )

    _write_manifest(raw_dir / "manifest.jsonl", entries)
    return entries


def _write_manifest(path: Path, entries: list[dict[str, object]]) -> None:
    """Write manifest entries as JSONL."""
    lines = [json.dumps(entry, ensure_ascii=False) for entry in entries]
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


def _print_summary(expert_id: str, entries: list[dict[str, object]]) -> None:
    """Log file count summary by format for an expert."""
    counts = Counter(str(e["format"]) for e in entries)
    breakdown = ", ".join(f"{fmt}={cnt}" for fmt, cnt in sorted(counts.items()))
    logger.info("Summary [%s]: total=%d (%s)", expert_id, len(entries), breakdown)


def main() -> None:
    """CLI entrypoint for downloading raw expert datasets."""
    parser = argparse.ArgumentParser(description="Download real public data for experts.")
    parser.add_argument(
        "--expert",
        choices=["chip_huyen", "warren_buffett", "all"],
        default="all",
        help="Which expert dataset to download.",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path("data"),
        help="Root data directory (default: data).",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=1.0,
        help="Delay in seconds between requests (minimum 1.0s per DATA_SPEC).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-download files even if they already exist locally.",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    delay = max(args.delay, 1.0)
    targets = ["chip_huyen", "warren_buffett"] if args.expert == "all" else [args.expert]

    with httpx.Client(
        timeout=30.0,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        for expert_id in targets:
            if expert_id == "chip_huyen":
                entries = download_chip_huyen(client, args.data_dir, delay=delay, force=args.force)
            else:
                entries = download_warren_buffett(
                    client, args.data_dir, delay=delay, force=args.force
                )
            _print_summary(expert_id, entries)


if __name__ == "__main__":
    main()
