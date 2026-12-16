from django.test import TestCase
from django.urls import reverse

from toner.models import Impressora, ModeloToner, Suprimento


class PainelTVTests(TestCase):
    def setUp(self):
        self.imp_ok = Impressora.objects.create(
            nome="TI-01", ip="10.0.0.1", setor="TI", online=True, ativa=True
        )
        Suprimento.objects.create(
            impressora=self.imp_ok, nome="Preto", cor="preto", percentual=80
        )

        self.imp_crit = Impressora.objects.create(
            nome="FIN-01", ip="10.0.0.2", setor="Financeiro", online=True, ativa=True
        )
        Suprimento.objects.create(
            impressora=self.imp_crit, nome="Preto", cor="preto", percentual=10
        )

        self.imp_off = Impressora.objects.create(
            nome="RH-01",
            ip="10.0.0.3",
            setor="RH",
            online=False,
            ativa=True,
            ultimo_erro="Timeout SNMP",
        )

        self.imp_inativa = Impressora.objects.create(
            nome="OLD-01", ip="10.0.0.4", setor="Arquivo", online=True, ativa=False
        )

        ModeloToner.objects.create(nome="HP 58X", cor="preto", estoque=1, estoque_minimo=2)
        ModeloToner.objects.create(nome="Brother TN", cor="preto", estoque=5, estoque_minimo=2)

    def test_painel_tv_renderiza(self):
        resp = self.client.get(reverse("painel_tv"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Toner // Monitor")
        self.assertContains(resp, "tv-initial-data")

    def test_painel_tv_dados_json(self):
        resp = self.client.get(reverse("painel_tv_dados"))
        self.assertEqual(resp.status_code, 200)
        data = resp.json()

        self.assertEqual(data["resumo"]["total"], 3)
        self.assertEqual(data["resumo"]["ok"], 1)
        self.assertEqual(data["resumo"]["criticos"], 1)
        self.assertEqual(data["resumo"]["offline"], 1)
        self.assertEqual(data["resumo"]["estoque_baixo"], 1)

        # Offline deve vir antes de crítico na lista de atenção imediata
        nomes_atencao = [item["nome"] for item in data["atencao"]]
        self.assertEqual(nomes_atencao, ["RH-01", "FIN-01"])

        # Impressora inativa não entra no mosaico
        nomes_mosaico = {item["nome"] for item in data["mosaico"]}
        self.assertEqual(nomes_mosaico, {"TI-01", "FIN-01", "RH-01"})

        # Apenas toners abaixo ou igual ao mínimo
        self.assertEqual([t["nome"] for t in data["toners_baixos"]], ["HP 58X"])
