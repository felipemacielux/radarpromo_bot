"""Detecção de CAPTCHA — nunca resolve automaticamente, só sinaliza.

Conforme CLAUDE.md: se aparecer CAPTCHA, a loja deve ser pausada com
backoff (ver antidetect/backoff.py). Este módulo só detecta.
"""

from selenium.common.exceptions import NoSuchElementException
from selenium.webdriver.common.by import By

MARCADORES_CAPTCHA = [
    "captcha",
    "recaptcha",
    "hcaptcha",
    "unusual traffic",
    "verifique que você é humano",
    "i'm not a robot",
    "robot check",
    "digite os caracteres",
    "perimeterx",
    "datadome",
    "account-verification",  # bloqueio do Mercado Livre (redireciona para login)
]


class CaptchaDetectedError(Exception):
    pass


def _marcador_encontrado(driver) -> str | None:
    # Não olha page_source: páginas normais carregam scripts de reCAPTCHA.
    try:
        corpo = driver.find_element(By.TAG_NAME, "body").text
    except NoSuchElementException:
        corpo = ""
    texto = f"{driver.title or ''} {driver.current_url or ''} {corpo}".lower()
    return next((m for m in MARCADORES_CAPTCHA if m in texto), None)


def captcha_detectado(driver) -> bool:
    return _marcador_encontrado(driver) is not None


def verificar_captcha(driver) -> None:
    marcador = _marcador_encontrado(driver)
    if marcador:
        raise CaptchaDetectedError(
            f"CAPTCHA detectado (marcador={marcador!r}, título={driver.title!r}, url={driver.current_url})"
        )
