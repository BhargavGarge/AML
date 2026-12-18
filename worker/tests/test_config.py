from worker.config import Settings


def test_settings_read_from_environment(monkeypatch):
    monkeypatch.setenv("NEO4J_URI", "bolt://example:7687")
    assert Settings().neo4j_uri == "bolt://example:7687"
