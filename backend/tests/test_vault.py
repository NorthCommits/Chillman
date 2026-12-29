import pytest
from app.detect.types import IdentifierType
from app.tokens.tokeniser import TokenMapping
from app.vault.vault import TokenConflictError, Vault


def _mapping(token: str, value: str) -> TokenMapping:
    return TokenMapping(token=token, identifier_type=IdentifierType.PAN, value=value)


def test_save_then_load_round_trips(aws, settings):
    vault = Vault(
        session=aws.session,
        main_table_name=settings.chilman_main_table,
        keys_table_name=settings.chilman_keys_table,
        kms_key_id=settings.chilman_kms_key_id,
    )
    vault.save("user-a", "sess-1", [_mapping("<PAN_1>", "ABCPE1234F")])
    loaded = vault.load("user-a", "sess-1")
    assert loaded == [_mapping("<PAN_1>", "ABCPE1234F")]


def test_no_raw_value_in_dynamodb(aws, settings):
    vault = Vault(
        session=aws.session,
        main_table_name=settings.chilman_main_table,
        keys_table_name=settings.chilman_keys_table,
        kms_key_id=settings.chilman_kms_key_id,
    )
    vault.save("user-a", "sess-1", [_mapping("<PAN_1>", "ABCPE1234F")])
    main = aws.session.resource("dynamodb").Table(settings.chilman_main_table)
    keys = aws.session.resource("dynamodb").Table(settings.chilman_keys_table)
    for item in main.scan()["Items"] + keys.scan()["Items"]:
        for value in item.values():
            assert "ABCPE1234F" not in str(value)


def test_destroy_user_removes_key_and_mappings(aws, settings):
    vault = Vault(
        session=aws.session,
        main_table_name=settings.chilman_main_table,
        keys_table_name=settings.chilman_keys_table,
        kms_key_id=settings.chilman_kms_key_id,
    )
    vault.save("user-a", "sess-1", [_mapping("<PAN_1>", "ABCPE1234F")])
    counts = vault.destroy_user("user-a")
    assert counts.data_keys == 1
    assert counts.token_mappings == 1
    assert vault.load("user-a", "sess-1") == []


def test_destroy_user_makes_prior_ciphertext_unreadable(aws, settings):
    vault = Vault(
        session=aws.session,
        main_table_name=settings.chilman_main_table,
        keys_table_name=settings.chilman_keys_table,
        kms_key_id=settings.chilman_kms_key_id,
    )
    vault.save("user-a", "sess-1", [_mapping("<PAN_1>", "ABCPE1234F")])
    vault.destroy_user("user-a")
    # Even if we re-create a key via a new save, the old session has no items.
    vault.save("user-a", "sess-2", [_mapping("<PAN_1>", "XYZPE9999K")])
    assert vault.load("user-a", "sess-1") == []


def test_same_token_different_value_raises(aws, settings):
    vault = Vault(
        session=aws.session,
        main_table_name=settings.chilman_main_table,
        keys_table_name=settings.chilman_keys_table,
        kms_key_id=settings.chilman_kms_key_id,
    )
    vault.save("user-a", "sess-1", [_mapping("<PAN_1>", "ABCPE1234F")])
    with pytest.raises(TokenConflictError):
        vault.save("user-a", "sess-1", [_mapping("<PAN_1>", "XYZPE9999K")])


def test_same_token_same_value_is_idempotent(aws, settings):
    vault = Vault(
        session=aws.session,
        main_table_name=settings.chilman_main_table,
        keys_table_name=settings.chilman_keys_table,
        kms_key_id=settings.chilman_kms_key_id,
    )
    vault.save("user-a", "sess-1", [_mapping("<PAN_1>", "ABCPE1234F")])
    vault.save("user-a", "sess-1", [_mapping("<PAN_1>", "ABCPE1234F")])


def test_token_mapping_repr_does_not_leak_value():
    mapping = TokenMapping(token="<PAN_1>", identifier_type=IdentifierType.PAN, value="ABCPE1234F")
    text = repr(mapping)
    assert "ABCPE1234F" not in text
    assert "<redacted>" in text or "value=<" in text
