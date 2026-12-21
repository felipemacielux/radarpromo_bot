"""Mantém o IP público do servidor autorizado no Webshare.

O plano gratuito tem uma vaga só. O bot só substitui o IP que ele mesmo
conhecia como dele: autorização feita à mão nunca é apagada.
"""

import json
import logging
import os
from ipaddress import IPv4Address
from pathlib import Path
from urllib.request import Request, urlopen

from alertas import enviar_alerta
from data.models import DB_PATH_PADRAO

logger = logging.getLogger("radarpromo.webshare")
API = "https://proxy.webshare.io/api/v2/proxy/ipauthorization/"


def _ip_publico() -> str:
    # Só IPv4: o whatsmyip do Webshare poderia devolver o IPv6 do servidor.
    with urlopen("https://api.ipify.org", timeout=15) as resposta:
        return str(IPv4Address(resposta.read().decode().strip()))


def _chamar(metodo: str, rota: str = "", corpo: dict | None = None) -> dict | None:
    requisicao = Request(
        API + rota,
        method=metodo,
        data=json.dumps(corpo).encode() if corpo else None,
        headers={
            "Authorization": f"Token {os.getenv('WEBSHARE_API_KEY')}",
            "Content-Type": "application/json",
        },
    )
    with urlopen(requisicao, timeout=15) as resposta:
        dados = resposta.read()
    return json.loads(dados) if dados else None


def sincronizar_ip() -> None:
    """Autoriza o IP atual se ele mudou; avisa e nunca levanta."""
    if not (os.getenv("PROXY_LIST") and os.getenv("WEBSHARE_API_KEY")):
        logger.warning("Webshare: PROXY_LIST ou WEBSHARE_API_KEY vazio, IP não verificado")
        return
    try:
        estado = Path(os.getenv("DB_PATH") or DB_PATH_PADRAO).parent / "webshare_ip.txt"
        conhecido = estado.read_text().strip() if estado.exists() else None
        atual = _ip_publico()
        autorizados = _chamar("GET")["results"]
        if atual not in [a["ip_address"] for a in autorizados]:
            manuais = [a["ip_address"] for a in autorizados if a["ip_address"] != conhecido]
            if manuais:
                enviar_alerta(
                    f"Webshare: o IP autorizado ({', '.join(manuais)}) não foi registrado pelo bot "
                    f"e não foi alterado. Troque no painel para {atual}."
                )
                return
            for antigo in autorizados:
                _chamar("DELETE", f"{antigo['id']}/")
            _chamar("POST", corpo={"ip_address": atual})
            enviar_alerta(f"Webshare: IP autorizado atualizado para {atual}")
        logger.info("Webshare: IP %s autorizado", atual)
        estado.parent.mkdir(parents=True, exist_ok=True)
        estado.write_text(atual)
    except Exception as erro:
        enviar_alerta(f"Webshare: falha ao atualizar o IP ({type(erro).__name__})")
