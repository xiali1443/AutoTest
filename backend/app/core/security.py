import hashlib
import hmac
import secrets
from datetime import datetime, timezone, timedelta
import jwt

ITERATIONS = 240000

def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERATIONS).hex()
    return f"{ITERATIONS}${salt}${digest}"

def verify_password(password: str, encoded: str) -> bool:
    try:
        count, salt, value = encoded.split("$")
        result = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(count)).hex()
        return hmac.compare_digest(result, value)
    except (ValueError, TypeError):
        return False

def issue_token(user_id: str, secret: str) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": user_id, "iat": now, "exp": now + timedelta(hours=8), "iss":"autotest"},
                      secret, algorithm="HS256")

def decode_token(token: str, secret: str) -> str:
    return jwt.decode(token, secret, algorithms=["HS256"], issuer="autotest",
                      options={"require":["sub","iat","exp","iss"]})["sub"]
