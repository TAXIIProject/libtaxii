from __future__ import unicode_literals

import shutil
import socket
import ssl
import subprocess
import threading

import pytest
from lxml import etree

from libtaxii.clients import VerifiableHTTPSConnection


def test_connection():
    # This is a basic test just to confirm that we pass the right arguments
    # in the right order to a (non-TAXII) HTTPS server

    conn = VerifiableHTTPSConnection("https://httpbin.org/", 443)


def _serve_once(certfile, keyfile):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(certfile, keyfile)

    def run():
        conn, _ = srv.accept()
        try:
            tls = ctx.wrap_socket(conn, server_side=True)
            tls.recv(1)
            tls.sendall(b"x")
            tls.close()
        except (ssl.SSLError, OSError):
            pass
        finally:
            srv.close()

    thread = threading.Thread(target=run)
    thread.daemon = True
    thread.start()
    return srv.getsockname()[1], thread


@pytest.fixture
def tls_server(tmp_path):
    if not hasattr(ssl, "PROTOCOL_TLS_SERVER") or shutil.which("openssl") is None:
        pytest.skip("needs openssl and ssl.PROTOCOL_TLS_SERVER")
    key = str(tmp_path / "key.pem")
    cert = str(tmp_path / "cert.pem")
    subprocess.check_call([
        "openssl", "req", "-x509", "-newkey", "rsa:2048",
        "-keyout", key, "-out", cert, "-days", "1", "-nodes",
        "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return cert, key


def test_verifiable_https_connection_connects_when_not_verifying(tls_server):
    cert, key = tls_server
    port, thread = _serve_once(cert, key)
    conn = VerifiableHTTPSConnection("localhost", port, verify_server=False)
    conn.connect()
    try:
        assert conn.sock is not None
    finally:
        conn.close()
        thread.join(5)


def test_verifiable_https_connection_verifies_server(tls_server):
    cert, key = tls_server

    port, thread = _serve_once(cert, key)
    conn = VerifiableHTTPSConnection("localhost", port, verify_server=True, ca_certs=cert)
    conn.connect()
    conn.close()
    thread.join(5)

    port, thread = _serve_once(cert, key)
    conn = VerifiableHTTPSConnection("localhost", port, verify_server=True)
    with pytest.raises(ssl.SSLError):
        conn.connect()
    conn.close()
    thread.join(5)
