import os


def get_upstox_token() -> str:
    """Return the manually generated Upstox read-only API access token."""
    token = os.getenv("ANALYTICS_TOKEN")
    if not token:
        raise ValueError("ANALYTICS_TOKEN must be set in secret.env")
    return token
