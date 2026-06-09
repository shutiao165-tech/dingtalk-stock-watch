"""修复 macOS 上 Python 未信任系统 CA 导致的 SSL 校验失败。"""
import os


def ensure_ssl_certificates() -> None:
    try:
        import certifi

        bundle = certifi.where()
        os.environ.setdefault("SSL_CERT_FILE", bundle)
        os.environ.setdefault("REQUESTS_CA_BUNDLE", bundle)
    except ImportError:
        pass
