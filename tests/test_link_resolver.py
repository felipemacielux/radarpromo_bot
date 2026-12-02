import pytest

from affiliate import config as affiliate_config
from affiliate.link_resolver import resolver_link

URL = "https://exemplo.com/produto"


@pytest.fixture(autouse=True)
def _sem_lista_manual(tmp_path, monkeypatch):
    monkeypatch.setenv("LINKS_AFILIADOS_PATH", str(tmp_path / "nao_existe.csv"))


def test_passthrough_quando_afiliado_inativo(monkeypatch):
    monkeypatch.setitem(affiliate_config.AFILIADO_ATIVO, "mercadolivre", False)
    assert resolver_link(URL, "mercadolivre") == URL


def test_passthrough_quando_loja_nao_mapeada():
    assert resolver_link(URL, "loja_desconhecida") == URL


def test_passthrough_quando_ativo_mas_sem_tag(monkeypatch):
    monkeypatch.setitem(affiliate_config.AFILIADO_ATIVO, "mercadolivre", True)
    monkeypatch.setitem(affiliate_config.AFILIADO_TAG, "mercadolivre", "")
    assert resolver_link(URL, "mercadolivre") == URL


def test_lista_manual_tem_prioridade(tmp_path, monkeypatch):
    lista = tmp_path / "links.csv"
    lista.write_text(f"{URL},https://meli.la/abc\nlinha invalida\n", encoding="utf-8")
    monkeypatch.setenv("LINKS_AFILIADOS_PATH", str(lista))
    assert resolver_link(URL, "mercadolivre") == "https://meli.la/abc"


def test_parametros_do_mercado_livre_quando_ativo(monkeypatch):
    monkeypatch.setitem(affiliate_config.AFILIADO_ATIVO, "mercadolivre", True)
    monkeypatch.setitem(affiliate_config.AFILIADO_TAG, "mercadolivre", "fulano")
    monkeypatch.setattr(affiliate_config, "ML_AFFILIATE_TOOL", "123")
    url = f"{URL}?pdp_filters=item_id%3AMLB9"
    assert resolver_link(url, "mercadolivre") == f"{url}&matt_word=fulano&matt_tool=123"
    assert resolver_link(URL, "mercadolivre") == f"{URL}?matt_word=fulano&matt_tool=123"


def test_sem_matt_tool_faz_passthrough(monkeypatch):
    monkeypatch.setitem(affiliate_config.AFILIADO_ATIVO, "mercadolivre", True)
    monkeypatch.setitem(affiliate_config.AFILIADO_TAG, "mercadolivre", "fulano")
    monkeypatch.setattr(affiliate_config, "ML_AFFILIATE_TOOL", "")
    assert resolver_link(URL, "mercadolivre") == URL
