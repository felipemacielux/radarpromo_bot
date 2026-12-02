import sqlite3
from datetime import datetime, timedelta

import pytest

from data.dedup import mediana_preco, produto_existe, salvar_ou_atualizar
from data.models import criar_tabelas, get_connection

URL = "https://exemplo.com/produto"


@pytest.fixture
def conn():
    conexao = sqlite3.connect(":memory:")
    conexao.row_factory = sqlite3.Row
    criar_tabelas(conexao)
    yield conexao
    conexao.close()


def _produto(**overrides):
    base = {
        "loja": "mercadolivre",
        "titulo": "Produto teste",
        "url": URL,
        "preco_atual": 80.0,
        "preco_original": 100.0,
        "desconto_pct": 20.0,
        "avaliacao": 4.5,
    }
    base.update(overrides)
    return base


def _observar(conn, preco, dias_atras):
    visto = (datetime.now() - timedelta(days=dias_atras)).isoformat()
    conn.execute("INSERT INTO precos (produto_id, preco, visto_em) VALUES (1, ?, ?)", (preco, visto))


def test_salvar_e_recuperar_produto(conn):
    assert produto_existe(conn, URL) is False
    salvar_ou_atualizar(conn, _produto())
    assert produto_existe(conn, URL) is True


def test_salvar_duas_vezes_gera_um_produto_e_duas_observacoes(conn):
    salvar_ou_atualizar(conn, _produto())
    salvar_ou_atualizar(conn, _produto(preco_atual=70.0))

    assert conn.execute("SELECT COUNT(*) FROM produtos").fetchone()[0] == 1
    assert conn.execute("SELECT preco_atual FROM produtos").fetchone()[0] == 70.0
    precos = [r[0] for r in conn.execute("SELECT preco FROM precos WHERE produto_id = 1")]
    assert precos == [80.0, 70.0]


def test_mediana_exige_dias_distintos_suficientes(conn):
    salvar_ou_atualizar(conn, _produto())  # observação de hoje não conta
    for dias, preco in enumerate([90, 100, 100, 110], start=1):
        _observar(conn, preco, dias)
    assert mediana_preco(conn, URL) is None

    _observar(conn, 120, 5)
    assert mediana_preco(conn, URL) == 100.0


def test_mediana_ignora_observacoes_com_mais_de_30_dias(conn):
    salvar_ou_atualizar(conn, _produto())
    for dias in (31, 32, 33, 34, 35):
        _observar(conn, 50, dias)
    assert mediana_preco(conn, URL) is None


def test_migracao_adiciona_colunas_e_preserva_linha(tmp_path, monkeypatch):
    caminho = tmp_path / "sub" / "banco.db"
    monkeypatch.setenv("DB_PATH", str(caminho))
    caminho.parent.mkdir()
    antigo = sqlite3.connect(caminho)
    antigo.execute(
        "CREATE TABLE produtos (id INTEGER PRIMARY KEY, loja TEXT, titulo TEXT, url TEXT UNIQUE,"
        " preco_atual REAL, preco_original REAL, desconto_pct REAL, avaliacao REAL,"
        " primeira_vez_visto TEXT, ultima_vez_visto TEXT)"
    )
    antigo.execute("INSERT INTO produtos (titulo, url) VALUES ('velho', 'u')")
    antigo.commit()
    antigo.close()

    criar_tabelas()
    criar_tabelas()

    conexao = get_connection()
    colunas = {r["name"] for r in conexao.execute("PRAGMA table_info(produtos)")}
    assert {"imagem", "cupom", "categoria", "exportado_em"} <= colunas
    assert conexao.execute("SELECT titulo FROM produtos").fetchone()[0] == "velho"
    conexao.close()


def test_get_connection_cria_a_pasta_do_banco(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "nova" / "banco.db"))
    get_connection().close()
    assert (tmp_path / "nova" / "banco.db").exists()


def test_imagem_e_gravada_e_nao_e_apagada_por_observacao_sem_imagem(conn):
    salvar_ou_atualizar(conn, _produto(imagem="https://i/a.jpg"))
    salvar_ou_atualizar(conn, _produto())
    assert conn.execute("SELECT imagem FROM produtos").fetchone()[0] == "https://i/a.jpg"
