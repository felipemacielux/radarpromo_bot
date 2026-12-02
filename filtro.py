"""Filtro de ofertas: desconto mínimo, avaliação mínima, comparação com histórico."""


def desconto_real(preco_atual: float, preco_original: float, mediana: float | None) -> float:
    """Desconto contra o menor entre o preço "de tabela" e a mediana do histórico."""
    base = min(preco_original, mediana) if mediana else preco_original
    if not base or preco_atual >= base:
        return 0.0
    return round((1 - preco_atual / base) * 100, 2)


def filtrar_ofertas(ofertas: list[dict], config: dict) -> list[dict]:
    regras = config["filtro"]

    aprovadas = []
    for oferta in ofertas:
        desconto = oferta.get("desconto_pct") or 0
        avaliacao = oferta.get("avaliacao")

        if desconto < regras["desconto_minimo_pct"]:
            continue
        if avaliacao is None:
            if desconto < regras["desconto_minimo_sem_avaliacao_pct"]:
                continue
        elif avaliacao < regras["avaliacao_minima"]:
            continue

        aprovadas.append(oferta)

    return aprovadas
