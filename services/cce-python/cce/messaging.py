import base64, hashlib, os
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
def seal_message(recipient_id, message, key_material):
    key = hashlib.sha256(key_material.encode()).digest()
    nonce = os.urandom(12); aad = recipient_id.encode()
    ciphertext = AESGCM(key).encrypt(nonce, message.encode(), aad)
    return {"recipient_id":recipient_id,"algorithm":"AES-256-GCM","nonce":base64.b64encode(nonce).decode(),"ciphertext":base64.b64encode(ciphertext).decode(),"associated_data":base64.b64encode(aad).decode()}
