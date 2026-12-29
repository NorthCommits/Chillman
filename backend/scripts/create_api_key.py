import argparse

from app.apps.keys import KeyStore
from app.core.aws import create_session
from app.core.settings import get_settings


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a Chilman API key.")
    parser.add_argument("--app-id", required=True)
    parser.add_argument("--owner-id", required=True)
    parser.add_argument("--requests-per-minute", type=int, required=True)
    args = parser.parse_args()

    settings = get_settings()
    session = create_session(settings)
    store = KeyStore(session=session, table_name=settings.chilman_main_table)
    plaintext = store.create(
        app_id=args.app_id,
        owner_id=args.owner_id,
        requests_per_minute=args.requests_per_minute,
    )
    print(plaintext)


if __name__ == "__main__":
    main()
