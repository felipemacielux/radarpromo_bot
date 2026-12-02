import pytest

from antidetect.captcha import CaptchaDetectedError, captcha_detectado, verificar_captcha


class _Elemento:
    def __init__(self, text: str) -> None:
        self.text = text


class _DriverFalso:
    def __init__(self, texto: str = "", title: str = "", url: str = "", page_source: str = "") -> None:
        self._texto = texto
        self.title = title
        self.current_url = url
        self.page_source = page_source

    def find_element(self, by, valor):
        return _Elemento(self._texto)


def test_nao_detecta_pagina_normal():
    assert captcha_detectado(_DriverFalso(texto="ofertas incríveis", title="Ofertas")) is False


def test_script_recaptcha_em_pagina_normal_nao_detecta():
    driver = _DriverFalso(
        texto="Ofertas",
        title="Ofertas",
        page_source='<script src="https://www.google.com/recaptcha/api.js"></script>Ofertas',
    )
    assert captcha_detectado(driver) is False


def test_detecta_marcador_no_texto_visivel():
    assert captcha_detectado(_DriverFalso(texto="Please solve this captcha")) is True


def test_detecta_marcador_no_title():
    assert captcha_detectado(_DriverFalso(title="Robot Check")) is True


def test_detecta_marcador_na_url():
    assert captcha_detectado(_DriverFalso(url="https://exemplo.com/captcha?x=1")) is True


def test_deteccao_e_case_insensitive():
    assert captcha_detectado(_DriverFalso(texto="VERIFIQUE QUE VOCÊ É HUMANO")) is True


def test_verificar_captcha_nao_levanta_em_pagina_normal():
    verificar_captcha(_DriverFalso(texto="produto em oferta"))


def test_verificar_captcha_levanta_quando_detectado():
    with pytest.raises(CaptchaDetectedError):
        verificar_captcha(_DriverFalso(texto="unusual traffic detected"))


def test_detecta_pagina_de_verificacao_de_conta_do_mercado_livre():
    url = "https://www.mercadolivre.com.br/gz/account-verification?go=https%3A%2F%2Fx"
    assert captcha_detectado(_DriverFalso(title="Mercado Libre", url=url)) is True
