"""`SUPERSEDES` has two meanings, told apart by endpoint type."""

from stock_ontology.registry import is_event_replacement, supersedes_meaning


def test_supersedes_meaning_by_endpoint_type() -> None:
    assert supersedes_meaning("SUPERSEDES", "view", "view") == "consensus_succession"
    assert supersedes_meaning("supersedes", "event", "event") == "event_replacement"
    assert supersedes_meaning("SUPERSEDES", "event", "view") is None
    assert supersedes_meaning("SUPPORTS", "event", "event") is None
    assert supersedes_meaning(None, "event", "event") is None
    assert is_event_replacement("SUPERSEDES", "event", "event")
    assert not is_event_replacement("SUPERSEDES", "view", "view")
