import json
from datetime import datetime, timedelta

import pytest

from data.dedup import salvar_ou_atualizar
from data.models import criar_tabelas, get_connection
from exporter import site_updater


@pytest.fixture
def conn(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "banco.db"))
    monkeypatch.setenv("LINKS_AFILIADOS_PATH", str(tmp_path / "links.csv"))
    monkeypatch.setenv("EXIGIR_LINK_AFILIADO", "false")
    criar_tabelas()
    conexao = get_connection()
    yield conexao
    conexao.close()


def _salvar(conn, n=1, **extra):
    produto = {
        "loja": "mercadolivre", "titulo": f"Produto {n}",
        "url": f"https://www.mercadolivre.com.br/x/p/MLB5{n}?pdp_filters=item_id%3AMLB{n}",
        "preco_atual": 149.9, "preco_original": 299.8, "desconto_pct": 50.0,
        "avaliacao": 4.8, "imagem": "https://i/a.webp",
    }
    produto.update(extra)
    salvar_ou_atualizar(conn, produto)


def _ofertas(tmp_path):
    return json.loads((tmp_path / "ofertas.json").read_text(encoding="utf-8"))["ofertas"]


def test_item_segue_o_contrato_da_landing(conn, tmp_path):
    _salvar(conn, preco_original=1499.0, preco_atual=149.9, desconto_pct=90.0)
    assert site_updater.publicar(conn) is True
    assert _ofertas(tmp_path) == [{
        "id": "MLB1", "titulo": "Produto 1", "preco": "149,90", "preco_original": "1.499,00",
        "desconto": 90, "imagem": "https://i/a.webp", "cupom": "",
        "link": "https://www.mercadolivre.com.br/x/p/MLB51?pdp_filters=item_id%3AMLB1",
        "loja": "Mercado Livre",
    }]
    assert conn.execute("SELECT exportado_em FROM produtos").fetchone()[0]


def test_preco_riscado_e_coerente_com_o_desconto_real(conn, tmp_path):
    _salvar(conn, preco_atual=80.0, preco_original=200.0, desconto_pct=20.0)
    site_updater.publicar(conn)
    assert _ofertas(tmp_path)[0]["preco_original"] == "100,00"


def test_descarta_sem_https_e_titulo_repetido(conn, tmp_path):
    _salvar(conn, 1, imagem=None)
    _salvar(conn, 2, imagem="http://i/a.jpg")
    _salvar(conn, 3, titulo="Igual", desconto_pct=60.0)
    _salvar(conn, 4, titulo="Igual")
    site_updater.publicar(conn)
    assert [o["id"] for o in _ofertas(tmp_path)] == ["MLB3"]


def test_maximo_de_12_por_desconto_e_so_das_ultimas_24h(conn, tmp_path):
    for n in range(1, 16):
        _salvar(conn, n, desconto_pct=30.0 + n)
    antigo = (datetime.now() - timedelta(hours=25)).isoformat()
    conn.execute("UPDATE produtos SET ultima_vez_visto = ? WHERE titulo = 'Produto 15'", (antigo,))
    conn.commit()
    site_updater.publicar(conn)
    ids = [o["id"] for o in _ofertas(tmp_path)]
    assert ids == [f"MLB{n}" for n in range(14, 2, -1)]


def test_sem_ofertas_validas_nao_toca_no_arquivo(conn, tmp_path):
    (tmp_path / "ofertas.json").write_text("antigo", encoding="utf-8")
    assert site_updater.publicar(conn) is False
    assert (tmp_path / "ofertas.json").read_text(encoding="utf-8") == "antigo"


def test_ofertas_iguais_nao_reescrevem(conn, tmp_path):
    _salvar(conn)
    assert site_updater.publicar(conn) is True
    assert site_updater.publicar(conn) is False


def test_sem_link_de_afiliado_nao_publica_e_lista_como_pendente(conn, tmp_path, monkeypatch):
    monkeypatch.delenv("EXIGIR_LINK_AFILIADO")
    _salvar(conn, 1)
    _salvar(conn, 2)
    pendentes = tmp_path / "links_pendentes.csv"

    assert site_updater.publicar(conn) is False
    assert len(pendentes.read_text(encoding="utf-8").splitlines()) == 2

    url = conn.execute("SELECT url FROM produtos WHERE titulo = 'Produto 1'").fetchone()[0]
    (tmp_path / "links.csv").write_text(f"{url},https://meli.la/abc\n", encoding="utf-8")
    assert site_updater.publicar(conn) is True
    assert [o["link"] for o in _ofertas(tmp_path)] == ["https://meli.la/abc"]
    assert pendentes.read_text(encoding="utf-8").count("\n") == 1
