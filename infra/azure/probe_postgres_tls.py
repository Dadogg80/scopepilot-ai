"""Read-only private DNS and TLS probe; no login or SQL is sent."""

import argparse
from ipaddress import ip_address
import re
import socket
import ssl
import struct


def probe(host, expected_ip):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}\.postgres\.database\.azure\.com", host):
        raise ValueError("Use the PostgreSQL server's Azure hostname.")
    expected = ip_address(expected_ip)
    if expected.version != 4 or not expected.is_private:
        raise ValueError("Use the IPv4 address of the approved private endpoint.")
    dns = {ip_address(info[4][0]) for info in socket.getaddrinfo(host, 5432, type=socket.SOCK_STREAM)}
    if dns != {expected}:
        raise RuntimeError("DNS does not resolve exclusively to the expected endpoint.")
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    with socket.create_connection((host, 5432), timeout=6) as conn:
        if ip_address(conn.getpeername()[0]) != expected:
            raise RuntimeError("Connected peer does not match the private endpoint.")
        conn.sendall(struct.pack("!II", 8, 80877103))  # PostgreSQL SSLRequest, then verified TLS only.
        if conn.recv(1) != b"S":
            raise RuntimeError("PostgreSQL did not accept TLS.")
        with context.wrap_socket(conn, server_hostname=host) as stream:
            return stream.version()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("hostname")
    parser.add_argument("endpoint_ip")
    args = parser.parse_args()
    print(f"Private DNS, endpoint address, and verified {probe(args.hostname, args.endpoint_ip)} passed.")
