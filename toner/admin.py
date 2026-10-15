from django import forms
from django.contrib import admin
from .models import Impressora, Leitura, ModeloToner, Suprimento, Troca


class ImpressoraAdminForm(forms.ModelForm):
    snmp_auth_senha = forms.CharField(
        label="Senha de Autenticação (Auth)",
        widget=forms.PasswordInput(render_value=False),
        required=False,
        help_text="Utilizado em SNMPv3 (authNoPriv ou authPriv). Deixe em branco para manter a senha existente."
    )
    snmp_priv_senha = forms.CharField(
        label="Senha de Privacidade (Priv)",
        widget=forms.PasswordInput(render_value=False),
        required=False,
        help_text="Utilizado em SNMPv3 (authPriv). Deixe em branco para manter a senha existente."
    )

    class Meta:
        model = Impressora
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            # Exibe a community legível para edição amigável
            self.initial["community"] = self.instance.obter_community()

    def clean(self):
        cleaned_data = super().clean()
        instance = getattr(self, "instance", None)
        # Se for edição e a senha não foi informada novamente, mantém a cifrada já salva
        if instance and instance.pk:
            if not cleaned_data.get("snmp_auth_senha"):
                cleaned_data["snmp_auth_senha"] = instance.snmp_auth_senha
            if not cleaned_data.get("snmp_priv_senha"):
                cleaned_data["snmp_priv_senha"] = instance.snmp_priv_senha
        return cleaned_data


class SuprimentoInline(admin.TabularInline):
    model = Suprimento
    extra = 0
    readonly_fields = ("nome", "cor", "percentual", "atualizado", "alertado")
    can_delete = False


@admin.register(Impressora)
class ImpressoraAdmin(admin.ModelAdmin):
    form = ImpressoraAdminForm
    list_display = ("nome", "ip", "setor", "marca", "modelo", "snmp_versao", "ativa", "online", "ultima_coleta")
    list_filter = ("setor", "marca", "snmp_versao", "ativa", "online")
    search_fields = ("nome", "ip", "setor", "modelo")
    inlines = [SuprimentoInline]
    readonly_fields = ("marca", "modelo", "contador_paginas", "online", "ultima_coleta", "ultimo_erro")

    fieldsets = (
        ("Configuração Principal", {
            "fields": ("nome", "ip", "setor", "ativa"),
            "description": "Identificação e localização da impressora na rede."
        }),
        ("Comunicação e Protocolo SNMP", {
            "fields": (
                "snmp_versao",
                "community",
                "snmp_usuario",
                "snmp_nivel_seguranca",
                "snmp_auth_protocolo",
                "snmp_auth_senha",
                "snmp_priv_protocolo",
                "snmp_priv_senha",
            ),
            "description": "Suporte a SNMPv1, v2c e v3 com credenciais protegidas e criptografadas."
        }),
        ("Dados Extraídos Automaticamente", {
            "fields": ("marca", "modelo", "contador_paginas"),
            "description": "Preenchidos automaticamente pela coleta SNMP periódica."
        }),
        ("Monitoramento e Diagnóstico", {
            "fields": ("online", "ultima_coleta", "ultimo_erro"),
            "classes": ("collapse",)
        }),
    )


@admin.register(ModeloToner)
class ModeloTonerAdmin(admin.ModelAdmin):
    list_display = ("nome", "cor", "estoque", "estoque_minimo")
    list_editable = ("estoque", "estoque_minimo")
    filter_horizontal = ("impressoras",)


@admin.register(Troca)
class TrocaAdmin(admin.ModelAdmin):
    list_display = ("data", "impressora", "suprimento", "toner", "usuario", "automatica")
    list_filter = ("automatica", "impressora__setor")
    date_hierarchy = "data"


admin.site.register(Leitura)
