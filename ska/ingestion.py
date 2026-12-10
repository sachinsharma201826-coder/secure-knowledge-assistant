"""Load Markdown documents, resolve versions and split into section chunks."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import frontmatter

REQUIRED_META = ("title", "doc_id", "team", "date", "version")


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    title: str
    team: str
    version: str
    date: str
    section_id: str
    section_title: str
    text: str
    parent_title: str | None = None
    source_file: str = ""

    @property
    def citation(self) -> str:
        sec = f"{self.parent_title} > {self.section_title}" if self.parent_title else self.section_title
        return f"{self.title} (v{self.version}), {sec}"

    @property
    def index_text(self) -> str:
        """Text used for embeddings/BM25: includes titles so small chunks keep context."""
        parts = [self.title]
        if self.parent_title:
            parts.append(self.parent_title)
        parts.append(self.section_title)
        return " > ".join(parts) + "\n" + self.text


@dataclass
class Document:
    doc_id: str
    title: str
    team: str
    version: str
    date: str
    status: str
    source_file: str
    body: str
    chunks: list[Chunk] = field(default_factory=list)


def slugify(text: str) -> str:
    text = text.lower().replace("&", "and")
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")


def version_key(version: str) -> tuple[int, ...]:
    return tuple(int(p) for p in re.findall(r"\d+", str(version))) or (0,)


_H2 = re.compile(r"^## (.+?)\s*$", re.M)
_H3 = re.compile(r"^### (.+?)\s*$", re.M)


def _split(body: str, pattern: re.Pattern) -> tuple[str, list[tuple[str, str]]]:
    """Return (preamble, [(heading, content), ...])."""
    matches = list(pattern.finditer(body))
    if not matches:
        return body, []
    preamble = body[: matches[0].start()]
    out = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(body)
        out.append((m.group(1).strip(), body[m.end() : end].strip()))
    return preamble, out


def _clean(text: str) -> str:
    # Drop horizontal rules and collapse blank lines.
    text = re.sub(r"^\s*---\s*$", "", text, flags=re.M)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def chunk_document(doc: Document, strategy: str = "subsection") -> list[Chunk]:
    """Split by `##`; if a chapter has `###` subsections and strategy=='subsection', split those."""
    _, sections = _split(doc.body, _H2)
    chunks: list[Chunk] = []

    def make(section_title: str, text: str, parent: str | None) -> None:
        text = _clean(text)
        if not text:
            return
        sid = slugify(section_title)
        chunks.append(
            Chunk(
                chunk_id=f"{doc.doc_id}::{sid}",
                doc_id=doc.doc_id,
                title=doc.title,
                team=doc.team,
                version=doc.version,
                date=doc.date,
                section_id=sid,
                section_title=section_title,
                text=text,
                parent_title=parent,
                source_file=doc.source_file,
            )
        )

    for heading, content in sections:
        intro, subs = _split(content, _H3)
        if subs and strategy == "subsection":
            if _clean(intro):
                make(heading, intro, None)
            for sub_heading, sub_content in subs:
                make(sub_heading, sub_content, heading)
        else:
            # Chapter strategy: keep subsection headings inline as plain text.
            make(heading, re.sub(r"^### ", "", content, flags=re.M), None)
    return chunks


def load_documents(docs_dir: Path, strategy: str = "subsection") -> tuple[list[Document], list[Document]]:
    """Load all docs. Returns (current_documents, superseded_documents)."""
    by_id: dict[str, list[Document]] = {}
    for path in sorted(docs_dir.glob("*.md")):
        post = frontmatter.load(path)
        missing = [k for k in REQUIRED_META if k not in post.metadata]
        if missing:
            raise ValueError(f"{path.name}: missing front matter {missing}")
        m = post.metadata
        doc = Document(
            doc_id=str(m["doc_id"]),
            title=str(m["title"]),
            team=str(m["team"]).lower(),
            version=str(m["version"]),
            date=str(m["date"]),
            status=str(m.get("status", "current")),
            source_file=path.name,
            body=post.content,
        )
        by_id.setdefault(doc.doc_id, []).append(doc)

    current, superseded = [], []
    for versions in by_id.values():
        versions.sort(key=lambda d: version_key(d.version), reverse=True)
        latest, older = versions[0], versions[1:]
        latest.chunks = chunk_document(latest, strategy)
        current.append(latest)
        superseded.extend(older)
    current.sort(key=lambda d: d.doc_id)
    return current, superseded
