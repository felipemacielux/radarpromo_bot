"""Schema SQLite: tabela `produtos` (estado atual) e `precos` (histórico)."""

import os
import sqlite3
from pathlib import Path

DB_PATH_PADRAO = Path(__file__).resolve().parent.parent / "storage" / "radarpromo.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS produtos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    loja TEXT NOT NULL CHECK (loja IN (
        'mercadolivre', 'shopee', 'amazon', 'aliexpress', 'shein'
    )),
    titulo TEXT NOT NULL,
    url TEXT NOT NULL UNIQUE,
    preco_atual REAL,
    preco_original REAL,
    desconto_pct REAL,
    avaliacao REAL,
    primeira_vez_visto TEXT NOT NULL,
    ultima_vez_visto TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS precos (
    produto_id INTEGER NOT NULL REFERENCES produtos(id),
    preco REAL NOT NULL,
    visto_em TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS precos_produto ON precos (produto_id, visto_em);
"""

# CREATE TABLE IF NOT EXISTS não altera tabela existente: colunas novas entram aqui.
_COLUNAS_NOVAS = ("imagem", "cupom", "categoria", "exportado_em")


def get_connection() -> sqlite3.Connection:
    caminho = Path(os.getenv("DB_PATH") or DB_PATH_PADRAO)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(caminho)
    conn.row_factory = sqlite3.Row
    return conn


def criar_tabelas(conn: sqlite3.Connection | None = None) -> None:
    fechar = conn is None
    conn = conn or get_connection()
    conn.executescript(_SCHEMA)
    existentes = {linha[1] for linha in conn.execute("PRAGMA table_info(produtos)")}
    for coluna in _COLUNAS_NOVAS:
        if coluna not in existentes:
            conn.execute(f"ALTER TABLE produtos ADD COLUMN {coluna} TEXT")
    conn.commit()
    if fechar:
        conn.close()
