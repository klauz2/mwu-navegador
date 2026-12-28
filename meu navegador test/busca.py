# -*- coding: utf-8 -*-
"""
busca.py: lógica de pesquisa e de segurança do Dark Browser (sem interface).

Fica separado do app.py para ser fácil de estudar e de testar. Faz o mesmo
que o script.js da versão web: decide se o que foi digitado é um site ou
uma pesquisa, valida endereços e recusa protocolos perigosos.
"""

import re
from urllib.parse import quote, urlsplit

# Mecanismos de pesquisa: chave -> (nome exibido, começo do link de busca)
MOTORES = {
    "google": ("Google", "https://www.google.com/search?q="),
    "bing": ("Microsoft Bing", "https://www.bing.com/search?q="),
    "duck": ("DuckDuckGo", "https://duckduckgo.com/?q="),
    "yahoo": ("Yahoo", "https://search.yahoo.com/search?p="),
    "brave": ("Brave Search", "https://search.brave.com/search?q="),
    "ecosia": ("Ecosia", "https://www.ecosia.org/search?q="),
    "qwant": ("Qwant", "https://www.qwant.com/?q="),
    "yandex": ("Yandex", "https://yandex.com/search/?text="),
}

TAMANHO_MAXIMO = 2048

# "algo:" no começo do texto, MENOS quando é porta ("site.com:8080")
_PROTOCOLO = re.compile(r"^[a-z][a-z0-9+.\-]*:(?!\d+([/?#]|$))", re.I)
_HTTP = re.compile(r"^https?://", re.I)
_SITE = re.compile(
    r"^(https?://)?(localhost|[a-z0-9-]+(\.[a-z0-9-]+)+)(:\d{1,5})?([/?#].*)?$",
    re.I,
)
_IPV4 = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")
_INICIO_HOST = re.compile(r"^(?:https?://)?([^/:?#]+)", re.I)
_DOMINIO = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)+$")


def eh_local(host):
    """localhost e endereços IP não têm certificado HTTPS comum."""
    host = (host or "").lower()
    return host == "localhost" or bool(_IPV4.match(host))


def parece_site(texto):
    """True se o texto tem cara de endereço (e não de pesquisa)."""
    if " " in texto or len(texto) > TAMANHO_MAXIMO:
        return False

    achou = _SITE.match(texto)
    if not achou:
        return False

    host = achou.group(2).lower()

    if eh_local(host):
        return True

    # "3.14" tem ponto, mas é um número, não um site
    return not host.rsplit(".", 1)[-1].isdigit()


def validar_endereco(texto):
    """Devolve o endereço completo e seguro, ou None se for recusado."""
    if len(texto) > TAMANHO_MAXIMO:
        return None

    # Recusa javascript:, file:, data:, ftp:, mailto:...
    if _PROTOCOLO.match(texto) and not _HTTP.match(texto):
        return None

    destino = texto

    if not _HTTP.match(destino):
        achou = _INICIO_HOST.match(destino)
        host = achou.group(1) if achou else ""
        esquema = "http://" if eh_local(host) else "https://"
        destino = esquema + destino

    try:
        partes = urlsplit(destino)
        host = partes.hostname
        partes.port  # levanta ValueError se a porta for inválida
    except ValueError:
        return None

    if partes.scheme not in ("http", "https") or not host:
        return None

    # Endereços com usuário e senha embutidos ("https://banco.com@site.mal")
    # são um truque comum de golpe: recusados.
    if partes.username or partes.password:
        return None

    if not eh_local(host) and "." not in host:
        return None

    return partes.geturl()


def resolver_entrada(texto, motor="google"):
    """
    Decide o que fazer com o que foi digitado na barra de endereços.

    Devolve (url, erro):
      (None, None)   texto vazio
      (url, None)    abrir esta url
      (None, "...")  mostrar este erro
    """
    texto = (texto or "").strip()

    if not texto:
        return None, None

    if parece_site(texto):
        url = validar_endereco(texto)

        if url is None:
            return None, "Endereço inválido ou não permitido."

        return url, None

    if motor not in MOTORES:
        return None, "Mecanismo de pesquisa inválido."

    return MOTORES[motor][1] + quote(texto[:TAMANHO_MAXIMO], safe=""), None


def nivel_seguranca(url):
    """'seguro' (https), 'inseguro' (http) ou 'neutro' (outras páginas)."""
    esquema = urlsplit(url or "").scheme.lower()

    if esquema == "https":
        return "seguro"

    if esquema == "http":
        return "inseguro"

    return "neutro"


def pode_atualizar_para_https(host):
    """Só sites normais são atualizados de http para https."""
    return bool(host) and not eh_local(host)


def ler_lista_bloqueio(texto):
    """Lê o arquivo bloqueados.txt: um domínio por linha, # para comentários."""
    bloqueados = set()

    for linha in (texto or "").splitlines():
        linha = linha.split("#", 1)[0].strip().lower()

        if linha and _DOMINIO.match(linha):
            bloqueados.add(linha)

    return bloqueados


def host_bloqueado(host, bloqueados):
    """True se o host (ou um domínio acima dele) está na lista de bloqueio."""
    partes = (host or "").lower().strip(".").split(".")

    for i in range(len(partes)):
        if ".".join(partes[i:]) in bloqueados:
            return True

    return False
