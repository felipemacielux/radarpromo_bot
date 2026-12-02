"""Único ponto do pipeline que sabe se uma conta de afiliado está ativa.

Scrapers, filtro e dedup nunca devem importar este módulo nem saber se um
link é de afiliado — eles só trabalham com URLs brutas.

Ordem: 1) link colado à mão na lista; 2) parâmetros de afiliado na URL, se a
conta estiver ativa; 3) passthrough.
"""

import csv
import os
from pathlib import Path
from urllib.parse import urlencode

from affiliate import config

_LISTA_PADRAO = Path(__file__).resolve().parent.parent / "storage" / "links_afiliados.csv"


def _link_manual(url: str) -> str | None:
    """Procura em um CSV `url_do_produto,link_de_afiliado` preenchido pelo dono."""
    caminho = Path(os.getenv("LINKS_AFILIADOS_PATH") or _LISTA_PADRAO)
    if not caminho.exists():
        return None
    # utf-8-sig: planilhas no Windows gravam BOM.
    with open(caminho, encoding="utf-8-sig", newline="") as arquivo:
        for linha in csv.reader(arquivo):
            if len(linha) >= 2 and linha[0].strip() == url and linha[1].strip().startswith("https://"):
                return linha[1].strip()
    return None


def resolver_link(url: str, loja: str) -> str:
    manual = _link_manual(url)
    if manual:
        return manual

    if not config.AFILIADO_ATIVO.get(loja, False):
        return url

    tag = config.AFILIADO_TAG.get(loja, "")
    if loja == "mercadolivre" and tag and config.ML_AFFILIATE_TOOL:
        # Só ativar depois de confirmar no painel que estes parâmetros geram comissão.
        parametros = urlencode({"matt_word": tag, "matt_tool": config.ML_AFFILIATE_TOOL})
        return f"{url}{'&' if '?' in url else '?'}{parametros}"

    # TODO: demais lojas, quando as contas forem aprovadas.
    return url
