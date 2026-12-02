"""Dedup por URL e histórico de preço (base para detectar desconto falso)."""

import sqlite3
from datetime import date, datetime, timedelta
from statistics import median


def produto_existe(conn: sqlite3.Connection, url: str) -> bool:
    cur = conn.execute("SELECT 1 FROM produtos WHERE url = ?", (url,))
    return cur.fetchone() is not None


def mediana_preco(
    conn: sqlite3.Connection, url: str, dias: int = 30, min_dias: int = 5
) -> float | None:
    """Mediana dos preços anteriores a hoje; None se houver menos de `min_dias` dias distintos."""
    linhas = conn.execute(
        """
        SELECT preco, substr(visto_em, 1, 10) AS dia
        FROM precos JOIN produtos ON produtos.id = precos.produto_id
        WHERE url = ? AND visto_em >= ? AND visto_em < ?
        """,
        (url, (datetime.now() - timedelta(days=dias)).isoformat(), date.today().isoformat()),
    ).fetchall()
    if len({linha[1] for linha in linhas}) < min_dias:
        return None
    return float(median(linha[0] for linha in linhas))


def salvar_ou_atualizar(conn: sqlite3.Connection, produto: dict) -> None:
    """Grava o estado atual do produto e sempre registra uma observação de preço."""
    agora = datetime.now().isoformat()
    campos = {
        chave: produto.get(chave)
        for chave in ("loja", "titulo", "url", "preco_atual", "preco_original",
                      "desconto_pct", "avaliacao", "imagem")
    }
    campos["agora"] = agora

    with conn:
        conn.execute(
            """
            INSERT INTO produtos (
                loja, titulo, url, preco_atual, preco_original,
                desconto_pct, avaliacao, imagem, primeira_vez_visto, ultima_vez_visto
            ) VALUES (
                :loja, :titulo, :url, :preco_atual, :preco_original,
                :desconto_pct, :avaliacao, :imagem, :agora, :agora
            )
            ON CONFLICT (url) DO UPDATE SET
                titulo = excluded.titulo,
                preco_atual = excluded.preco_atual,
                preco_original = excluded.preco_original,
                desconto_pct = excluded.desconto_pct,
                avaliacao = excluded.avaliacao,
                imagem = COALESCE(excluded.imagem, imagem),
                ultima_vez_visto = excluded.ultima_vez_visto
            """,
            campos,
        )
        if campos["preco_atual"] is not None:
            conn.execute(
                "INSERT INTO precos (produto_id, preco, visto_em)"
                " SELECT id, :preco_atual, :agora FROM produtos WHERE url = :url",
                campos,
            )
