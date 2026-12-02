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
