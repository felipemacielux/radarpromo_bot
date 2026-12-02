"""Pausa lojas com backoff exponencial após CAPTCHA — nunca resolve automaticamente.

Estado em memória: reinicia com o processo. Aceitável porque pausas por
CAPTCHA são de escala de horas, não de dias, e o processo já reinicia
raramente (restart: unless-stopped).
"""

from datetime import datetime, timedelta
from typing import Callable


class BackoffManager:
    def __init__(self, agora: Callable[[], datetime] = datetime.now) -> None:
        self._agora = agora
        self._pausado_ate: dict[str, datetime] = {}
        self._tentativas_consecutivas: dict[str, int] = {}

    def esta_pausada(self, loja: str) -> bool:
        pausado_ate = self._pausado_ate.get(loja)
        return pausado_ate is not None and self._agora() < pausado_ate

    def registrar_captcha(self, loja: str, base_minutos: int, max_minutos: int) -> None:
        tentativas = self._tentativas_consecutivas.get(loja, 0)
        minutos = min(base_minutos * (2**tentativas), max_minutos)
        self._pausado_ate[loja] = self._agora() + timedelta(minutes=minutos)
        self._tentativas_consecutivas[loja] = tentativas + 1

    def registrar_sucesso(self, loja: str) -> None:
        self._tentativas_consecutivas[loja] = 0


backoff_manager = BackoffManager()
