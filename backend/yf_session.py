"""
Shared yfinance session with SSL verification disabled.

Yahoo Finance requires a curl_cffi session with browser impersonation.
On networks with SSL inspection (corporate proxies), the bundled libcurl
cannot verify the intercepting proxy's certificate, so we disable peer
verification. This is acceptable for a local dev/trading environment where
the data source risk model is acceptable.

Usage:
    from yf_session import get_session
    t = yf.Ticker("RELIANCE.NS", session=get_session())
    df = yf.download(["RELIANCE.NS"], session=get_session(), ...)
"""
import logging
import warnings

from curl_cffi import requests as cf_req

log = logging.getLogger(__name__)

_session: cf_req.Session | None = None


def get_session() -> cf_req.Session:
    global _session
    if _session is None:
        warnings.filterwarnings("ignore", message=".*SSL.*")
        _session = cf_req.Session(impersonate="chrome", verify=False)
        log.debug("curl_cffi session initialised (verify=False — SSL peer check disabled)")
    return _session
