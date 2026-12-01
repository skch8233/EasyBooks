import socket
_orig = socket.socket.connect
def _guard(self, addr):
    host = addr[0] if isinstance(addr, tuple) else addr
    if host not in ("127.0.0.1", "localhost", "::1") and not str(host).startswith("/"):
        raise OSError(f"NO INTERNET (blocked {host})")
    return _orig(self, addr)
socket.socket.connect = _guard
_gai = socket.getaddrinfo
def _g(host, *a, **k):
    if host not in ("127.0.0.1", "localhost", "::1", None):
        raise socket.gaierror(f"NO INTERNET (dns {host})")
    return _gai(host, *a, **k)
socket.getaddrinfo = _g
