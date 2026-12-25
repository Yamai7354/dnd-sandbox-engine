from src.core.lorebook import LoreEntry, match_lore_entries, parse_lorebook_import


def test_lorebook_matches_pinned_title_and_keywords():
    entries = [
        LoreEntry(title="World Law", content="Magic costs blood.", pinned=True),
        LoreEntry(title="Glass Market", content="Smugglers meet at dusk.", keywords=["smuggler", "market"]),
        LoreEntry(title="Ice Citadel", content="Frozen fortress.", keywords=["glacier"]),
    ]
    matched = match_lore_entries(entries, "I ask a smuggler about the tower.")
    titles = [e.title for e in matched]
    assert "World Law" in titles
    assert "Glass Market" in titles
    assert "Ice Citadel" not in titles


def test_lorebook_imports_markdown_and_sillytavern_dict():
    md_entries = parse_lorebook_import("## Red Keep\nGuarded by owls.\n\n## River Toll\nTwo silver.")
    assert [e.title for e in md_entries] == ["Red Keep", "River Toll"]

    st_entries = parse_lorebook_import({
        "entries": {
            "0": {"comment": "Guild Seal", "key": ["wax", "seal"], "content": "Stamped in black.", "constant": True}
        }
    })
    assert len(st_entries) == 1
    assert st_entries[0].pinned is True
    assert st_entries[0].keywords == ["wax", "seal"]
