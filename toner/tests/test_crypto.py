from django.test import TestCase
from toner.crypto import decrypt_credential, encrypt_credential
from toner.models import Impressora


class CryptoTestCase(TestCase):
    def test_encrypt_and_decrypt(self):
        original = "senha_secreta_123"
        encrypted = encrypt_credential(original)

        self.assertNotEqual(original, encrypted)
        self.assertTrue(encrypted.startswith("enc:"))

        decrypted = decrypt_credential(encrypted)
        self.assertEqual(decrypted, original)

    def test_idempotent_encryption(self):
        original = "comunidade_corporativa"
        enc1 = encrypt_credential(original)
        enc2 = encrypt_credential(enc1)
        self.assertEqual(enc1, enc2)

    def test_legacy_plaintext_compatibility(self):
        legacy = "public"
        self.assertEqual(decrypt_credential(legacy), "public")

    def test_empty_and_none(self):
        self.assertEqual(encrypt_credential(""), "")
        self.assertEqual(decrypt_credential(""), "")
        self.assertEqual(encrypt_credential(None), "")
        self.assertEqual(decrypt_credential(None), "")

    def test_impressora_model_saves_encrypted_credentials(self):
        imp = Impressora.objects.create(
            nome="Impressora Financeiro",
            ip="192.168.1.50",
            setor="Financeiro",
            snmp_versao="v3",
            community="custom_comm",
            snmp_usuario="admin_snmp",
            snmp_nivel_seguranca="authPriv",
            snmp_auth_protocolo="SHA",
            snmp_auth_senha="minha_auth_key",
            snmp_priv_protocolo="AES",
            snmp_priv_senha="minha_priv_key",
        )

        imp.refresh_from_db()

        # Verifica que no banco os campos estão cifrados
        self.assertTrue(imp.community.startswith("enc:"))
        self.assertTrue(imp.snmp_auth_senha.startswith("enc:"))
        self.assertTrue(imp.snmp_priv_senha.startswith("enc:"))

        # Verifica que os métodos auxiliares retornam o valor decifrado
        self.assertEqual(imp.obter_community(), "custom_comm")
        self.assertEqual(imp.obter_auth_senha(), "minha_auth_key")
        self.assertEqual(imp.obter_priv_senha(), "minha_priv_key")
