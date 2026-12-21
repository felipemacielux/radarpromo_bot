"""Gera o `ofertas.json` da landing. O link de cada oferta é o do grupo de WhatsApp, nunca o produto/afiliado."""

import json
import logging
import os
import re
import shutil
import sqlite3
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import unquote

import yaml

from alertas import enviar_alerta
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


def montar_payload(linhas: list[dict], agora: datetime, limite: int = 12) -> tuple[dict, list]:
    """Retorna (payload, linhas incluídas)."""
    # Link público só leva ao grupo: o link de afiliado fica dentro do WhatsApp.
    link = os.getenv("WHATSAPP_GROUP_LINK", "").strip()
    if not link.startswith("https://"):
        return {"atualizado_em": agora.astimezone().isoformat(timespec="seconds"), "ofertas": []}, []
    ofertas, incluidas, vistos = [], [], set()
    for linha in linhas:
        chave = (linha["titulo"], linha["loja"])
        imagem = linha["imagem"] or ""
        if chave in vistos or not imagem.startswith("https://"):
            continue
        vistos.add(chave)
        if len(ofertas) >= limite:
            break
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
    return payload, incluidas


def _git(repo: Path, *args: str) -> str:
    chave = os.getenv("LANDING_SSH_KEY")
    ambiente = dict(os.environ)
    if chave:
        ambiente["GIT_SSH_COMMAND"] = (
            f"ssh -i {chave} -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new"
        )
    resultado = subprocess.run(
        ["git", "-c", "safe.directory=*", "-c", "user.name=RadarPromo Bot", "-c", "user.email=bot@users.noreply.github.com", *args],
        cwd=repo, env=ambiente, capture_output=True, text=True, timeout=120, check=True,
    )
    return resultado.stdout.strip()


def _enviar_landing(origem: Path) -> bool:
    """Copia o ofertas.json para o clone da landing, commita e dá push.

    Também envia commits que ficaram pendentes de um push que falhou antes.
    """
    repo = Path(os.getenv("LANDING_REPO_PATH", ""))
    if not repo.is_dir() or not origem.exists():
        enviar_alerta("LANDING_REPO_PATH inválido ou sem ofertas.json: nada enviado à landing")
        return False
    try:
        branch = os.getenv("LANDING_GIT_BRANCH", "master")
        _git(repo, "pull", "--rebase", "origin", branch)
        destino = repo / "public" / "ofertas.json"
        destino.parent.mkdir(exist_ok=True)
        shutil.copyfile(origem, destino)
        _git(repo, "add", "public/ofertas.json")
        if _git(repo, "status", "--porcelain", "public/ofertas.json"):
            _git(repo, "commit", "-m", "chore: atualiza ofertas")
        if int(_git(repo, "rev-list", "--count", f"origin/{branch}..HEAD")):
            _git(repo, "push", "origin", f"HEAD:{branch}")
            logger.info("ofertas.json enviado para a landing")
        return True
    except (subprocess.SubprocessError, OSError, ValueError) as erro:
        detalhe = getattr(erro, "stderr", "") or erro
        enviar_alerta(f"Falha ao enviar ofertas para a landing: {str(detalhe).strip()[:200]}")
        return False


def publicar(conn: sqlite3.Connection) -> bool:
    """Grava ofertas.json se o conteúdo mudou e, fora do DRY_RUN, envia à landing."""
    agora = datetime.now()
    payload, incluidas = montar_payload(selecionar(conn), agora)
    destino = _pasta_dados() / "ofertas.json"
    gravou = False

    if not payload["ofertas"]:
        logger.warning("Nenhuma oferta publicável (confira WHATSAPP_GROUP_LINK https://)")
    else:
        try:
            anterior = json.loads(destino.read_text(encoding="utf-8"))["ofertas"]
        except (OSError, ValueError, KeyError):
            anterior = None
        if anterior != payload["ofertas"]:
            temporario = destino.with_suffix(".tmp")
            temporario.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            temporario.replace(destino)
            with conn:
                conn.executemany(
                    "UPDATE produtos SET exportado_em = ? WHERE id = ?",
                    [(agora.isoformat(), linha["id"]) for linha in incluidas],
                )
            logger.info("%d ofertas gravadas em %s", len(incluidas), destino)
            gravou = True

    # Roda mesmo sem mudança: reenvia um push que falhou na execução anterior.
    if os.getenv("DRY_RUN", "true").strip().lower() == "false":
        _enviar_landing(destino)
    return gravou
