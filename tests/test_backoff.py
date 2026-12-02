from datetime import datetime, timedelta

from antidetect.backoff import BackoffManager


class _RelogioFalso:
    def __init__(self, inicio: datetime) -> None:
        self.agora = inicio

    def __call__(self) -> datetime:
        return self.agora

    def avancar(self, **kwargs) -> None:
        self.agora += timedelta(**kwargs)


def test_loja_nao_esta_pausada_inicialmente():
    manager = BackoffManager(agora=_RelogioFalso(datetime(2026, 1, 1)))
    assert manager.esta_pausada("mercadolivre") is False


def test_loja_pausada_imediatamente_apos_captcha():
    relogio = _RelogioFalso(datetime(2026, 1, 1))
    manager = BackoffManager(agora=relogio)
    manager.registrar_captcha("amazon", base_minutos=30, max_minutos=720)
    assert manager.esta_pausada("amazon") is True


def test_pausa_expira_apos_o_tempo_de_backoff():
    relogio = _RelogioFalso(datetime(2026, 1, 1))
    manager = BackoffManager(agora=relogio)
    manager.registrar_captcha("amazon", base_minutos=30, max_minutos=720)
    relogio.avancar(minutes=31)
    assert manager.esta_pausada("amazon") is False


def test_backoff_dobra_a_cada_captcha_consecutivo():
    relogio = _RelogioFalso(datetime(2026, 1, 1))
    manager = BackoffManager(agora=relogio)

    manager.registrar_captcha("amazon", base_minutos=30, max_minutos=720)
    relogio.avancar(minutes=31)
    assert manager.esta_pausada("amazon") is False

    manager.registrar_captcha("amazon", base_minutos=30, max_minutos=720)
    relogio.avancar(minutes=59)
    assert manager.esta_pausada("amazon") is True
    relogio.avancar(minutes=2)
    assert manager.esta_pausada("amazon") is False


def test_backoff_respeita_o_maximo():
    relogio = _RelogioFalso(datetime(2026, 1, 1))
    manager = BackoffManager(agora=relogio)

    for _ in range(10):
        manager.registrar_captcha("amazon", base_minutos=30, max_minutos=60)
        relogio.avancar(minutes=61)

    assert manager.esta_pausada("amazon") is False


def test_registrar_sucesso_reseta_contador_de_tentativas():
    relogio = _RelogioFalso(datetime(2026, 1, 1))
    manager = BackoffManager(agora=relogio)

    manager.registrar_captcha("amazon", base_minutos=30, max_minutos=720)
    relogio.avancar(minutes=31)
    manager.registrar_sucesso("amazon")

    manager.registrar_captcha("amazon", base_minutos=30, max_minutos=720)
    relogio.avancar(minutes=29)
    assert manager.esta_pausada("amazon") is True
    relogio.avancar(minutes=2)
    assert manager.esta_pausada("amazon") is False


def test_lojas_diferentes_tem_estado_independente():
    relogio = _RelogioFalso(datetime(2026, 1, 1))
    manager = BackoffManager(agora=relogio)

    manager.registrar_captcha("amazon", base_minutos=30, max_minutos=720)
    assert manager.esta_pausada("shopee") is False
