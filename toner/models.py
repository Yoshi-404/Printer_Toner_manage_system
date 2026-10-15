from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

from .crypto import decrypt_credential, encrypt_credential

CORES = [("preto", "Preto"), ("ciano", "Ciano"), ("magenta", "Magenta"),
         ("amarelo", "Amarelo"), ("outro", "Outro")]

VERSOES_SNMP = [
    ("v2c", "SNMPv2c"),
    ("v3", "SNMPv3"),
    ("v1", "SNMPv1"),
]

NIVEIS_SEGURANCA_V3 = [
    ("noAuthNoPriv", "noAuthNoPriv (Sem autenticação / sem privacidade)"),
    ("authNoPriv", "authNoPriv (Autenticação / sem privacidade)"),
    ("authPriv", "authPriv (Autenticação e privacidade)"),
]

PROTOCOLOS_AUTH = [
    ("SHA", "SHA-1"),
    ("SHA-224", "SHA-224"),
    ("SHA-256", "SHA-256"),
    ("SHA-384", "SHA-384"),
    ("SHA-512", "SHA-512"),
    ("MD5", "MD5"),
]

PROTOCOLOS_PRIV = [
    ("AES", "AES-128"),
    ("AES-192", "AES-192"),
    ("AES-256", "AES-256"),
    ("DES", "DES"),
]


class Impressora(models.Model):
    nome = models.CharField(max_length=80)
    ip = models.GenericIPAddressField(unique=True)
    setor = models.CharField(max_length=60)
    marca = models.CharField(max_length=40, blank=True)
    modelo = models.CharField(max_length=80, blank=True)

    # Configurações SNMP (v1, v2c ou v3)
    snmp_versao = models.CharField("Versão SNMP", max_length=10, choices=VERSOES_SNMP, default="v2c")
    community = models.CharField("SNMP community (v1/v2c)", max_length=255, default="public", blank=True)

    # Campos específicos para SNMPv3
    snmp_usuario = models.CharField("Usuário SNMPv3", max_length=80, blank=True)
    snmp_nivel_seguranca = models.CharField("Nível de segurança", max_length=20, choices=NIVEIS_SEGURANCA_V3, default="noAuthNoPriv", blank=True)
    snmp_auth_protocolo = models.CharField("Protocolo autenticação (Auth)", max_length=20, choices=PROTOCOLOS_AUTH, default="SHA", blank=True)
    snmp_auth_senha = models.CharField("Senha autenticação (Auth)", max_length=255, blank=True)
    snmp_priv_protocolo = models.CharField("Protocolo privacidade (Priv)", max_length=20, choices=PROTOCOLOS_PRIV, default="AES", blank=True)
    snmp_priv_senha = models.CharField("Senha privacidade (Priv)", max_length=255, blank=True)

    ativa = models.BooleanField(default=True)
    online = models.BooleanField(default=True)
    ultima_coleta = models.DateTimeField(null=True, blank=True)
    ultimo_erro = models.CharField(max_length=200, blank=True)
    contador_paginas = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["setor", "nome"]
        verbose_name_plural = "impressoras"

    def __str__(self):
        return f"{self.nome} ({self.ip})"

    def obter_community(self):
        """Retorna a community decifrada."""
        return decrypt_credential(self.community) or "public"

    def obter_auth_senha(self):
        """Retorna a senha de autenticação SNMPv3 decifrada."""
        return decrypt_credential(self.snmp_auth_senha)

    def obter_priv_senha(self):
        """Retorna a senha de privacidade SNMPv3 decifrada."""
        return decrypt_credential(self.snmp_priv_senha)

    def save(self, *args, **kwargs):
        # Garante que credenciais nunca fiquem em texto claro no banco
        if self.community and not self.community.startswith("enc:"):
            self.community = encrypt_credential(self.community)
        if self.snmp_auth_senha and not self.snmp_auth_senha.startswith("enc:"):
            self.snmp_auth_senha = encrypt_credential(self.snmp_auth_senha)
        if self.snmp_priv_senha and not self.snmp_priv_senha.startswith("enc:"):
            self.snmp_priv_senha = encrypt_credential(self.snmp_priv_senha)
        super().save(*args, **kwargs)

    @property
    def pior_nivel(self):
        n = [s.percentual for s in self.suprimentos.all() if s.percentual is not None]
        return min(n) if n else None


class Suprimento(models.Model):
    impressora = models.ForeignKey(Impressora, on_delete=models.CASCADE, related_name="suprimentos")
    nome = models.CharField(max_length=120)
    cor = models.CharField(max_length=10, choices=CORES, default="outro")
    percentual = models.PositiveSmallIntegerField(null=True, blank=True)
    atualizado = models.DateTimeField(null=True, blank=True)
    alertado = models.BooleanField(default=False)

    class Meta:
        ordering = ["cor", "nome"]
        unique_together = [("impressora", "nome")]

    def __str__(self):
        return f"{self.impressora.nome} - {self.nome}"

    @property
    def classe(self):
        if self.percentual is None:
            return "nd"
        lim = settings.TONER_LIMITE_ALERTA
        if self.percentual <= lim:
            return "crit"
        return "warn" if self.percentual <= lim * 2 else "ok"

    def previsao_dias(self):
        """Estimativa de dias até acabar, com base no consumo dos últimos 30 dias."""
        if self.percentual is None:
            return None
        desde = timezone.now() - timedelta(days=30)
        pts = [(p, d) for p, d in self.leituras.filter(data__gte=desde)
               .order_by("data").values_list("percentual", "data") if p is not None]
        if len(pts) < 2:
            return None
        consumo = sum(max(a[0] - b[0], 0) for a, b in zip(pts, pts[1:]))
        dias = (pts[-1][1] - pts[0][1]).total_seconds() / 86400
        if consumo <= 0 or dias <= 0:
            return None
        return round(self.percentual / (consumo / dias))


class Leitura(models.Model):
    suprimento = models.ForeignKey(Suprimento, on_delete=models.CASCADE, related_name="leituras")
    percentual = models.PositiveSmallIntegerField(null=True, blank=True)
    paginas = models.PositiveIntegerField(null=True, blank=True)
    data = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-data"]


class ModeloToner(models.Model):
    nome = models.CharField("modelo do toner", max_length=80, unique=True)
    cor = models.CharField(max_length=10, choices=CORES, default="preto")
    estoque = models.PositiveIntegerField(default=0)
    estoque_minimo = models.PositiveIntegerField(default=2)
    impressoras = models.ManyToManyField(Impressora, blank=True, related_name="toners")

    class Meta:
        ordering = ["nome"]
        verbose_name = "modelo de toner"
        verbose_name_plural = "modelos de toner"

    def __str__(self):
        return self.nome

    @property
    def baixo(self):
        return self.estoque <= self.estoque_minimo


class Troca(models.Model):
    impressora = models.ForeignKey(Impressora, on_delete=models.CASCADE, related_name="trocas")
    suprimento = models.ForeignKey(Suprimento, on_delete=models.SET_NULL, null=True, blank=True)
    toner = models.ForeignKey(ModeloToner, on_delete=models.SET_NULL, null=True, blank=True)
    data = models.DateTimeField(default=timezone.now)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    automatica = models.BooleanField(default=False)
    observacao = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-data"]
        verbose_name_plural = "trocas"
