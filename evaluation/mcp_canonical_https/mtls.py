"""Disposable test-only upstream CA, server and client leaf; no real secrets."""
from datetime import datetime, UTC, timedelta
import ipaddress
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID,ExtendedKeyUsageOID

def credentials(folder:Path):
    now=datetime.now(UTC)
    ca_key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    ca_name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,"Disposable N2 upstream CA")])
    ca=(x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name)
        .public_key(ca_key.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(now-timedelta(minutes=1)).not_valid_after(now+timedelta(minutes=30))
        .add_extension(x509.BasicConstraints(ca=True,path_length=0),critical=True)
        .add_extension(x509.KeyUsage(digital_signature=True,content_commitment=False,key_encipherment=False,
                                    data_encipherment=False,key_agreement=False,key_cert_sign=True,crl_sign=True,
                                    encipher_only=None,decipher_only=None),critical=True)
        .sign(ca_key,hashes.SHA256()))
    ca_file=folder/"upstream-ca.pem";ca_file.write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    result=[ca_file]
    for role,usage in (("server",ExtendedKeyUsageOID.SERVER_AUTH),("client",ExtendedKeyUsageOID.CLIENT_AUTH)):
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1" if role=="server" else "Disposable N2 proxy")])
        builder=(x509.CertificateBuilder().subject_name(name).issuer_name(ca_name)
                 .public_key(key.public_key()).serial_number(x509.random_serial_number())
                 .not_valid_before(now-timedelta(minutes=1)).not_valid_after(now+timedelta(minutes=20))
                 .add_extension(x509.BasicConstraints(ca=False,path_length=None),critical=True)
                 .add_extension(x509.ExtendedKeyUsage([usage]),critical=True))
        if role=="server":
            builder=builder.add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),critical=False)
        cert=builder.sign(ca_key,hashes.SHA256())
        certfile=folder/f"upstream-{role}.pem";keyfile=folder/f"upstream-{role}-key.pem"
        certfile.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        with keyfile.open("xb") as out:
            keyfile.chmod(0o600)
            out.write(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
        result.extend((certfile,keyfile))
    return tuple(result)
