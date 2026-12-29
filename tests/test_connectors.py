import pytest
from neotrix.connectors import _url, normalize


def test_named_connectors_normalize_without_inventing_dates():
    works = normalize("openalex", {"results": [{"title": "Energy study", "publication_date": None,
                                                "doi": "https://doi.org/example"}]})
    assert works[0]["published_at"] is None
    assert works[0]["url"] == "https://doi.org/example"
    assert "search=energy+storage" in _url("openalex", "energy storage", 5)
    assert normalize("github", {"items": [{"full_name": "org/repo", "description": "Research",
                                            "created_at": "2025-01-01T00:00:00Z"}]})[0]["title"] == "org/repo"


def test_unknown_connector_is_rejected():
    with pytest.raises(ValueError):
        _url("unknown", "query", 5)
