from ops_assistant.chunking import chunk_text, split_sections, title_of

DOC = """# Title

Intro line.

## Steps

1. First.
2. Second.

## After

Done.
"""


def test_split_sections_on_headings():
    sections = split_sections(DOC)
    assert [s.splitlines()[0] for s in sections] == ["# Title", "## Steps", "## After"]


def test_small_sections_are_packed_together():
    assert chunk_text(DOC, size=800) == [DOC.strip()]


def test_sections_split_when_they_do_not_fit():
    chunks = chunk_text(DOC, size=40, overlap=5)
    assert len(chunks) == 3
    assert chunks[1].startswith("## Steps")


def test_long_section_is_cut_with_overlap_and_size_limit():
    long = "## Big\n\n" + " ".join(f"word{i}" for i in range(400))
    chunks = chunk_text(long, size=200, overlap=40)
    assert len(chunks) > 5
    assert all(len(c) <= 200 for c in chunks)
    # The end of one chunk appears again at the start of the next.
    assert chunks[0].split()[-1] in chunks[1]


def test_title_of():
    assert title_of(DOC, "fallback") == "Title"
    assert title_of("no heading here", "fallback") == "fallback"
