import base64
import hashlib
import logging
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings

log = logging.getLogger("toner")

_PREFIX = "enc:"


def _get_fernet_key() -> bytes:
    """Retorna uma chave Fernet de 32 bytes URL-safe base64.
    Usa SNMP_ENCRYPTION_KEY se configurada; caso contrário,
    deriva deterministicamente a partir de SECRET_KEY com PBKDF2."""
    custom_key = getattr(settings, "SNMP_ENCRYPTION_KEY", "")
    if custom_key:
        try:
            # Valida se a chave fornecida é válida para Fernet
            key_bytes = custom_key.strip().encode("utf-8")
            Fernet(key_bytes)
            return key_bytes
        except Exception:
            log.warning("SNMP_ENCRYPTION_KEY inválida fornecida. Recorrendo à derivação via SECRET_KEY.")

    secret = getattr(settings, "SECRET_KEY", "fallback-secret-key").encode("utf-8")
    salt = b"toner-snmp-credential-salt-v1"
    derived = hashlib.pbkdf2_hmac("sha256", secret, salt, iterations=100_000)
    return base64.urlsafe_b64encode(derived)


def encrypt_credential(plain_text: str) -> str:
    """Cifra uma credencial (community ou senha SNMP).
    Se já estiver cifrada ou vazia, retorna sem alterar."""
    if not plain_text:
        return ""
    if plain_text.startswith(_PREFIX):
        return plain_text
    try:
        f = Fernet(_get_fernet_key())
        token = f.encrypt(plain_text.encode("utf-8")).decode("utf-8")
        return f"{_PREFIX}{token}"
    except Exception as e:
        log.error(f"Erro ao criptografar credencial: {e}")
        return plain_text


def decrypt_credential(cipher_text: str) -> str:
    """Decifra uma credencial armazenada no banco.
    Se não contiver o prefixo 'enc:', assume texto plano (legado) e retorna o valor."""
    if not cipher_text:
        return ""
    if not cipher_text.startswith(_PREFIX):
        return cipher_text
    token = cipher_text[len(_PREFIX):].encode("utf-8")
    try:
        f = Fernet(_get_fernet_key())
        return f.decrypt(token).decode("utf-8")
    except (InvalidToken, Exception) as e:
        log.error(f"Erro ao decifrar credencial: {e}")
        return ""
