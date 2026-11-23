from tools.lock import verify


def test_locked_files_match_manifest():
    assert verify() == [], "a locked file changed: review it, add a PROTOCOL.md changelog entry, then `python -m tools.lock update`"
