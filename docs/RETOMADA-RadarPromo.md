# RETOMADA RadarPromo — status on 2026-12-21

Read this first, then the plan: `docs/superpowers/plans/2026-12-02-radarpromo-completion.md`.
Spec: `AJUSTES_RADARPROMO_BOT.md`. Branch: `feat/completar-bot` (pushed to origin on 2026-12-18; no PR yet).
Execution method chosen by the owner: native (inline), one review of the whole branch at the end.

## Progress

| Task | Status |
|---|---|
| 1 to 9 (anti-detection, Docker, database, filter, alerts, scheduler, `ofertas.json` dry run) | done |
| Extra: Webshare IP auto-authorization (`antidetect/webshare.py`) | done, not yet run against a real IP change |
| First run on the server (Docker) | done 2026-12-21, **blocked by Mercado Livre through the Webshare proxy**; retry without proxy on 2026-12-22 |
| 10 Push to the landing repo | pending |
| 11 Backup, systemd, 24 h dry run, go-live | pending |
| Final review of the whole branch (from `1fbb999`) | pending |

81 tests passed on 2026-12-18.

## Next step (2026-12-22): retry without proxy

Server: `radar@srvradar` (192.168.24.20), project in `~/radarpromo`, landing clone in `~/radarpromo/landing`, deploy key `~/.ssh/radarpromo_landing`. Container is **stopped** (`docker compose down`).
What happened on 2026-12-21: first runs returned 0 offers (Webshare IP not authorized: the `.env` lacked `WEBSHARE_API_KEY`, and the free slot held an old IP, now fixed and auto-managed). After the proxy worked, Mercado Livre answered with CAPTCHA/block and the store was paused with backoff.
Decision by the owner: wait some hours, then run **once without proxy** (server's residential IP): `sed -i 's/^PROXY_LIST=/#PROXY_LIST=/' .env && git pull && docker compose up -d --build && docker compose logs -f`. If it blocks again, `docker compose down`, read the `marcador=` log line, and consider a paid residential proxy (needs IP-whitelist auth: Chrome ignores user:pass; or a code change).
New log lines: `Coleta vazia: ...` (+ `storage/coleta_vazia.png`), `Webshare: IP ... autorizado`, and the CAPTCHA marker/title/URL.

## Older next step: first run on the server

Instructions given to the owner: clone the branch, copy `.env` from the dev PC, add `WEBSHARE_API_KEY`,
`docker compose up -d --build`, `docker compose logs -f`. The bot scrapes once on startup.
On CAPTCHA, block, zero offers or error: `docker compose down` and read the log; do not restart repeatedly.
Unverified: Docker build on the server, scraping through the Webshare proxies, propagation delay of a new IP authorization.

## Telegram and proxies

- Telegram alerts: working, test message received (from the dev PC).
- Webshare free plan, 10 proxies, IP authorization (Chrome `--proxy-server` takes no credentials). One authorized IP slot; API works on the free plan.
- The server's public IP is dynamic (it changed on 2026-12-18). The bot replaces only the IP it recorded in `storage/webshare_ip.txt`; a manually authorized IP is never removed, only reported.
- `PROXY_LIST` must be on a single line.

## Affiliate links (Mercado Livre)

- The official share link (`meli.la/...`) opens the owner's social profile page with `matt_word`, `matt_tool` and a per-link `ref` code.
- Owner's test of the shortened version (product URL + `matt_word` + `matt_tool`), phone on mobile data, incognito: price shown, but **no click in the dashboard**.
- So automatic parameters are **not confirmed**: keep `ML_AFFILIATE_ATIVO=false`. The manual list is the working method.
- Manual method: `storage/links_pendentes.csv` -> create links in the dashboard -> add `product_url,affiliate_link` lines to `storage/links_afiliados.csv`.
- Still to check: did the click appear late? Does a click on the official `meli.la` link appear? If only the official one counts, the options are staying manual, or logged-in browser automation, which needs the owner's explicit go-ahead after reading the affiliate terms (account ban risk). Nothing logged-in is built.

## Decisions taken during execution

- Product URL = path + `?pdp_filters=item_id:<wid>`. Stripping all parameters showed a higher price.
- Ad redirect links (`click1...`) are skipped.
- No User-Agent override (it caused the block); `account-verification` counts as a block.
- `ofertas.json` never carries product or affiliate links: every offer's `link` is `WHATSAPP_GROUP_LINK` (env, https). Without it nothing is exported. `links_pendentes.csv` and `EXIGIR_LINK_AFILIADO` were removed from the exporter; `link_resolver` stays for the future WhatsApp sender. Reason: unconfirmed whether the affiliate terms allow public landing pages.
- Export: up to 12 offers seen in the last 24 h; the crossed-out price is derived from the real discount.
- Listing prices sometimes omit cents.

## Landing hosting (GitHub Pages)

- Landing pushed 2026-12-21 (`71a4bec`, public repo `radarpromo-landing`) with `.github/workflows/deploy.yml` and `public/CNAME` = `radarpromobr.com.br`. Internal files (`.agents/`, `claude.md`, `skills-lock.json`) are git-ignored.
- Owner still to do: Settings -> Pages -> Source = "GitHub Actions"; DNS at Registro.br (4 A records 185.199.108-111.153 on the apex, CNAME `www` -> `felipemacielux.github.io`); then "Enforce HTTPS".
- The landing still uses `mockOfertas.ts`; it does not read `ofertas.json` yet.
- Dev PC once could not resolve `github.com` (system DNS); it recovered on its own.

## Waiting on the owner

- Log of the first server run.
- WhatsApp group link (Business account, dedicated number; phone currently broken). Replace `PLACEHOLDER` in `CTAButton.tsx`, set `WHATSAPP_GROUP_LINK` in the server `.env`, enable member approval.
- Deploy key with write access to `radarpromo-landing` only (Task 10).
- Affiliate terms: which WhatsApp groups/channels are accepted, and whether they must be registered.

## Environment notes

- The GitHub account blocks pushes with the private email: this repo's local `user.email` is set to the noreply address.
- The dev PC has no `pytest`; use a temporary venv: `pip install -r requirements.txt pytest`, then `pytest -q`.
- Mercado Livre redirected the dev PC to account verification on 2026-12-02 after many test runs.
- `.env` and `storage/` are git-ignored; each machine has its own.
- `.env.example` still lacks `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`.

## Outside the current plan

Image generator and WhatsApp sending (need their own spec); landing page reading `ofertas.json`; Shopee, Amazon, Shein.
