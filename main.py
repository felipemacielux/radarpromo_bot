"""Orquestrador do pipeline de coleta e catalogação.

[Scrapers] -> [dedup/SQLite] -> [filtro] -> [exporter/ofertas.json]

A resolução de link de afiliado acontece só dentro do exporter.
"""

import logging
from pathlib import Path

import yaml
from apscheduler.executors.pool import ThreadPoolExecutor
from apscheduler.schedulers.blocking import BlockingScheduler
from dotenv import load_dotenv

load_dotenv()

from alertas import enviar_alerta
from antidetect.backoff import backoff_manager
from antidetect.captcha import CaptchaDetectedError
from antidetect.webshare import sincronizar_ip
from data.dedup import mediana_preco, salvar_ou_atualizar
from data.models import criar_tabelas, get_connection
from exporter.site_updater import publicar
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


_execucoes_vazias: dict[str, int] = {}


def rodar_pipeline_loja(loja: str, config: dict) -> None:
    if backoff_manager.esta_pausada(loja):
        logger.warning("%s pausada por CAPTCHA — pulando esta execução", loja)
        return

    sincronizar_ip()
    scraper_cls = SCRAPERS_POR_LOJA[loja]
    scraper = scraper_cls(config["lojas"][loja])

    logger.info("Coletando ofertas: %s", loja)
    captcha_backoff = config["antidetect"]["captcha_backoff"]
    try:
        ofertas = scraper.buscar_ofertas()
    except CaptchaDetectedError as erro:
        logger.warning("%s: %s", loja, erro)
        backoff_manager.registrar_captcha(
            loja, captcha_backoff["base_minutos"], captcha_backoff["max_minutos"]
        )
        enviar_alerta(f"{loja}: CAPTCHA ou bloqueio, loja pausada com backoff")
        return
    logger.info("%s: %d ofertas coletadas", loja, len(ofertas))
    if not ofertas:
        _execucoes_vazias[loja] = _execucoes_vazias.get(loja, 0) + 1
        if _execucoes_vazias[loja] == config["alertas"]["execucoes_vazias"]:
            enviar_alerta(f"{loja}: {_execucoes_vazias[loja]} execuções seguidas sem ofertas")
        return
    _execucoes_vazias[loja] = 0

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


def executar_loja(loja: str, config: dict) -> None:
    """Roda uma loja sem deixar a falha dela derrubar o resto."""
    try:
        rodar_pipeline_loja(loja, config)
        conn = get_connection()
        try:
            publicar(conn)
        finally:
            conn.close()
    except Exception as erro:
        logger.exception("%s: falha na execução", loja)
        enviar_alerta(f"{loja}: falha na execução ({type(erro).__name__})")


def rodar_pipeline_completo() -> None:
    config = carregar_config()
    for loja, dados_loja in config["lojas"].items():
        if dados_loja.get("ativo", False):
            executar_loja(loja, config)


def _executar_agendado(loja: str) -> None:
    executar_loja(loja, carregar_config())


def agendar(scheduler, config: dict) -> None:
    for loja, dados_loja in config["lojas"].items():
        if not dados_loja.get("ativo", False):
            continue
        for horario in dados_loja["horarios_execucao"]:
            hora, minuto = horario.split(":")
            scheduler.add_job(
                _executar_agendado, "cron", args=[loja], id=f"{loja}-{horario}",
                hour=int(hora), minute=int(minuto),
                jitter=config["agendamento"]["jitter_segundos"],  # nunca em horário exato
                max_instances=1, coalesce=True, misfire_grace_time=3600,
            )


def main() -> None:
    criar_tabelas()

    # Um worker só: nunca dois Chromes ao mesmo tempo.
    scheduler = BlockingScheduler(executors={"default": ThreadPoolExecutor(1)})
    agendar(scheduler, carregar_config())
    scheduler.add_job(rodar_pipeline_completo, misfire_grace_time=3600)  # uma vez na partida

    logger.info("RadarPromo scraper iniciado.")
    scheduler.start()


if __name__ == "__main__":
    main()
