from app.config.settings import settings
from app.security.key_management import generate_ed25519_keypair

if __name__ == "__main__":
    generate_ed25519_keypair(settings.SIGNING_PRIVATE_KEY_PATH, settings.SIGNING_PUBLIC_KEY_PATH)
    print(f"Generated Ed25519 keypair at {settings.SIGNING_PRIVATE_KEY_PATH} and {settings.SIGNING_PUBLIC_KEY_PATH}")
