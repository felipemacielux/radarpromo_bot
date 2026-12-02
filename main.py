"""Orquestrador do pipeline de coleta e catalogação.

[Scrapers] -> [filtro] -> [dedup/SQLite]

A resolução de link de afiliado (affiliate/link_resolver.py) não entra
aqui: fica reservada para o módulo de publicação, que ainda não existe
neste repositório.
"""

import logging
from pathlib import Path

import yaml
from apscheduler.schedulers.blocking import BlockingScheduler
from dotenv import load_dotenv

from antidetect.backoff import backoff_manager
from antidetect.captcha import CaptchaDetectedError
from data.dedup import mediana_preco, salvar_ou_atualizar
from data.models import criar_tabelas, get_connection
from filtro import desconto_real, filtrar_ofertas
from scrapers.amazon_scraper import AmazonScraper
from scrapers.mercadolivre_scraper import MercadoLivreScraper
from scrapers.shein_scraper import SheinScraper
from scrapers.shopee_scraper import ShopeeScraper

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("radarpromo")

SCRAPERS_POR_LOJA = {
    "mercadolivre": MercadoLivreScraper,
    "shopee": ShopeeScraper,
    "amazon": AmazonScraper,
    "shein": SheinScraper,
}

CONFIG_PATH = Path(__file__).resolve().parent / "config.yaml"


def carregar_config() -> dict:
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def rodar_pipeline_loja(loja: str, config: dict) -> None:
    if backoff_manager.esta_pausada(loja):
        logger.warning("%s pausada por CAPTCHA — pulando esta execução", loja)
        return

    scraper_cls = SCRAPERS_POR_LOJA[loja]
    scraper = scraper_cls(config["lojas"][loja])

    logger.info("Coletando ofertas: %s", loja)
    captcha_backoff = config["antidetect"]["captcha_backoff"]
    try:
        ofertas = scraper.buscar_ofertas()
    except CaptchaDetectedError:
        backoff_manager.registrar_captcha(
            loja, captcha_backoff["base_minutos"], captcha_backoff["max_minutos"]
        )
        logger.error("%s: CAPTCHA detectado — loja pausada com backoff", loja)
        return
    logger.info("%s: %d ofertas coletadas", loja, len(ofertas))

    # Grava tudo antes de filtrar: o histórico de preço precisa de toda observação.
    conn = get_connection()
    try:
        for oferta in ofertas:
            oferta["desconto_pct"] = desconto_real(
                oferta["preco_atual"], oferta["preco_original"], mediana_preco(conn, oferta["url"])
            )
            salvar_ou_atualizar(conn, oferta)
    finally:
        conn.close()

    aprovadas = filtrar_ofertas(ofertas, config)
    logger.info("%s: %d ofertas aprovadas no filtro", loja, len(aprovadas))

    backoff_manager.registrar_sucesso(loja)


def rodar_pipeline_completo() -> None:
    config = carregar_config()
    for loja, dados_loja in config["lojas"].items():
        if not dados_loja.get("ativo", False):
            continue
        rodar_pipeline_loja(loja, config)


def main() -> None:
    load_dotenv()
    criar_tabelas()

    scheduler = BlockingScheduler()
    scheduler.add_job(rodar_pipeline_completo, "interval", hours=6)

    logger.info("RadarPromo scraper iniciado. Rodando pipeline uma vez agora.")
    rodar_pipeline_completo()

    scheduler.start()


if __name__ == "__main__":
    main()
