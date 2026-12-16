import pytest


@pytest.fixture(autouse=True)
def _isolated_fred_cache(tmp_path_factory, monkeypatch):
    """Tests feed synthetic FRED CSVs: they must never land in (or read) the real data/cache/fred."""
    import ingestion.fred

    monkeypatch.setattr(ingestion.fred, "CACHE_DIR", tmp_path_factory.mktemp("fred"))
