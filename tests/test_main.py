from datetime import datetime, timedelta

import main
from data.dedup import salvar_ou_atualizar
from data.models import criar_tabelas, get_connection


class _Scraper:
    ofertas = [
        {"loja": "mercadolivre", "titulo": "Ruim", "url": "https://x/1", "preco_atual": 99.0,
         "preco_original": 100.0, "desconto_pct": 1.0, "avaliacao": 4.9},
    ]

    def __init__(self, config):
        pass

    def buscar_ofertas(self):
        return [dict(o) for o in self.ofertas]


def test_grava_toda_oferta_coletada_mesmo_reprovada(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "banco.db"))
    monkeypatch.setitem(main.SCRAPERS_POR_LOJA, "mercadolivre", _Scraper)
    criar_tabelas()

    main.rodar_pipeline_loja("mercadolivre", main.carregar_config())

    conn = get_connection()
    assert conn.execute("SELECT COUNT(*) FROM precos").fetchone()[0] == 1
    conn.close()


def test_desconto_gravado_usa_a_mediana_do_historico(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "banco.db"))
    monkeypatch.setitem(main.SCRAPERS_POR_LOJA, "mercadolivre", _Scraper)
    criar_tabelas()
    conn = get_connection()
    salvar_ou_atualizar(conn, _Scraper.ofertas[0])
    for dias in range(1, 6):
        visto = (datetime.now() - timedelta(days=dias)).isoformat()
        conn.execute("INSERT INTO precos VALUES (1, 99.0, ?)", (visto,))
    conn.commit()

    main.rodar_pipeline_loja("mercadolivre", main.carregar_config())

    # 100 "de tabela", mas o preço já era 99 há dias: desconto real é zero.
    assert conn.execute("SELECT desconto_pct FROM produtos").fetchone()[0] == 0.0
    conn.close()
