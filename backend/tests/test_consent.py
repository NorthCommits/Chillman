from app.consent.store import ConsentStore
from app.core.identity import hash_user


def test_grant_then_is_granted_true(aws, settings):
    store = ConsentStore(session=aws.session, table_name=settings.chilman_main_table)
    store.grant("hash-abc", "support")
    assert store.is_granted("hash-abc", "support") is True


def test_withdraw_flips_to_false(aws, settings):
    store = ConsentStore(session=aws.session, table_name=settings.chilman_main_table)
    store.grant("hash-abc", "support")
    store.withdraw("hash-abc", "support")
    assert store.is_granted("hash-abc", "support") is False


def test_same_user_id_in_two_apps_gives_two_hashes(settings):
    secret = settings.chilman_hash_secret
    hash_one = hash_user(secret, app_id="app-1", user_id="u-same")
    hash_two = hash_user(secret, app_id="app-2", user_id="u-same")
    assert hash_one != hash_two


def test_delete_user_clears_every_consent(aws, settings):
    store = ConsentStore(session=aws.session, table_name=settings.chilman_main_table)
    store.grant("hash-abc", "support")
    store.grant("hash-abc", "analytics")
    count = store.delete_user("hash-abc")
    assert count == 2
    assert store.is_granted("hash-abc", "support") is False
    assert store.is_granted("hash-abc", "analytics") is False
