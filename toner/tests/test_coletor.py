from unittest.mock import patch
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from toner.coletor import coletar_todas, dados_demo, detectar_cor, salvar
from toner.models import Impressora, Leitura, Suprimento


class ColetorTestCase(TestCase):
    def test_detectar_cor(self):
        self.assertEqual(detectar_cor("Black Toner Cartridge"), "preto")
        self.assertEqual(detectar_cor("Toner Preto"), "preto")
        self.assertEqual(detectar_cor("Cyan Toner"), "ciano")
        self.assertEqual(detectar_cor("Cartucho Amarelo"), "amarelo")
        self.assertEqual(detectar_cor("Magenta Toner Extra"), "magenta")
        self.assertEqual(detectar_cor("Unidade de Imagem"), "outro")

    def test_salvar_sucesso(self):
        imp = Impressora.objects.create(
            nome="Impressora RH",
            ip="192.168.1.15",
            setor="RH",
        )
        agora = timezone.now()
        dados = {
            "modelo": "Brother DCP-L5652DN Series",
            "paginas": 15400,
            "suprimentos": [
                {"nome": "Black Toner TN-3472", "percentual": 45},
            ],
        }

        salvar(imp, dados, erro=None, agora=agora)
        imp.refresh_from_db()

        self.assertTrue(imp.online)
        self.assertEqual(imp.ultimo_erro, "")
        self.assertEqual(imp.modelo, "Brother DCP-L5652DN Series")
        self.assertEqual(imp.marca, "Brother")
        self.assertEqual(imp.contador_paginas, 15400)
        self.assertEqual(imp.ultima_coleta, agora)

        sup = Suprimento.objects.get(impressora=imp, nome="Black Toner TN-3472")
        self.assertEqual(sup.percentual, 45)
        self.assertEqual(sup.cor, "preto")
        self.assertEqual(sup.atualizado, agora)

        leitura = Leitura.objects.filter(suprimento=sup).first()
        self.assertIsNotNone(leitura)
        self.assertEqual(leitura.percentual, 45)
        self.assertEqual(leitura.paginas, 15400)

    def test_salvar_com_erro(self):
        imp = Impressora.objects.create(
            nome="Impressora Offline",
            ip="192.168.1.99",
            setor="Almoxarifado",
            online=True,
        )
        agora = timezone.now()
        salvar(imp, None, erro="Host unreachable", agora=agora)
        imp.refresh_from_db()

        self.assertFalse(imp.online)
        self.assertEqual(imp.ultimo_erro, "Host unreachable")
        self.assertEqual(imp.ultima_coleta, agora)

    @patch("toner.coletor.ler_impressora")
    def test_coletar_todas(self, mock_ler):
        mock_ler.return_value = {
            "modelo": "HP LaserJet Pro",
            "paginas": 8000,
            "suprimentos": [{"nome": "Black Cartridge", "percentual": 70}],
        }

        imp_ativa = Impressora.objects.create(
            nome="Ativa", ip="192.168.1.101", setor="Diretoria", ativa=True
        )
        imp_inativa = Impressora.objects.create(
            nome="Inativa", ip="192.168.1.102", setor="Depósito", ativa=False
        )

        ok, falhas = coletar_todas(demo=False)
        self.assertEqual(ok, 1)
        self.assertEqual(falhas, 0)

        imp_ativa.refresh_from_db()
        self.assertTrue(imp_ativa.online)

        # A inativa não deve ter sido consultada
        imp_inativa.refresh_from_db()
        self.assertIsNone(imp_inativa.ultima_coleta)

    def test_dados_demo(self):
        imp = Impressora.objects.create(
            nome="Demo Printer",
            ip="10.0.0.1",
            setor="Testes",
            modelo="Color Printer Test",
        )
        dados = dados_demo(imp)
        self.assertIn("suprimentos", dados)
        self.assertGreater(len(dados["suprimentos"]), 0)
        self.assertIsNotNone(dados["paginas"])

    def test_management_command_coletar_toner(self):
        Impressora.objects.create(
            nome="Demo Command",
            ip="10.0.0.2",
            setor="Testes",
            modelo="HP Mono",
            ativa=True,
        )
        # Executa em modo demo para não chamar SNMP real
        call_command("coletar_toner", demo=True)
