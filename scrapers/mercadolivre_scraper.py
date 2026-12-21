"""Scraper do Mercado Livre — loja mais tolerante, ponto de partida do pipeline.

Seletores CSS vêm de config.yaml (lojas.mercadolivre.seletores_css). Foram
validados por inspeção real da página em 2026-09-08; revalidar se o scraper
passar a retornar listas vazias (sinal de que o Mercado Livre mudou o markup).
"""

import logging
import os
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

from selenium.common.exceptions import NoSuchElementException
from selenium.webdriver.common.by import By

from antidetect.behavior import delay_humanizado, scroll_gradual
from antidetect.captcha import verificar_captcha
from antidetect.driver_factory import criar_driver
from antidetect.proxy_manager import ProxyManager
from data.models import DB_PATH_PADRAO
from scrapers.base_scraper import BaseScraper

logger = logging.getLogger("radarpromo.mercadolivre")
URL_OFERTAS_PADRAO = "https://www.mercadolivre.com.br/ofertas"


def _texto_para_preco(texto: str) -> float | None:
    if not texto:
        return None
    limpo = texto.strip().replace(".", "").replace(",", ".")
    try:
        return float(limpo)
    except ValueError:
        return None


def canonicalizar_url(url: str) -> str | None:
    """URL estável e sem tracking; None para redirect de anúncio (click1)."""
    partes = urlsplit(url)
    if partes.netloc.startswith("click"):
        return None
    base = f"{partes.scheme}://{partes.netloc}{partes.path}"
    consulta = parse_qs(partes.query)
    filtro = consulta.get("pdp_filters", [""])[0]
    wid = (parse_qs(partes.fragment).get("wid") or consulta.get("wid") or [""])[0]
    # Verificado em 2026-12-02: sem fixar o anúncio, o catálogo pode mostrar preço maior.
    if wid:
        filtro = f"item_id:{wid}"
    return f"{base}?pdp_filters={quote(filtro)}" if filtro else base


def _montar_preco(inteiro: str, centavos: str | None) -> float | None:
    valor = _texto_para_preco(inteiro)
    if valor is None:
        return None
    centavos = (centavos or "").strip()
    return round(valor + int(centavos) / 100, 2) if centavos.isdigit() else valor


def _escolher_imagem(atributos: dict) -> str | None:
    # data-src/srcset primeiro: com lazy-load o src pode ser só um placeholder.
    candidatos = (atributos.get("data-src"), atributos.get("src"),
                  (atributos.get("srcset") or "").split(" ")[0])
    return next((c for c in candidatos if c and c.startswith("https://")), None)


def _texto_para_avaliacao(texto: str) -> float | None:
    if not texto:
        return None
    try:
        return float(texto.strip().replace(",", "."))
    except ValueError:
        return None


class MercadoLivreScraper(BaseScraper):
    LOJA = "mercadolivre"

    def __init__(self, config: dict) -> None:
        super().__init__(config)
        self._proxy_manager = ProxyManager()

    def buscar_ofertas(self) -> list[dict]:
        seletores = self.config["seletores_css"]
        rate_limit = self.config["rate_limit_segundos"]
        url = self.config.get("url_ofertas", URL_OFERTAS_PADRAO)

        # Sem override de User-Agent: divergir do navegador real gera bloqueio.
        driver = criar_driver(proxy=self._proxy_manager.get_proxy_aleatorio())
        ofertas: list[dict] = []
        try:
            driver.get(url)
            verificar_captcha(driver)
            delay_humanizado(rate_limit["min"], rate_limit["max"])
            scroll_gradual(driver)
            verificar_captcha(driver)

            cards = driver.find_elements(By.CSS_SELECTOR, seletores["lista_produtos"])
            for card in cards:
                oferta = self._extrair_oferta(card, seletores)
                if oferta is not None:
                    ofertas.append(oferta)
            if not ofertas:
                # Diagnóstico de lista vazia: proxy/erro de rede, página diferente ou seletor velho.
                logger.warning("Coleta vazia: %d cards, título=%r, url=%s, html=%d bytes",
                               len(cards), driver.title, driver.current_url, len(driver.page_source))
                pasta = Path(os.getenv("DB_PATH") or DB_PATH_PADRAO).parent
                driver.save_screenshot(str(pasta / "coleta_vazia.png"))
        finally:
            driver.quit()

        return ofertas

    def _extrair_oferta(self, card, seletores: dict) -> dict | None:
        try:
            titulo_el = card.find_element(By.CSS_SELECTOR, seletores["titulo"])
            titulo = titulo_el.text.strip()
            link_el = card.find_element(By.CSS_SELECTOR, seletores["link"])
            link = link_el.get_attribute("href")
        except NoSuchElementException:
            return None

        link = canonicalizar_url(link) if link else None
        if not titulo or not link:
            return None

        preco_atual = self._preco_opcional(card, seletores, "preco_atual")
        preco_original = self._preco_opcional(card, seletores, "preco_original")
        avaliacao = self._avaliacao_opcional(card, seletores["avaliacao"])

        if preco_atual is None:
            return None

        desconto_pct = 0.0
        if preco_original and preco_original > preco_atual:
            desconto_pct = round((1 - preco_atual / preco_original) * 100, 2)
        else:
            preco_original = preco_atual

        return {
            "loja": self.LOJA,
            "titulo": titulo,
            "url": link,
            "preco_atual": preco_atual,
            "preco_original": preco_original,
            "desconto_pct": desconto_pct,
            "avaliacao": avaliacao,
            "imagem": self._imagem_opcional(card, seletores["imagem"]),
        }

    @staticmethod
    def _preco_opcional(card, seletores: dict, campo: str) -> float | None:
        try:
            inteiro = card.find_element(By.CSS_SELECTOR, seletores[campo]).text
        except NoSuchElementException:
            return None
        try:
            centavos = card.find_element(By.CSS_SELECTOR, seletores[f"{campo}_centavos"]).text
        except NoSuchElementException:
            centavos = None
        return _montar_preco(inteiro, centavos)

    @staticmethod
    def _imagem_opcional(card, seletor: str) -> str | None:
        try:
            elemento = card.find_element(By.CSS_SELECTOR, seletor)
        except NoSuchElementException:
            return None
        return _escolher_imagem(
            {nome: elemento.get_attribute(nome) for nome in ("data-src", "src", "srcset")}
        )

    @staticmethod
    def _avaliacao_opcional(card, seletor: str) -> float | None:
        try:
            elemento = card.find_element(By.CSS_SELECTOR, seletor)
        except NoSuchElementException:
            return None
        return _texto_para_avaliacao(elemento.text)
