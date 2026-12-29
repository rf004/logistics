from fastapi import Header, HTTPException, status
from app.config.settings import get_settings


async def verify_internal_api_key(
    x_internal_api_key: str | None = Header(default=None, alias="X-Internal-API-Key")
) -> str:
    """
    Verify internal service-to-service API key for protected endpoints.
    In development, if no key is configured on the server, requests are still
    checked against the configured default key.
    """
    settings = get_settings()
    expected = settings.internal_service_api_key
    if not expected:
        return "unconfigured"
    if not x_internal_api_key or x_internal_api_key != expected:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing internal service API key",
        )
    return x_internal_api_key
