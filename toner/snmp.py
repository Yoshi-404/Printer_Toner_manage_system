"""Leitura SNMP via Printer MIB (RFC 3805). Suporta SNMPv1, SNMPv2c e SNMPv3.
Requer o pacote 'snmp' (net-snmp) no sistema operacional."""
import subprocess

OID_NOME = "1.3.6.1.2.1.43.11.1.1.6"
OID_MAX = "1.3.6.1.2.1.43.11.1.1.8"
OID_NIVEL = "1.3.6.1.2.1.43.11.1.1.9"
OID_PAGINAS = "1.3.6.1.2.1.43.10.2.1.4.1.1"
OID_MODELO = "1.3.6.1.2.1.25.3.2.1.3.1"


class SNMPError(Exception):
    pass


def _build_snmp_args(ip, oid, versao="v2c", community="public", usuario="",
                      nivel_seguranca="noAuthNoPriv", auth_proto="SHA", auth_pass="",
                      priv_proto="AES", priv_pass="", timeout=4):
    """Constrói os argumentos da linha de comando para snmpwalk."""
    cmd = ["snmpwalk"]
    versao = (versao or "v2c").lower()

    if versao == "v3":
        cmd.extend(["-v3", "-u", usuario or "public"])
        sec_level = nivel_seguranca or "noAuthNoPriv"
        cmd.extend(["-l", sec_level])

        if sec_level in ("authNoPriv", "authPriv"):
            cmd.extend(["-a", auth_proto or "SHA", "-A", auth_pass or ""])
        if sec_level == "authPriv":
            cmd.extend(["-x", priv_proto or "AES", "-X", priv_pass or ""])
    elif versao == "v1":
        cmd.extend(["-v1", "-c", community or "public"])
    else:  # padrão v2c
        cmd.extend(["-v2c", "-c", community or "public"])

    cmd.extend(["-Oqv", "-t", str(timeout), "-r", "1", str(ip), str(oid)])
    return cmd


def _walk(ip, arg2="public", arg3=None, versao="v2c", usuario="",
          nivel_seguranca="noAuthNoPriv", auth_proto="SHA", auth_pass="",
          priv_proto="AES", priv_pass="", timeout=4):
    """Executa snmpwalk com suporte compatível a chamadas legadas e SNMPv3.
    Assinatura legada: _walk(ip, community, oid, timeout=4)
    Assinatura direta: _walk(ip, oid=..., versao=..., ...)"""
    if arg3 is not None and (str(arg3).startswith("1.3.") or str(arg3).startswith(".")):
        community = arg2
        oid = arg3
    elif str(arg2).startswith("1.3.") or str(arg2).startswith("."):
        oid = arg2
        community = "public"
    else:
        community = arg2
        oid = arg3 or arg2

    cmd = _build_snmp_args(
        ip=ip, oid=oid, versao=versao, community=community, usuario=usuario,
        nivel_seguranca=nivel_seguranca, auth_proto=auth_proto, auth_pass=auth_pass,
        priv_proto=priv_proto, priv_pass=priv_pass, timeout=timeout
    )

    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout * 3)
    except FileNotFoundError:
        raise SNMPError("snmpwalk não instalado (apt install snmp)")
    except subprocess.TimeoutExpired:
        raise SNMPError("tempo esgotado")

    if r.returncode != 0 or not r.stdout.strip():
        raise SNMPError((r.stderr or r.stdout or "sem resposta SNMP").strip()[:150])

    return [l.strip().strip('"') for l in r.stdout.splitlines() if l.strip()]


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def ler_proprietario_brother(ip, community="public", versao="v2c", usuario="",
                             nivel_seguranca="noAuthNoPriv", auth_proto="SHA",
                             auth_pass="", priv_proto="AES", priv_pass="", timeout=4):
    """Consulta OID proprietária da Brother para leituras de toner em hexadecimal."""
    oid = "1.3.6.1.4.1.2435.2.3.9.4.2.1.5.5.8.0"
    cmd = _build_snmp_args(
        ip=ip, oid=oid, versao=versao, community=community, usuario=usuario,
        nivel_seguranca=nivel_seguranca, auth_proto=auth_proto, auth_pass=auth_pass,
        priv_proto=priv_proto, priv_pass=priv_pass, timeout=timeout
    )
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout * 3)
    except Exception:
        return {}
    if r.returncode != 0 or not r.stdout.strip() or "No Such Object" in r.stdout:
        return {}

    hex_str = r.stdout.replace('"', '').replace('\n', '').replace('\r', '').replace(' ', '')
    chunks = [hex_str[i:i+14] for i in range(0, len(hex_str), 14) if len(hex_str[i:i+14]) == 14]

    toner_codes = {
        "6f": "black", "a1": "black",
        "70": "cyan",  "a2": "cyan",
        "71": "magenta", "a3": "magenta",
        "72": "yellow", "a4": "yellow",
    }

    brother_sups = {}
    for chunk in chunks:
        code = chunk[0:2].lower()
        if code in toner_codes:
            try:
                val_hex = chunk[6:14]
                pct = int(val_hex, 16) / 100
                brother_sups[toner_codes[code]] = round(pct)
            except ValueError:
                pass
    return brother_sups


def ler_impressora(ip_ou_instancia, community="public", **kwargs):
    """Lê os suprimentos, contador de páginas e modelo da impressora via SNMP.
    Pode receber uma instância de Impressora (modelo Django) ou um endereço IP diretamente."""
    if hasattr(ip_ou_instancia, "ip"):
        imp = ip_ou_instancia
        ip = imp.ip
        versao = imp.snmp_versao
        community = imp.obter_community()
        usuario = imp.snmp_usuario
        nivel_seguranca = imp.snmp_nivel_seguranca
        auth_proto = imp.snmp_auth_protocolo
        auth_pass = imp.obter_auth_senha()
        priv_proto = imp.snmp_priv_protocolo
        priv_pass = imp.obter_priv_senha()
    else:
        ip = ip_ou_instancia
        versao = kwargs.get("versao", "v2c")
        usuario = kwargs.get("usuario", "")
        nivel_seguranca = kwargs.get("nivel_seguranca", "noAuthNoPriv")
        auth_proto = kwargs.get("auth_proto", "SHA")
        auth_pass = kwargs.get("auth_pass", "")
        priv_proto = kwargs.get("priv_proto", "AES")
        priv_pass = kwargs.get("priv_pass", "")

    brother_extras = ler_proprietario_brother(
        ip=ip, community=community, versao=versao, usuario=usuario,
        nivel_seguranca=nivel_seguranca, auth_proto=auth_proto, auth_pass=auth_pass,
        priv_proto=priv_proto, priv_pass=priv_pass
    )

    call_walk = lambda oid: _walk(
        ip=ip, oid=oid, community=community, versao=versao, usuario=usuario,
        nivel_seguranca=nivel_seguranca, auth_proto=auth_proto, auth_pass=auth_pass,
        priv_proto=priv_proto, priv_pass=priv_pass
    )

    nomes = call_walk(OID_NOME)
    maximos = call_walk(OID_MAX)
    niveis = call_walk(OID_NIVEL)

    suprimentos = []
    for nome, mx, nv in zip(nomes, maximos, niveis):
        n_lower = nome.lower()
        if any(x in n_lower for x in ["fuser", "roller", "belt", "transfer", "retard"]):
            continue

        pct = None
        if brother_extras:
            if "black" in n_lower or ("toner" in n_lower and "cyan" not in n_lower and "magenta" not in n_lower and "yellow" not in n_lower):
                pct = brother_extras.get("black", pct)
            if "cyan" in n_lower:
                pct = brother_extras.get("cyan", pct)
            if "magenta" in n_lower:
                pct = brother_extras.get("magenta", pct)
            if "yellow" in n_lower:
                pct = brother_extras.get("yellow", pct)

        if pct is None:
            mx_int, nv_int = _int(mx), _int(nv)
            if mx_int and mx_int > 0 and nv_int is not None and nv_int >= 0:
                pct = round(nv_int / mx_int * 100)
            elif mx_int is not None and mx_int <= 0 and nv_int is not None and 0 <= nv_int <= 100:
                pct = nv_int
            elif mx_int is not None and mx_int <= 0 and nv_int == -3:
                pct = 100

        suprimentos.append({"nome": nome, "percentual": pct})

    try:
        paginas_res = call_walk(OID_PAGINAS)
        paginas = _int(paginas_res[0]) if paginas_res else None
    except SNMPError:
        paginas = None

    try:
        modelo_res = call_walk(OID_MODELO)
        modelo = modelo_res[0] if modelo_res else ""
    except SNMPError:
        modelo = ""

    return {"modelo": modelo, "paginas": paginas, "suprimentos": suprimentos}
