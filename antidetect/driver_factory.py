"""Cria instâncias de undetected-chromedriver configuradas para o RadarPromo.

Assume que o processo já está rodando sob Xvfb (variável DISPLAY setada
pelo container/systemd) — nunca força headless=True puro, conforme
CLAUDE.md.
"""

import re
import subprocess

import undetected_chromedriver as uc


def versao_major(saida: str) -> int | None:
    achado = re.search(r"(\d+)\.\d+\.\d+", saida)
    return int(achado.group(1)) if achado else None


def _versao_chromium() -> int | None:
    try:
        saida = subprocess.run(["chromium", "--version"], capture_output=True, text=True).stdout
    except FileNotFoundError:
        return None  # fora do container: deixa o uc detectar o Chrome
    return versao_major(saida)


def criar_driver(proxy: str | None = None, user_agent: str | None = None) -> uc.Chrome:
    options = uc.ChromeOptions()

    if proxy:
        options.add_argument(f"--proxy-server={proxy}")

    if user_agent:
        options.add_argument(f"--user-agent={user_agent}")

    options.add_argument("--disable-blink-features=AutomationControlled")

    # Chrome roda como root no container e /dev/shm do Docker é pequeno.
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")

    return uc.Chrome(options=options, version_main=_versao_chromium())
