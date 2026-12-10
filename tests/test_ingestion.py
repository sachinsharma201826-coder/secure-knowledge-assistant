from ska.config import get_settings
from ska.ingestion import load_documents, slugify, version_key


def test_only_latest_version_is_indexed():
    current, superseded = load_documents(get_settings().docs_dir)
    leave = [d for d in current if d.doc_id == "hr-leave-policy"]
    assert len(leave) == 1 and leave[0].version == "2.0"
    assert [d.version for d in superseded if d.doc_id == "hr-leave-policy"] == ["1.0"]


def test_metadata_kept_on_every_chunk():
    current, _ = load_documents(get_settings().docs_dir)
    for d in current:
        for c in d.chunks:
            assert c.team in {"hr", "finance", "all"}
            assert c.version and c.date and c.doc_id and c.section_id


def test_handbook_split_into_numbered_subsections():
    current, _ = load_documents(get_settings().docs_dir, "subsection")
    hb = next(d for d in current if d.doc_id == "all-employee-handbook")
    ids = {c.section_id for c in hb.chunks}
    assert "5-3-working-from-another-location" in ids
    sec = next(c for c in hb.chunks if c.section_id == "19-8-after-the-incident")
    assert sec.parent_title.startswith("19.")


def test_chapter_strategy():
    current, _ = load_documents(get_settings().docs_dir, "chapter")
    hb = next(d for d in current if d.doc_id == "all-employee-handbook")
    assert len(hb.chunks) == 27


def test_helpers():
    assert slugify("5.3 Working from Another Location") == "5-3-working-from-another-location"
    assert version_key("2.10") > version_key("2.9")
