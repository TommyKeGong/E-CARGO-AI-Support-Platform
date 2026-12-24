"""Fictional local certificates and operator files. Never save private keys in receipts."""

from __future__ import annotations

import ipaddress
import json
import ssl
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from app.evidence import managed_runtime as runtime

ROLE = "mcp_managed_reader_fixture"
DB = "mcp_managed_pilot_fixture"
RESOURCE_CLIENT = "fixture-resource-verifier"
CLIENTS = ["client-a", "client-b"]
MAP = {"bindings": [
    {"subject": "alice", "client_id": "client-a", "principal": "reader-a"},
    {"subject": "alice", "client_id": "client-b", "principal": "reader-a"},
    {"subject": "bob", "client_id": "client-a", "principal": "reader-b"},
]}


def write(path, doc):
    stage = path.with_name(path.name + ".next")
    stage.write_text(json.dumps(doc, sort_keys=True), encoding="utf-8")
    stage.chmod(0o600)
    stage.replace(path)


def cert_name(label):
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, label)])


def create_ca(label):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = cert_name(label)
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name).issuer_name(name).public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(hours=1))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(x509.KeyUsage(
            digital_signature=True, content_commitment=False, key_encipherment=False,
            data_encipherment=False, key_agreement=False, key_cert_sign=True,
            crl_sign=True, encipher_only=None, decipher_only=None
        ), critical=True)
        .sign(key, hashes.SHA256())
    )
    return key, cert


def create_leaf(root, name, ca_key, ca):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(cert_name(name)).issuer_name(ca.subject).public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(minutes=45))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.SubjectAlternativeName([
            x509.IPAddress(ipaddress.IPv4Address("127.0.0.1"))
        ]), critical=False)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .add_extension(x509.KeyUsage(
            digital_signature=True, content_commitment=False, key_encipherment=True,
            data_encipherment=False, key_agreement=False, key_cert_sign=False,
            crl_sign=False, encipher_only=None, decipher_only=None
        ), critical=True)
        .sign(ca_key, hashes.SHA256())
    )
    leaf, key_path = root / (name + ".pem"), root / (name + "-key.pem")
    leaf.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption()
    ))
    leaf.chmod(0o600)
    key_path.chmod(0o600)
    return leaf, key_path


def setup(root, resource_port=28761, issuer_port=28762):
    root.mkdir(mode=0o700, exist_ok=True)
    root.chmod(0o700)
    ca_key, ca = create_ca("Fictional managed trial CA")
    _, wrong = create_ca("Fictional independent wrong CA")
    for filename, cert in (("issuer-ca.pem", ca), ("wrong-ca.pem", wrong)):
        path = root / filename
        path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        path.chmod(0o600)
    resource_cert, resource_key = create_leaf(root, "resource", ca_key, ca)
    issuer_cert, issuer_key = create_leaf(root, "authority", ca_key, ca)
    doc = {
        "profile": runtime.PROFILE, "recipient_profile": runtime.RECIPIENT,
        "retrieval_mode": "bm25", "resource": f"https://127.0.0.1:{resource_port}/mcp",
        "issuer": f"https://127.0.0.1:{issuer_port}/issuer",
        "introspection_endpoint": f"https://127.0.0.1:{issuer_port}/issuer/introspect",
        "introspection_client_id": RESOURCE_CLIENT, "clients": CLIENTS,
        "reader_map": "readers.json", "issuer_ca": "issuer-ca.pem",
        "server_certificate": resource_cert.name, "server_private_key": resource_key.name,
        "db_role": ROLE, "db_name": DB,
    }
    write(root / "readers.json", MAP)
    config = root / "candidate.json"
    write(config, doc)
    return config, doc, issuer_cert, issuer_key


def client_context(root):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_verify_locations(cafile=str(root / "issuer-ca.pem"))
    return ctx
