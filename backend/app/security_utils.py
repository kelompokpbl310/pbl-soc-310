"""Shared URL safety helpers."""

from urllib.parse import urlparse, urljoin

from flask import request


def is_safe_url(target):
    """Return True when target redirects back to the current host.

    Guards against open redirects: empty targets, backslash smuggling and
    absolute URLs pointing at another origin are all rejected.
    """
    if not target:
        return False
    if '\\' in target:
        return False
    host_url = request.host_url
    url = urljoin(host_url, target)
    parsed = urlparse(url)
    return parsed.scheme in ('http', 'https') and parsed.netloc == urlparse(host_url).netloc
