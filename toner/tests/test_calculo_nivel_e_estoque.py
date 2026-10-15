from datetime import timedelta
from django.test import TestCase
from django.utils import timezone

from toner.coletor import salvar
from toner.models import Impressora, Leitura, ModeloToner, Suprimento, Troca


class CalculoNivelEstoqueTestCase(TestCase):
    def setUp(self):
        self.imp = Impressora.objects.create(
            nome="Impressora Suporte",
            ip="192.168.1.55",
            setor="Suporte TI",
        )
        self.toner_preto = ModeloToner.objects.create(
            nome="TN-3472 Original",
            cor="preto",
            estoque=5,
            estoque_minimo=2,
        )
        self.toner_preto.impressoras.add(self.imp)

    def test_suprimento_classe_e_limites(self):
        sup = Suprimento.objects.create(impressora=self.imp, nome="Toner", cor="preto", percentual=None)
        self.assertEqual(sup.classe, "nd")

        sup.percentual = 10  # <= 15
        self.assertEqual(sup.classe, "crit")

        sup.percentual = 20  # <= 30
        self.assertEqual(sup.classe, "warn")

        sup.percentual = 70  # > 30
        self.assertEqual(sup.classe, "ok")

    def test_pior_nivel_impressora(self):
        self.assertIsNone(self.imp.pior_nivel)

        Suprimento.objects.create(impressora=self.imp, nome="Black", cor="preto", percentual=80)
        Suprimento.objects.create(impressora=self.imp, nome="Cyan", cor="ciano", percentual=15)
        Suprimento.objects.create(impressora=self.imp, nome="Yellow", cor="amarelo", percentual=45)

        self.assertEqual(self.imp.pior_nivel, 15)

    def test_modelo_toner_estoque_baixo(self):
        toner = self.toner_preto
        self.assertEqual(toner.estoque, 5)
        self.assertFalse(toner.baixo)

        toner.estoque = 2  # == estoque_minimo
        self.assertTrue(toner.baixo)

        toner.estoque = 1  # < estoque_minimo
        self.assertTrue(toner.baixo)

        toner.estoque = 0
        self.assertTrue(toner.baixo)

    def test_previsao_dias_estimativa(self):
        sup = Suprimento.objects.create(impressora=self.imp, nome="Toner", cor="preto", percentual=50)

        # Apenas 0 ou 1 leitura -> deve retornar None
        self.assertIsNone(sup.previsao_dias())

        agora = timezone.now()
        # Leitura de 20 dias atrás com 90%
        Leitura.objects.create(suprimento=sup, percentual=90, data=agora - timedelta(days=20))
        # Leitura atual com 50%
        Leitura.objects.create(suprimento=sup, percentual=50, data=agora)

        # Consumo de 40% em 20 dias = 2% ao dia.
        # Para 50% restantes: 50 / 2 = 25 dias.
        dias = sup.previsao_dias()
        self.assertIsNotNone(dias)
        self.assertEqual(dias, 25)

    def test_troca_automatica_e_baixa_de_estoque(self):
        agora = timezone.now()
        # Estado inicial: suprimento com 10%
        sup = Suprimento.objects.create(
            impressora=self.imp, nome="Toner Preto Principal", cor="preto", percentual=10
        )

        # Próxima coleta detecta aumento expressivo para 95% (salto >= 30%)
        dados = {
            "modelo": "Impressora Suporte Teste",
            "paginas": 5000,
            "suprimentos": [{"nome": "Toner Preto Principal", "percentual": 95}],
        }

        salvar(self.imp, dados, erro=None, agora=agora)

        # Deve ter registrado troca automática
        troca = Troca.objects.filter(impressora=self.imp, suprimento=sup, automatica=True).first()
        self.assertIsNotNone(troca)
        self.assertEqual(troca.toner, self.toner_preto)

        # O estoque do toner deve ter sido reduzido de 5 para 4
        self.toner_preto.refresh_from_db()
        self.assertEqual(self.toner_preto.estoque, 4)

    def test_view_estoque_atualizacao(self):
        response = self.client.post("/estoque/", {
            "toner": self.toner_preto.pk,
            "quantidade": 3,
        })
        self.assertEqual(response.status_code, 302)
        self.toner_preto.refresh_from_db()
        self.assertEqual(self.toner_preto.estoque, 8)

    def test_view_registrar_troca_manual(self):
        sup = Suprimento.objects.create(
            impressora=self.imp, nome="Toner K", cor="preto", percentual=5
        )
        response = self.client.post(f"/impressora/{self.imp.pk}/troca/", {
            "suprimento": sup.pk,
            "toner": self.toner_preto.pk,
            "observacao": "Troca física realizada pelo técnico",
        })
        self.assertEqual(response.status_code, 302)

        self.toner_preto.refresh_from_db()
        self.assertEqual(self.toner_preto.estoque, 4)

        troca = Troca.objects.filter(impressora=self.imp, automatica=False).first()
        self.assertIsNotNone(troca)
        self.assertEqual(troca.observacao, "Troca física realizada pelo técnico")
