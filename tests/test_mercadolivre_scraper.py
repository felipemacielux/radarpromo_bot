import pytest

from scrapers import mercadolivre_scraper as ml
from scrapers.mercadolivre_scraper import _texto_para_avaliacao, _texto_para_preco


def test_texto_para_preco_sem_milhar():
    assert _texto_para_preco("872") == 872.0


def test_texto_para_preco_com_milhar():
    assert _texto_para_preco("1.499") == 1499.0


def test_texto_para_preco_invalido_retorna_none():
    assert _texto_para_preco("indisponível") is None


def test_texto_para_preco_vazio_retorna_none():
    assert _texto_para_preco("") is None


def test_texto_para_avaliacao_valido():
    assert _texto_para_avaliacao("4.9") == 4.9


def test_texto_para_avaliacao_vazia_retorna_none():
    assert _texto_para_avaliacao("") is None


def test_proxy_e_sorteado_a_cada_execucao(monkeypatch):
    usados = []

    def _driver_falso(proxy=None):
        usados.append(proxy)
        raise RuntimeError("parar aqui")

    monkeypatch.setenv("PROXY_LIST", "p1,p2")
    monkeypatch.setattr("random.choice", lambda itens: itens[-1])
    monkeypatch.setattr(ml, "criar_driver", _driver_falso)

    with pytest.raises(RuntimeError):
        ml.MercadoLivreScraper({"seletores_css": {}, "rate_limit_segundos": {}}).buscar_ofertas()

    assert usados == ["p2"]


def test_nao_sobrescreve_o_user_agent(monkeypatch):
    chamadas = []

    def _driver_falso(**kwargs):
        chamadas.append(kwargs)
        raise RuntimeError("parar aqui")

    monkeypatch.setattr(ml, "criar_driver", _driver_falso)

    with pytest.raises(RuntimeError):
        ml.MercadoLivreScraper({"seletores_css": {}, "rate_limit_segundos": {}}).buscar_ofertas()

    assert "user_agent" not in chamadas[0]


BASE = "https://www.mercadolivre.com.br/x/p/MLB123"


def test_canonicalizar_remove_tracking():
    assert ml.canonicalizar_url(f"{BASE}?searchVariation=1#t=2") == BASE


def test_canonicalizar_fixa_o_anuncio_anunciado_e_e_estavel_entre_cargas():
    # Sem o item_id a página do catálogo pode mostrar outro vendedor e outro preço.
    carga1 = f"{BASE}?pdp_filters=deal%3AMLB1-1#deal_print_id=aaa&wid=MLB999&sid=offers"
    carga2 = f"{BASE}?pdp_filters=deal%3AMLB2-7#deal_print_id=bbb&wid=MLB999&sid=offers"
    esperado = f"{BASE}?pdp_filters=item_id%3AMLB999"
    assert ml.canonicalizar_url(carga1) == ml.canonicalizar_url(carga2) == esperado
    assert ml.canonicalizar_url(esperado) == esperado


def test_canonicalizar_sem_wid_mantem_pdp_filters():
    assert ml.canonicalizar_url(f"{BASE}?pdp_filters=deal%3AMLB1-1&x=2") == f"{BASE}?pdp_filters=deal%3AMLB1-1"


def test_canonicalizar_descarta_redirect_de_anuncio():
    assert ml.canonicalizar_url("https://click1.mercadolivre.com.br/mclics/clicks/external/MLB/count?a=x") is None


def test_montar_preco():
    assert ml._montar_preco("1.499", "90") == 1499.90
    assert ml._montar_preco("149", None) == 149.0
    assert ml._montar_preco("", "90") is None


def test_escolher_imagem():
    placeholder = "data:image/gif;base64,R0"
    assert ml._escolher_imagem({"src": placeholder, "data-src": "https://i/a.jpg"}) == "https://i/a.jpg"
    assert ml._escolher_imagem({"src": placeholder, "srcset": "https://i/b.jpg 1x, https://i/c.jpg 2x"}) == "https://i/b.jpg"
    assert ml._escolher_imagem({"src": placeholder}) is None


class _El:
    def __init__(self, text="", **atributos):
        self.text = text
        self._atributos = atributos

    def get_attribute(self, nome):
        return self._atributos.get(nome)


class _Card:
    def __init__(self, elementos):
        self._elementos = elementos

    def find_element(self, by, seletor):
        if seletor not in self._elementos:
            raise ml.NoSuchElementException()
        return self._elementos[seletor]


def test_extrair_oferta_com_centavos_imagem_e_url_limpa():
    from main import carregar_config

    sel = carregar_config()["lojas"]["mercadolivre"]["seletores_css"]
    card = _Card({
        sel["titulo"]: _El("TV", href=f"{BASE}#wid=MLB999"),
        sel["preco_atual"]: _El("906"),
        sel["preco_atual_centavos"]: _El("13"),
        sel["preco_original"]: _El("1.679"),
        sel["preco_original_centavos"]: _El("90"),
        sel["imagem"]: _El(src="https://i/a.webp"),
    })
    oferta = ml.MercadoLivreScraper({})._extrair_oferta(card, sel)

    assert oferta["url"] == f"{BASE}?pdp_filters=item_id%3AMLB999"
    assert (oferta["preco_atual"], oferta["preco_original"]) == (906.13, 1679.90)
    assert oferta["imagem"] == "https://i/a.webp"
