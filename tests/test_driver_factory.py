from antidetect.driver_factory import versao_major


def test_versao_major_do_chromium():
    assert versao_major("Chromium 141.0.7390.54 built on Debian GNU/Linux") == 141


def test_versao_major_vazia_retorna_none():
    assert versao_major("") is None
