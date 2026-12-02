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


def captcha_detectado(driver) -> bool:
    # Não olha page_source: páginas normais carregam scripts de reCAPTCHA.
    try:
        corpo = driver.find_element(By.TAG_NAME, "body").text
    except NoSuchElementException:
        corpo = ""
    texto = f"{driver.title or ''} {driver.current_url or ''} {corpo}".lower()
    return any(marcador in texto for marcador in MARCADORES_CAPTCHA)


def verificar_captcha(driver) -> None:
    if captcha_detectado(driver):
        raise CaptchaDetectedError("CAPTCHA detectado")
