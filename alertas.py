"""Alertas privados para quem opera o bot (não é canal de publicação)."""

import json
import logging
import os
from urllib.request import Request, urlopen

logger = logging.getLogger("radarpromo.alertas")


def enviar_alerta(texto: str) -> None:
    """Envia por Telegram se configurado; sempre registra no log e nunca levanta."""
    logger.warning("ALERTA: %s", texto)
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat:
        return
    requisicao = Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=json.dumps({"chat_id": chat, "text": f"RadarPromo: {texto}"}).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        urlopen(requisicao, timeout=15).close()
    except Exception as erro:
        # Só o tipo: a mensagem do erro pode conter a URL com o token.
        logger.error("Falha ao enviar alerta: %s", type(erro).__name__)
