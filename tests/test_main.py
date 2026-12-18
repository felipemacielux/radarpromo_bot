from datetime import datetime, timedelta

import pytest
from apscheduler.schedulers.background import BackgroundScheduler

import main
from antidetect.backoff import BackoffManager
from antidetect.captcha import CaptchaDetectedError
from data.dedup import salvar_ou_atualizar
from data.models import criar_tabelas, get_connection


@pytest.fixture(autouse=True)
def _sem_webshare(monkeypatch):
    # O .env local é carregado por main: nenhum teste pode tocar a conta real.
    monkeypatch.delenv("WEBSHARE_API_KEY", raising=False)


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


def _preparar(tmp_path, monkeypatch, resultado, loja="mercadolivre"):
    class _Falso(_Scraper):
        def buscar_ofertas(self):
            if isinstance(resultado[0], Exception):
                raise resultado[0]
            return [dict(o) for o in resultado[0]]

    avisos = []
    monkeypatch.setenv("DB_PATH", str(tmp_path / "banco.db"))
    monkeypatch.setitem(main.SCRAPERS_POR_LOJA, loja, _Falso)
    monkeypatch.setattr(main, "enviar_alerta", avisos.append)
    monkeypatch.setattr(main, "backoff_manager", BackoffManager())
    monkeypatch.setattr(main, "_execucoes_vazias", {})
    criar_tabelas()
    return avisos


def test_terceira_execucao_vazia_alerta_uma_unica_vez(tmp_path, monkeypatch):
    resultado = [[]]
    avisos = _preparar(tmp_path, monkeypatch, resultado)
    for esperado in (0, 0, 1, 1):
        main.executar_loja("mercadolivre", main.carregar_config())
        assert len(avisos) == esperado


def test_execucao_com_ofertas_zera_a_contagem(tmp_path, monkeypatch):
    resultado = [[]]
    avisos = _preparar(tmp_path, monkeypatch, resultado)
    for ofertas in ([], [], _Scraper.ofertas, [], []):
        resultado[0] = ofertas
        main.executar_loja("mercadolivre", main.carregar_config())
    assert avisos == []


def test_erro_em_uma_loja_alerta_e_nao_impede_a_outra(tmp_path, monkeypatch):
    avisos = _preparar(tmp_path, monkeypatch, [RuntimeError("quebrou")])
    rodadas = []

    class _Ok(_Scraper):
        def buscar_ofertas(self):
            rodadas.append(1)
            return []

    monkeypatch.setitem(main.SCRAPERS_POR_LOJA, "shopee", _Ok)
    config = main.carregar_config()
    config["lojas"]["shopee"]["ativo"] = True
    monkeypatch.setattr(main, "carregar_config", lambda: config)

    main.rodar_pipeline_completo()

    assert rodadas == [1]
    assert len(avisos) == 1 and "mercadolivre" in avisos[0]


def test_captcha_alerta_e_pausa_a_loja(tmp_path, monkeypatch):
    avisos = _preparar(tmp_path, monkeypatch, [CaptchaDetectedError("x")])
    main.executar_loja("mercadolivre", main.carregar_config())
    assert len(avisos) == 1
    assert main.backoff_manager.esta_pausada("mercadolivre")


def test_agendar_cria_um_job_por_horario_somente_para_lojas_ativas():
    scheduler = BackgroundScheduler()
    main.agendar(scheduler, main.carregar_config())
    scheduler.start(paused=True)
    jobs = scheduler.get_jobs()
    scheduler.shutdown()

    assert sorted(j.id for j in jobs) == ["mercadolivre-08:00", "mercadolivre-13:00", "mercadolivre-19:00"]
    for job in jobs:
        assert (job.max_instances, job.coalesce, job.misfire_grace_time) == (1, True, 3600)
        assert job.trigger.jitter == 900


def test_exporta_depois_de_cada_execucao(tmp_path, monkeypatch):
    _preparar(tmp_path, monkeypatch, [[]])
    chamadas = []
    monkeypatch.setattr(main, "publicar", lambda conn: chamadas.append(1))
    main.executar_loja("mercadolivre", main.carregar_config())
    assert chamadas == [1]
