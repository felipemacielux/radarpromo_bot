# RadarPromo Bot Completion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Take the Mercado Livre collector from "never run in a container" to publishing a valid `ofertas.json` to the landing repo, unattended.

**Architecture:** Keep the flat layout. Every collected offer is stored with a price observation; the filter judges it against that history; a new `exporter/site_updater.py` is the only consumer of `affiliate/link_resolver.py` and the only writer to the landing repo.

**Tech Stack:** Python 3.11 (Docker), undetected-chromedriver, Xvfb, SQLite, APScheduler, Docker Compose, pytest. No new Python dependency except `setuptools`; Telegram alerts use `urllib.request`.

**Spec:** `AJUSTES_RADARPROMO_BOT.md` (item ids `P0-n` / `P1-n` / `P2-n` below) and `CLAUDE.md`.

## Global Constraints

- Recurring cost near zero. No inbound ports. Secrets only in `.env` / Docker secrets.
- `undetected-chromedriver` under Xvfb; never pure `headless=True`; never solve CAPTCHA; no fixed or predictable request timing.
- Scrapers never import `affiliate/`. Selectors, rate limits, schedules and filter numbers live in `config.yaml`.
- Only Mercado Livre goes to production. Shopee, Amazon, Shein stay `ativo: false`.
- `ofertas.json`: `preco`/`preco_original` pt-BR strings; `desconto` integer; `link` and `imagem` https; `titulo + loja` unique; `loja` is the display name (`Mercado Livre`).
- Tests are pure logic: no browser, no network.
- Ask the owner before deciding anything listed under Open Decisions.

## Review Focus

1. A normal ML page that merely loads a reCAPTCHA script must not pause the store (Task 1).
2. A run with 0 cards (broken selector, soft block) must end in an alert, not look like a quiet day (Task 7).
3. An export with 0 valid offers must leave the published `ofertas.json` untouched (Task 9).
4. Lazy-loaded images (`data:` placeholder in `src`) must never reach the landing (Task 5).
5. A failed `git push` must be retried on the next run even though the file no longer differs from the local commit (Task 10).

## Open Decisions (owner approval needed; recommendation first)

| # | Question | Recommendation | Blocks |
|---|----------|----------------|--------|
| D1 | Offers without a rating | Accept when discount ≥ 30% (`desconto_minimo_sem_avaliacao_pct`) | Task 6 |
| D2 | `claude.md` is tracked in a public repo, but the uncommitted `.gitignore` ignores `CLAUDE.md` and the spec file | Drop those two ignore lines and `git mv claude.md CLAUDE.md`, so the server clone gets it | Task 1 |
| D3 | User-Agent: `CLAUDE.md` asks for rotation between runs; P1-15 says the override is itself a bot signal | Stop overriding, update `CLAUDE.md` | Task 8 |
| D4 | "Fake discount" rule | With ≥ 5 distinct days of history, compute discount against `min(preco_original, median 30d)`; below that, trust the store | Task 6 |
| D5 | Canonical URL: P1-8 proposes `produto.mercadolivre.com.br/MLB-…`, which likely does not resolve for catalog (`/p/MLB…`) links | Strip query and fragment, keep the path; confirm on real data | Task 5 |
| D6 | Where `ofertas.json` lives | `public/ofertas.json` in `radarpromo-landing` | Task 9 |

---

### Task 1: Baseline — finish the uncommitted CAPTCHA/backoff work (P0-1)

**Files:** Modify `antidetect/captcha.py`, `scrapers/mercadolivre_scraper.py`, `.gitignore`, `README.md`; Test `tests/test_captcha.py`; commit the existing `antidetect/backoff.py` work.

**Interfaces:** Produces `captcha_detectado(driver) -> bool`, matching on title, URL and visible body text only (not raw `page_source`).

- [ ] Test `test_script_recaptcha_em_pagina_normal_nao_detecta`: HTML containing `<script src="https://www.google.com/recaptcha/api.js">` with visible text "Ofertas" → `False`. Update the fake driver and existing tests to the new inputs.
- [ ] Run `pytest tests/test_captcha.py -q`: the new test fails; implement; passes.
- [ ] Proxy rotation: a new `ProxyManager` per run means `get_proxy()` always returns the first proxy. Use `get_proxy_aleatorio()` in the ML scraper.
- [ ] Apply D2.
- [ ] `pytest -q` all pass; commit in two commits (captcha/backoff, rename).

### Task 2: Container boots (P0-2 to P0-6)

**Files:** Modify `antidetect/driver_factory.py`, `Dockerfile`, `docker-compose.yml`, `requirements.txt`; Test `tests/test_driver_factory.py`.

**Interfaces:** Produces `versao_major(saida: str) -> int | None`.

- [ ] Test: `versao_major("Chromium 141.0.7390.54 built on Debian") == 141`; `versao_major("") is None`.
- [ ] Implement; `criar_driver` passes `version_main` from `chromium --version`, adds `--no-sandbox` and `--disable-dev-shm-usage`.
- [ ] `requirements.txt`: add `setuptools`. Dockerfile: add `tzdata`; CMD `rm -f /tmp/.X99-lock; Xvfb :99 -screen 0 1920x1080x24 & sleep 2; exec python main.py`. Compose: `TZ=America/Sao_Paulo`.
- [ ] `docker compose build && docker compose up -d && docker compose restart`: logs show Chrome starting both times, no `SessionNotCreatedException`. Commit.

### Task 3: Storage and schema (P0-7, P1-12/13, P2-19)

**Files:** Modify `data/models.py`, `data/dedup.py`, `docker-compose.yml`, `.gitignore`, `.dockerignore`, `deploy/backup_sqlite.sh`; Test `tests/test_dedup.py`.

**Interfaces:** Produces `DB_PATH` from env (default `storage/radarpromo.db`, parent created); columns `imagem TEXT`, `cupom TEXT`, `categoria TEXT`, `exportado_em TEXT`; table `precos(produto_id, preco, visto_em)`; `salvar_ou_atualizar(conn, produto)` upserts and always inserts one `precos` row; `mediana_preco(conn, url: str, dias: int = 30, min_dias: int = 5) -> float | None` over observations before today. `deve_republicar` is removed (reposting rules return with the WhatsApp sender).

- [ ] Tests: `criar_tabelas` on a DB holding the old schema adds the four columns and keeps its row; saving twice gives 1 product and 2 `precos` rows; `mediana_preco` is `None` with 4 distinct days and `100.0` for `[90,100,100,110,120]`.
- [ ] Implement (migration: `PRAGMA table_info` then `ALTER TABLE ADD COLUMN`); `main.py` saves every collected offer, before filtering.
- [ ] Volume `./storage:/app/storage`; ignore `storage/`; point the backup script at it. `pytest -q`; commit.

### Task 4: First real run — validation gate (P1-17)

**Files:** Create `tests/fixtures/ml_card.html`; Modify `config.yaml` if selectors drifted.

- [ ] Run one collection in the container; record card count, empty-field counts, and whether CAPTCHA fired.
- [ ] Run twice, then `SELECT url FROM produtos`: record whether the same product appears under different URLs.
- [ ] Save real card markup (links, image attributes, price with cents) as the fixture. Fix selectors; commit. **Report results to the owner before Task 5.** A block here means revisiting proxies before anything else.

### Task 5: Mercado Livre data quality (P1-8 to P1-10)

**Files:** Modify `scrapers/mercadolivre_scraper.py`, `config.yaml`, `data/dedup.py`; Test `tests/test_mercadolivre_scraper.py`.

**Interfaces:** Produces `canonicalizar_url(url: str) -> str`, `_montar_preco(inteiro: str, centavos: str | None) -> float | None`, `_escolher_imagem(atributos: dict) -> str | None`; offer dict gains `imagem`.

- [ ] Tests: `canonicalizar_url("https://www.mercadolivre.com.br/x/p/MLB123?searchVariation=1#t=2") == "https://www.mercadolivre.com.br/x/p/MLB123"`; `_montar_preco("1.499","90") == 1499.90`; `_montar_preco("149",None) == 149.0`; `_escolher_imagem({"src":"data:image/gif;base64,R0","data-src":"https://i/a.jpg"}) == "https://i/a.jpg"`; only a `data:` src → `None`.
- [ ] Implement; add `preco_atual_centavos`, `preco_original_centavos`, `imagem` selectors from the Task 4 fixture. Ad redirect links (`click1.…`) that cannot be canonicalized are skipped.
- [ ] `pytest -q`; real run shows unique URLs, images filled, cents correct. Commit.

### Task 6: Filter with ratings and history (P1-11, P1-12) — needs D1, D4

**Files:** Modify `filtro.py`, `config.yaml`, `main.py`; Test `tests/test_filtro.py`.

**Interfaces:** Produces `desconto_real(preco_atual: float, preco_original: float, mediana: float | None) -> float`; `main.py` overwrites `desconto_pct` with it (stored too) before `filtrar_ofertas`.

- [ ] Tests: `desconto_real(80,200,100) == 20.0`; `desconto_real(80,100,None) == 20.0`; `desconto_real(110,200,100) == 0.0`; rating `None` with discount 30 approved, with 29 rejected; rating 3.5 rejected at any discount.
- [ ] Implement; `pytest -q`; commit.

### Task 7: No silent failures (P1-14)

**Files:** Create `alertas.py`; Modify `main.py`, `scrapers/mercadolivre_scraper.py`; Test `tests/test_main.py`, `tests/test_alertas.py`.

**Interfaces:** Produces `enviar_alerta(texto: str) -> None` (Telegram via `urllib`; logs only when `TELEGRAM_BOT_TOKEN`/`TELEGRAM_CHAT_ID` are empty; never raises). `config.yaml`: `alertas.execucoes_vazias: 3`.

- [ ] Tests: third consecutive empty run alerts exactly once; a non-empty run resets the count; an exception in store A still runs store B; a CAPTCHA alerts and does not reset the backoff; a network error inside `enviar_alerta` does not propagate.
- [ ] Implement; the scraper stops swallowing exceptions, `rodar_pipeline_completo` catches per store. `pytest -q`; commit.

### Task 8: User-Agent and scheduler (P1-15, P1-16) — needs D3

**Files:** Modify `main.py`, `config.yaml`, `scrapers/mercadolivre_scraper.py`; delete `antidetect/user_agents.py` and its test if D3 is accepted; Test `tests/test_main.py`.

**Interfaces:** Produces `agendar(scheduler, config: dict) -> None`.

- [ ] Test: ML with 3 `horarios_execucao` registers 3 cron jobs with `max_instances=1`, `coalesce=True`, `misfire_grace_time=3600`, `jitter=900` (config `agendamento.jitter_segundos`); inactive stores register none.
- [ ] Implement; remove the blocking run before `scheduler.start()` (first run becomes a one-off job). `pytest -q`; commit.

### Task 9: Exporter in dry run (P2-18, P2-20) — needs D6

**Files:** Create `exporter/__init__.py`, `exporter/site_updater.py`; Modify `main.py`, `Dockerfile` if needed; Test `tests/test_site_updater.py`.

**Interfaces:** Consumes `resolver_link(url, loja)`, the Task 3 columns. Produces `selecionar(conn, limite: int = 12) -> list[Row]` (seen in last 24 h, passes the filter, discount descending), `montar_payload(linhas, agora) -> dict`, `publicar(conn) -> bool`. Previously exported offers stay eligible: the landing shows what is current; `exportado_em` is a record.

- [ ] Tests: `149.9 → "149,90"`, `1499 → "1.499,00"`; item keys equal the spec contract (including `id` = `MLB…` and `cupom: ""`); rows with non-https `imagem`/`link` or duplicate `titulo+loja` are dropped; max 12, highest discount first; older than 24 h excluded; zero valid rows → returns `False`, existing file unchanged; unchanged offers (ignoring `atualizado_em`) → no rewrite.
- [ ] Implement; `DRY_RUN=true` writes `storage/ofertas.json` only. Called after each pipeline run.
- [ ] Check a real output against `radarpromo-landing/src/types.ts`. Commit.

### Task 10: Real push (P2-18, P2-21)

**Files:** Modify `exporter/site_updater.py`, `.env.example`, `Dockerfile`, `docker-compose.yml`, `README.md`; Test `tests/test_site_updater.py`.

**Interfaces:** Env `LANDING_REPO_PATH`, `LANDING_GIT_BRANCH`, `DRY_RUN` (default `true`), plus `TZ`, `DB_PATH`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` in `.env.example`.

- [ ] Tests against a local bare repo: changed content creates one commit and pushes; unchanged creates none; after a failed push the next call pushes the pending commit; a failure sends an alert.
- [ ] Implement with `subprocess` git (`pull --rebase`, add, commit, push). Image gets `git`, `openssh-client`; mount the landing clone and a deploy key scoped to that repo only (owner creates it).
- [ ] `pytest -q`; commit.

### Task 11: Operations and go-live (P2-22, P2-23)

**Files:** Modify `deploy/backup_sqlite.sh`, `README.md`; Create `deploy/radarpromo.cron`.

- [ ] Backup also copies to `BACKUP_DIR_2` (second disk or private repo clone) when set; cron line documented and installed.
- [ ] On the server: install the systemd unit and cron; run 24 h with `DRY_RUN=true`; review logs, DB and JSON with the owner.
- [ ] Owner approves → `DRY_RUN=false`; confirm the landing repo received the commit.

---

## Outside this plan

- Landing repo: read `ofertas.json` instead of the mock, centralize the WhatsApp link, add the affiliate notice.
- Image generator, captions, WhatsApp sending: need their own spec.
- Shopee, Amazon, Shein scrapers; real affiliate link generation (waiting on account approval).
- Authenticated proxies: Chrome's `--proxy-server` ignores `user:pass`; solve when a provider is chosen.
