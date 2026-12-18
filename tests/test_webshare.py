import pytest

from antidetect import webshare


@pytest.fixture
def api(tmp_path, monkeypatch):
    """Webshare simulado: devolve o estado da conta e registra as alterações."""
    conta = {"meu_ip": "2.2.2.2", "autorizados": [], "alteracoes": [], "avisos": []}

    def chamar(metodo, rota="", corpo=None):
        if metodo == "GET":
            return {"results": [{"id": i, "ip_address": ip} for i, ip in enumerate(conta["autorizados"])]}
        conta["alteracoes"].append((metodo, rota, corpo))

    monkeypatch.setenv("PROXY_LIST", "p:1")
    monkeypatch.setenv("WEBSHARE_API_KEY", "chave")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "banco.db"))
    monkeypatch.setattr(webshare, "_chamar", chamar)
    monkeypatch.setattr(webshare, "_ip_publico", lambda: conta["meu_ip"])
    monkeypatch.setattr(webshare, "enviar_alerta", conta["avisos"].append)
    conta["estado"] = tmp_path / "webshare_ip.txt"
    return conta


def test_troca_o_ip_que_o_proprio_bot_conhecia(api):
    api["estado"].write_text("1.1.1.1")
    api["autorizados"] = ["1.1.1.1"]
    webshare.sincronizar_ip()
    assert api["alteracoes"] == [("DELETE", "0/", None), ("POST", "", {"ip_address": "2.2.2.2"})]
    assert api["estado"].read_text() == "2.2.2.2"
    assert len(api["avisos"]) == 1


def test_nao_apaga_ip_autorizado_manualmente(api):
    api["estado"].write_text("1.1.1.1")
    api["autorizados"] = ["9.9.9.9"]
    webshare.sincronizar_ip()
    assert api["alteracoes"] == []
    assert "9.9.9.9" in api["avisos"][0]


def test_ip_ja_autorizado_so_e_memorizado(api):
    api["autorizados"] = ["2.2.2.2"]
    webshare.sincronizar_ip()
    assert api["alteracoes"] == [] and api["avisos"] == []
    assert api["estado"].read_text() == "2.2.2.2"


def test_conta_sem_ip_recebe_o_atual(api):
    webshare.sincronizar_ip()
    assert api["alteracoes"] == [("POST", "", {"ip_address": "2.2.2.2"})]


@pytest.mark.parametrize("variavel", ["PROXY_LIST", "WEBSHARE_API_KEY"])
def test_sem_configuracao_nao_faz_nada(api, monkeypatch, variavel):
    monkeypatch.delenv(variavel)
    webshare.sincronizar_ip()
    assert api["alteracoes"] == [] and api["avisos"] == []


def test_falha_da_api_alerta_sem_levantar(api, monkeypatch):
    def quebrar(*_):
        raise OSError("fora do ar")

    monkeypatch.setattr(webshare, "_chamar", quebrar)
    webshare.sincronizar_ip()
    assert len(api["avisos"]) == 1
