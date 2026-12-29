import hashlib
import hmac

from pydantic import SecretStr


def hash_user(secret: SecretStr, app_id: str, user_id: str) -> str:
    message = f"{app_id}:{user_id}".encode()
    return hmac.new(secret.get_secret_value().encode(), message, hashlib.sha256).hexdigest()
