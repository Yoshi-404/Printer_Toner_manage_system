import subprocess
from unittest.mock import MagicMock, patch
from django.test import TestCase

from toner.models import Impressora
from toner.snmp import (
    OID_MAX,
    OID_MODELO,
    OID_NIVEL,
    OID_NOME,
    OID_PAGINAS,
    SNMPError,
    _build_snmp_args,
    _int,
    _walk,
    ler_impressora,
    ler_proprietario_brother,
)


class SNMPTestCase(TestCase):
    def test_build_snmp_args_v2c(self):
        cmd = _build_snmp_args("192.168.1.10", "1.3.6.1.2.1.1.1.0", versao="v2c", community="public")
        self.assertIn("-v2c", cmd)
        self.assertIn("-c", cmd)
        self.assertIn("public", cmd)
        self.assertIn("192.168.1.10", cmd)
        self.assertIn("1.3.6.1.2.1.1.1.0", cmd)

    def test_build_snmp_args_v1(self):
        cmd = _build_snmp_args("192.168.1.10", "1.3.6.1.2.1.1.1.0", versao="v1", community="private")
        self.assertIn("-v1", cmd)
        self.assertIn("private", cmd)

    def test_build_snmp_args_v3_auth_priv(self):
        cmd = _build_snmp_args(
            "192.168.1.10", "1.3.6.1.2.1.1.1.0",
            versao="v3",
            usuario="usr_snmp",
            nivel_seguranca="authPriv",
            auth_proto="SHA",
            auth_pass="authPass123",
            priv_proto="AES",
            priv_pass="privPass123",
        )
        self.assertIn("-v3", cmd)
        self.assertIn("-u", cmd)
        self.assertIn("usr_snmp", cmd)
        self.assertIn("-l", cmd)
        self.assertIn("authPriv", cmd)
        self.assertIn("-a", cmd)
        self.assertIn("SHA", cmd)
        self.assertIn("-A", cmd)
        self.assertIn("authPass123", cmd)
        self.assertIn("-x", cmd)
        self.assertIn("AES", cmd)
        self.assertIn("-X", cmd)
        self.assertIn("privPass123", cmd)

    def test_int_helper(self):
        self.assertEqual(_int("123"), 123)
        self.assertEqual(_int(456), 456)
        self.assertIsNone(_int("invalido"))
        self.assertIsNone(_int(None))

    @patch("subprocess.run")
    def test_walk_success(self, mock_run):
        mock_run.return_value = MagicMock(
            returncode=0,
            stdout='"Black Toner"\n"Cyan Toner"\n',
            stderr="",
        )
        res = _walk("192.168.1.10", "public", OID_NOME)
        self.assertEqual(res, ["Black Toner", "Cyan Toner"])

    @patch("subprocess.run")
    def test_walk_not_installed(self, mock_run):
        mock_run.side_effect = FileNotFoundError
        with self.assertRaises(SNMPError) as ctx:
            _walk("192.168.1.10", "public", OID_NOME)
        self.assertIn("snmpwalk não instalado", str(ctx.exception))

    @patch("subprocess.run")
    def test_walk_timeout(self, mock_run):
        mock_run.side_effect = subprocess.TimeoutExpired(cmd="snmpwalk", timeout=4)
        with self.assertRaises(SNMPError) as ctx:
            _walk("192.168.1.10", "public", OID_NOME)
        self.assertIn("tempo esgotado", str(ctx.exception))

    @patch("subprocess.run")
    def test_walk_nonzero_exit(self, mock_run):
        mock_run.return_value = MagicMock(
            returncode=1,
            stdout="",
            stderr="Timeout: No Response from 192.168.1.10",
        )
        with self.assertRaises(SNMPError) as ctx:
            _walk("192.168.1.10", "public", OID_NOME)
        self.assertIn("Timeout", str(ctx.exception))

    @patch("subprocess.run")
    def test_ler_proprietario_brother_parses_hex(self, mock_run):
        # 6f (black) com valor 00001f40 (8000 -> 80.00%)
        # 70 (cyan) com valor 000009c4 (2500 -> 25.00%)
        # Total de cada chunk: 2 bytes código + 4 bytes reserv + 8 bytes valor = 14 chars
        chunk_black = "6f000000001f40"
        chunk_cyan = "700000000009c4"
        mock_run.return_value = MagicMock(
            returncode=0,
            stdout=f'"{chunk_black}{chunk_cyan}"',
            stderr="",
        )
        sups = ler_proprietario_brother("192.168.1.20", "public")
        self.assertEqual(sups.get("black"), 80)
        self.assertEqual(sups.get("cyan"), 25)

    @patch("toner.snmp._walk")
    @patch("toner.snmp.ler_proprietario_brother")
    def test_ler_impressora_standard_mib(self, mock_brother, mock_walk):
        mock_brother.return_value = {}

        def side_effect(**kwargs):
            oid = kwargs.get("oid")
            if oid == OID_NOME:
                return ["Black Cartridge HP", "Cyan Cartridge HP", "Fuser Roller Unit"]
            if oid == OID_MAX:
                return ["10000", "5000", "100000"]
            if oid == OID_NIVEL:
                return ["7500", "1250", "90000"]
            if oid == OID_PAGINAS:
                return ["45210"]
            if oid == OID_MODELO:
                return ["HP LaserJet Enterprise M608"]
            return []

        mock_walk.side_effect = side_effect

        dados = ler_impressora("192.168.1.10", "public")

        self.assertEqual(dados["modelo"], "HP LaserJet Enterprise M608")
        self.assertEqual(dados["paginas"], 45210)
        # O Fuser Roller Unit deve ter sido descartado
        self.assertEqual(len(dados["suprimentos"]), 2)

        black = next(s for s in dados["suprimentos"] if "Black" in s["nome"])
        cyan = next(s for s in dados["suprimentos"] if "Cyan" in s["nome"])

        # 7500 / 10000 * 100 = 75%
        self.assertEqual(black["percentual"], 75)
        # 1250 / 5000 * 100 = 25%
        self.assertEqual(cyan["percentual"], 25)

    @patch("toner.snmp._walk")
    @patch("toner.snmp.ler_proprietario_brother")
    def test_ler_impressora_brother_minus_3_handling(self, mock_brother, mock_walk):
        mock_brother.return_value = {}

        def side_effect(**kwargs):
            oid = kwargs.get("oid")
            if oid == OID_NOME:
                return ["Brother Toner TN-B021"]
            if oid == OID_MAX:
                return ["-2"]  # mx <= 0
            if oid == OID_NIVEL:
                return ["-3"]  # -3 = nível OK/Cheio na MIB Brother
            if oid == OID_PAGINAS:
                return ["1200"]
            if oid == OID_MODELO:
                return ["Brother DCP-B7535DW"]
            return []

        mock_walk.side_effect = side_effect

        dados = ler_impressora("192.168.1.20", "public")
        self.assertEqual(dados["suprimentos"][0]["percentual"], 100)

    @patch("toner.snmp._walk")
    @patch("toner.snmp.ler_proprietario_brother")
    def test_ler_impressora_via_model_instance(self, mock_brother, mock_walk):
        mock_brother.return_value = {}
        mock_walk.side_effect = lambda **kwargs: {
            OID_NOME: ["Toner Preto"],
            OID_MAX: ["100"],
            OID_NIVEL: ["60"],
            OID_PAGINAS: ["500"],
            OID_MODELO: ["Modelo Teste"],
        }.get(kwargs.get("oid"), [])

        imp = Impressora.objects.create(
            nome="Imp Teste SNMPv3",
            ip="192.168.1.33",
            setor="TI",
            snmp_versao="v3",
            snmp_usuario="admin",
            snmp_nivel_seguranca="authNoPriv",
            snmp_auth_protocolo="SHA",
            snmp_auth_senha="segredo_auth",
        )

        dados = ler_impressora(imp)
        self.assertEqual(dados["modelo"], "Modelo Teste")
        self.assertEqual(dados["paginas"], 500)
        self.assertEqual(dados["suprimentos"][0]["percentual"], 60)
