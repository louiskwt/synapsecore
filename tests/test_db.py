from synapsecore.db import normalize_database_url


def test_normalize_database_url_leaves_sqlite() -> None:
    assert (
        normalize_database_url("sqlite:///.data/folio.db") == "sqlite:///.data/folio.db"
    )
    assert normalize_database_url("sqlite://") == "sqlite://"
    assert normalize_database_url("sqlite:///:memory:") == "sqlite:///:memory:"


def test_normalize_database_url_selects_psycopg() -> None:
    assert (
        normalize_database_url("postgresql://user:secret@localhost/folio")
        == "postgresql+psycopg://user:secret@localhost/folio"
    )
    assert (
        normalize_database_url("postgres://user:secret@localhost/folio")
        == "postgresql+psycopg://user:secret@localhost/folio"
    )
    already = "postgresql+psycopg://user:secret@localhost/folio"
    assert normalize_database_url(already) == already
