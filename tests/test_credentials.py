import pytest


def test_secrets_are_read_written_and_deleted_from_keyring(monkeypatch):
    from backend.app import credentials

    values = {}
    monkeypatch.setattr(credentials.keyring, "get_password", lambda service, name: values.get((service, name)))
    monkeypatch.setattr(credentials.keyring, "set_password",
                        lambda service, name, value: values.update({(service, name): value}))
    monkeypatch.setattr(credentials.keyring, "delete_password", lambda service, name: values.pop((service, name)))

    credentials.set_secret("instagram_token", "sample-token")
    assert credentials.get_secret("instagram_token") == "sample-token"
    credentials.delete_secret("instagram_token")
    assert credentials.get_secret("instagram_token") is None


def test_secret_store_rejects_empty_credentials():
    from backend.app.credentials import set_secret

    with pytest.raises(ValueError):
        set_secret("instagram_token", "  ")
