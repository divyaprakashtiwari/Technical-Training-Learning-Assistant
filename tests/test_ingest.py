from src.ingest import clean_text_line, parse_sections, make_chunks, MAX_CHARS

SAMPLE = """[[ch99]]
== Sample Chapter

Intro text that sits before any section.

=== First Section

(((branches, basic)))
This is a sentence.
This is the next sentence on a new line.

[source,console]
----
$ git status
On branch main <1>
----

==== A Sub Heading

* one
* two

image::images/pic.png[A picture]

=== Second Section

Second section text.
"""


def test_index_entries_and_links_are_cleaned():
    assert clean_text_line("Use (((git add))) now") == "Use  now"
    assert clean_text_line("see <<_anchor,the branching chapter>>") == "see the branching chapter"
    assert clean_text_line("link:https://git-scm.com[Git]") == "Git (https://git-scm.com)"


def test_sections_and_blocks_are_found():
    chapter, sections = parse_sections(SAMPLE)
    assert chapter == "Sample Chapter"
    assert [s[0] for s in sections] == ["First Section", "Second Section"]
    blocks = sections[0][1]
    assert blocks[0] == "This is a sentence. This is the next sentence on a new line."
    assert "```\n$ git status\nOn branch main\n```" in blocks      # code kept, callout marker removed
    assert "## A Sub Heading" in blocks
    assert not any("image::" in b for b in blocks)


def test_chunks_respect_the_size_limit_and_keep_code_whole():
    blocks = ["word " * 60] * 12 + ["```\n" + "git log\n" * 20 + "```"]
    chunks = make_chunks(blocks)
    assert len(chunks) > 1
    assert all(len(c) <= MAX_CHARS * 1.6 for c in chunks)
    code_chunks = [c for c in chunks if "```" in c]
    assert all(c.count("```") % 2 == 0 for c in code_chunks)


def test_heading_is_never_last_in_a_chunk():
    blocks = ["a" * 700, "## Heading", "b" * 700]
    chunks = make_chunks(blocks)
    assert not any(c.rstrip().endswith("## Heading") for c in chunks)


def test_long_code_block_is_split_with_fences_on_every_piece():
    long_code = "```\n" + "\n".join(f"git log --oneline -n {i}" for i in range(200)) + "\n```"
    chunks = make_chunks([long_code])
    assert len(chunks) > 1
    assert all(c.startswith("```") and c.rstrip().endswith("```") for c in chunks)


def test_dots_inside_a_dashed_code_block_do_not_end_it():
    text = "== Ch\n\n=== Sec\n\n----\nline one\n....\nline two\n----\n\nAfter the block.\n"
    _, sections = parse_sections(text)
    blocks = sections[0][1]
    assert blocks[0] == "```\nline one\n....\nline two\n```"
    assert blocks[1] == "After the block."