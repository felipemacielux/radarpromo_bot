import alertas


def test_sem_token_apenas_registra_no_log(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.setattr(alertas, "urlopen", lambda *a, **k: (_ for _ in ()).throw(AssertionError("sem rede")))
    alertas.enviar_alerta("oi")


def test_erro_de_rede_nao_propaga(monkeypatch):
    def _falha(*a, **k):
        raise OSError("sem rede")

    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "1")
    monkeypatch.setattr(alertas, "urlopen", _falha)
    alertas.enviar_alerta("oi")
