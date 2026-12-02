"""Gera o `ofertas.json` da landing. Único consumidor de affiliate/link_resolver."""

import csv
import json
import logging
import os
import re
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import unquote

import yaml

from affiliate.link_resolver import resolver_link
from data.models import DB_PATH_PADRAO
from filtro import filtrar_ofertas

logger = logging.getLogger("radarpromo.exporter")

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.yaml"
NOMES_LOJAS = {
    "mercadolivre": "Mercado Livre", "shopee": "Shopee", "amazon": "Amazon",
    "aliexpress": "AliExpress", "shein": "Shein",
}


def _pasta_dados() -> Path:
    return Path(os.getenv("DB_PATH") or DB_PATH_PADRAO).parent


def _preco(valor: float) -> str:
    return f"{valor:,.2f}".translate(str.maketrans(",.", ".,"))


def _id(url: str) -> str:
    url = unquote(url)
    achado = re.search(r"item_id:(MLB\d+)", url) or re.search(r"(MLBU?-?\d+)", url)
    return achado.group(1).replace("-", "") if achado else url


def selecionar(conn: sqlite3.Connection) -> list[dict]:
    """Ofertas vistas nas últimas 24 h que passam no filtro, maior desconto primeiro."""
    config = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    linhas = conn.execute(
        "SELECT * FROM produtos WHERE ultima_vez_visto >= ? ORDER BY desconto_pct DESC",
        ((datetime.now() - timedelta(hours=24)).isoformat(),),
    )
    return filtrar_ofertas([dict(linha) for linha in linhas], config)


def montar_payload(linhas: list[dict], agora: datetime, limite: int = 12) -> tuple[dict, list, list]:
    """Retorna (payload, linhas incluídas, linhas entre as melhores sem link de afiliado)."""
    exigir = os.getenv("EXIGIR_LINK_AFILIADO", "true").strip().lower() != "false"
    ofertas, incluidas, pendentes, vistos = [], [], [], set()
    for linha in linhas:
        chave = (linha["titulo"], linha["loja"])
        imagem = linha["imagem"] or ""
        if chave in vistos or not imagem.startswith("https://"):
            continue
        vistos.add(chave)
        link = resolver_link(linha["url"], linha["loja"])
        if exigir and link == linha["url"]:
            if len(pendentes) < limite:
                pendentes.append(linha)
            continue
        if not link.startswith("https://") or len(ofertas) >= limite:
            continue
        desconto = linha["desconto_pct"]
        ofertas.append({
            "id": _id(linha["url"]),
            "titulo": linha["titulo"],
            "preco": _preco(linha["preco_atual"]),
            # Derivado do desconto real: o "de" nunca contradiz o percentual exibido.
            "preco_original": _preco(linha["preco_atual"] / (1 - desconto / 100)),
            "desconto": int(desconto),
            "imagem": imagem,
            "cupom": linha["cupom"] or "",
            "link": link,
            "loja": NOMES_LOJAS[linha["loja"]],
        })
        incluidas.append(linha)
    payload = {"atualizado_em": agora.astimezone().isoformat(timespec="seconds"), "ofertas": ofertas}
    return payload, incluidas, pendentes


def publicar(conn: sqlite3.Connection) -> bool:
    """Grava ofertas.json se o conteúdo mudou. Ainda em modo de teste: não faz push."""
    agora = datetime.now()
    payload, incluidas, pendentes = montar_payload(selecionar(conn), agora)

    pasta = _pasta_dados()
    # O dono copia a URL, gera o link no painel e cola em links_afiliados.csv.
    with open(pasta / "links_pendentes.csv", "w", encoding="utf-8", newline="") as arquivo:
        csv.writer(arquivo, lineterminator="\n").writerows(
            (linha["url"], "", linha["titulo"]) for linha in pendentes
        )

    if not payload["ofertas"]:
        logger.warning("Nenhuma oferta publicável (%d sem link de afiliado)", len(pendentes))
        return False

    destino = pasta / "ofertas.json"
    try:
        anterior = json.loads(destino.read_text(encoding="utf-8"))["ofertas"]
    except (OSError, ValueError, KeyError):
        anterior = None
    if anterior == payload["ofertas"]:
        return False

    temporario = destino.with_suffix(".tmp")
    temporario.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporario.replace(destino)
    with conn:
        conn.executemany(
            "UPDATE produtos SET exportado_em = ? WHERE id = ?",
            [(agora.isoformat(), linha["id"]) for linha in incluidas],
        )
    logger.info("%d ofertas gravadas em %s", len(incluidas), destino)
    return True
