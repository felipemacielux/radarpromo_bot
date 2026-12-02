import main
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
