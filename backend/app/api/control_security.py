"""Small browser CSRF gate for the loopback dashboard control API."""

ALLOWED_BROWSER_ORIGINS = frozenset({
    "http://localhost:3000",
    "http://127.0.0.1:3000",
})
LOCAL_CONTROL_HEADER_VALUE = "dashboard-control-v1"


def is_trusted_control_request(origin: str | None, control_header: str | None) -> bool:
    """Require the local dashboard Origin plus a non-simple custom header.

    This prevents cross-site browser forms/fetches from issuing control writes.
    It is not user authentication; the API must remain loopback-only.
    """
    return (
        origin in ALLOWED_BROWSER_ORIGINS
        and control_header == LOCAL_CONTROL_HEADER_VALUE
    )
