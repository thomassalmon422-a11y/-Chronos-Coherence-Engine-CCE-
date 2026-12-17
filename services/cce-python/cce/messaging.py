import base64, hashlib, os
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from .ledger import canonical

def seal_message(recipient_id, message, key_material):
    key = hashlib.sha256(key_material.encode()).digest()
    nonce = os.urandom(12); aad = recipient_id.encode()
    ciphertext = AESGCM(key).encrypt(nonce, message.encode(), aad)
    return {"recipient_id":recipient_id,"algorithm":"AES-256-GCM","nonce":base64.b64encode(nonce).decode(),"ciphertext":base64.b64encode(ciphertext).decode(),"associated_data":base64.b64encode(aad).decode()}

def signed_message_bytes(envelope):
    signed = {k:envelope[k] for k in ("sender_id","recipient_id","sequence","message_id","algorithm","nonce","ciphertext","associated_data")}
    return canonical(signed).encode()

def verify_agent_signature(envelope, public_key_b64):
    key=Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key_b64,validate=True))
    signature=base64.b64decode(envelope["signature"],validate=True)
    key.verify(signature,signed_message_bytes(envelope))

def decrypt_agent_message(envelope, key_material):
    key=hashlib.sha256(key_material.encode()).digest()
    nonce=base64.b64decode(envelope["nonce"],validate=True)
    ciphertext=base64.b64decode(envelope["ciphertext"],validate=True)
    aad=base64.b64decode(envelope["associated_data"],validate=True)
    if aad != envelope["recipient_id"].encode(): raise ValueError("recipient_binding_mismatch")
    return AESGCM(key).decrypt(nonce,ciphertext,aad).decode()
