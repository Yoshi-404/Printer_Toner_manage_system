from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import F
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

import threading
from .coletor import coletar_todas
from .models import Impressora, Leitura, ModeloToner, Suprimento, Troca


def ti_required(view):
    """Acesso liberado a todos (login e grupo de TI removidos)."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        return view(request, *args, **kwargs)
    return wrapper


def _status_impressora(imp, limite):
    """Classifica o status operacional da impressora para o painel TV."""
    if not imp.online:
        return "off"
    pior = imp.pior_nivel
    if pior is None:
        return "nd"
    if pior <= limite:
        return "crit"
    if pior <= limite * 2:
        return "warn"
    return "ok"


def _montar_dados_tv():
    """Agrega os dados em tempo real para o painel NOC/TV."""
    limite = settings.TONER_LIMITE_ALERTA
    impressoras = list(Impressora.objects.filter(ativa=True).prefetch_related("suprimentos"))

    mosaico = []
    atencao = []
    contadores = {"ok": 0, "warn": 0, "crit": 0, "off": 0, "nd": 0}
    coletas = []

    for imp in impressoras:
        status = _status_impressora(imp, limite)
        contadores[status] += 1
        if imp.ultima_coleta:
            coletas.append(imp.ultima_coleta)

        pior = imp.pior_nivel
        url = reverse("impressora", args=[imp.pk])
        mosaico.append({
            "id": imp.pk,
            "nome": imp.nome,
            "setor": imp.setor,
            "online": imp.online,
            "pior_nivel": pior,
            "status": status,
            "url": url,
        })

        if status in ("off", "crit", "warn"):
            suprimentos = []
            for sup in imp.suprimentos.all():
                dias = sup.previsao_dias() if sup.classe in ("crit", "warn") else None
                suprimentos.append({
                    "nome": sup.nome,
                    "cor": sup.cor,
                    "percentual": sup.percentual,
                    "classe": sup.classe,
                    "previsao_dias": dias,
                })
            atencao.append({
                "id": imp.pk,
                "nome": imp.nome,
                "setor": imp.setor,
                "ip": imp.ip,
                "modelo": f"{imp.marca} {imp.modelo}".strip(),
                "online": imp.online,
                "ultimo_erro": imp.ultimo_erro,
                "ultima_coleta": timezone.localtime(imp.ultima_coleta).strftime("%d/%m %H:%M") if imp.ultima_coleta else "nunca",
                "status": status,
                "pior_nivel": pior,
                "url": url,
                "suprimentos": suprimentos,
            })

    prioridade = {"off": 0, "crit": 1, "warn": 2}
    atencao.sort(key=lambda item: (
        prioridade.get(item["status"], 9),
        item["pior_nivel"] if item["pior_nivel"] is not None else -1,
        item["nome"],
    ))

    toners_baixos = [
        {"nome": t.nome, "cor": t.cor, "estoque": t.estoque, "estoque_minimo": t.estoque_minimo}
        for t in ModeloToner.objects.all() if t.baixo
    ]

    ultima_coleta = timezone.localtime(max(coletas)).strftime("%d/%m %H:%M") if coletas else "nunca"

    return {
        "resumo": {
            "total": len(impressoras),
            "ok": contadores["ok"],
            "atencao": contadores["warn"],
            "criticos": contadores["crit"],
            "offline": contadores["off"],
            "estoque_baixo": len(toners_baixos),
        },
        "atencao": atencao,
        "mosaico": mosaico,
        "toners_baixos": toners_baixos,
        "ultima_coleta": ultima_coleta,
        "atualizado_em": timezone.localtime().strftime("%H:%M:%S"),
        "limite": limite,
    }


@ti_required
def painel_tv(request):
    return render(request, "toner/painel_tv.html", {"dados": _montar_dados_tv()})


@ti_required
def painel_tv_dados(request):
    return JsonResponse(_montar_dados_tv())


@ti_required
def dashboard(request):
    setor = request.GET.get("setor", "")
    so_criticos = request.GET.get("criticos") == "1"
    todas = Impressora.objects.filter(ativa=True).prefetch_related("suprimentos")
    lista = [i for i in todas if not setor or i.setor == setor]
    lim = settings.TONER_LIMITE_ALERTA
    criticos = [i for i in lista if i.pior_nivel is not None and i.pior_nivel <= lim]
    resumo = {
        "total": len(lista),
        "offline": sum(1 for i in lista if not i.online),
        "criticos": len(criticos),
        "estoque_baixo": sum(1 for t in ModeloToner.objects.all() if t.baixo),
    }
    if so_criticos:
        lista = criticos
    lista.sort(key=lambda i: (i.pior_nivel is None, i.pior_nivel if i.pior_nivel is not None else 0))
    return render(request, "toner/dashboard.html", {
        "impressoras": lista, "resumo": resumo, "limite": lim,
        "setores": sorted({i.setor for i in todas}), "setor": setor, "so_criticos": so_criticos,
    })


@ti_required
def impressora(request, pk):
    imp = get_object_or_404(Impressora.objects.prefetch_related("suprimentos"), pk=pk)
    toners = ModeloToner.objects.filter(impressoras=imp) or ModeloToner.objects.all()
    return render(request, "toner/impressora.html", {
        "imp": imp, "toners": toners,
        "leituras": Leitura.objects.filter(suprimento__impressora=imp).select_related("suprimento")[:40],
        "trocas": imp.trocas.select_related("suprimento", "toner", "usuario")[:20],
    })


@ti_required
@require_POST
def registrar_troca(request, pk):
    imp = get_object_or_404(Impressora, pk=pk)
    sup = Suprimento.objects.filter(pk=request.POST.get("suprimento"), impressora=imp).first()
    toner = ModeloToner.objects.filter(pk=request.POST.get("toner")).first()
    usuario = request.user if request.user.is_authenticated else None
    Troca.objects.create(impressora=imp, suprimento=sup, toner=toner, usuario=usuario,
                         observacao=request.POST.get("observacao", "")[:200])
    if toner:
        if toner.estoque > 0:
            ModeloToner.objects.filter(pk=toner.pk).update(estoque=F("estoque") - 1)
        else:
            messages.warning(request, f"Estoque de {toner.nome} já estava zerado.")
    messages.success(request, "Troca registrada.")
    return redirect("impressora", pk=pk)


@ti_required
def estoque(request):
    if request.method == "POST":
        t = get_object_or_404(ModeloToner, pk=request.POST.get("toner"))
        try:
            qtd = int(request.POST.get("quantidade", 0))
        except ValueError:
            qtd = 0
        if qtd > 0:
            ModeloToner.objects.filter(pk=t.pk).update(estoque=F("estoque") + qtd)
            messages.success(request, f"+{qtd} em {t.nome}.")
        return redirect("estoque")
    return render(request, "toner/estoque.html", {"toners": ModeloToner.objects.prefetch_related("impressoras")})


@ti_required
@require_POST
def coletar_agora(request):
    threading.Thread(target=coletar_todas, kwargs={"demo": settings.TONER_DEMO}).start()
    messages.success(request, "A coleta foi iniciada em segundo plano! A página será atualizada com os novos dados em instantes.")
    return redirect("dashboard")
