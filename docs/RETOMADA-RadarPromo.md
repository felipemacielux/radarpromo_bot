# RETOMADA RadarPromo — status on 2026-12-02

Read this first, then the plan: `docs/superpowers/plans/2026-12-02-radarpromo-completion.md`.
Spec: `AJUSTES_RADARPROMO_BOT.md`. Branch: `feat/completar-bot` (local only, nothing pushed).
Execution method chosen by the owner: native (inline), one review of the whole branch at the end.

## Progress

| Task | Status |
|---|---|
| 1 CAPTCHA/backoff, proxy rotation, `CLAUDE.md` | done |
| 2 Chrome and Xvfb in Docker | done |
| 3 Database in `storage/`, price history | done |
| 4 First live run | done |
| 5 Stable URLs, cents, images | done |
| 6 Ratings and fake discount filter | done |
| 7 Alerts (block, failure, 3 empty runs) | done |
| 8 Scheduler with jitter | done |
| 9 Affiliate links and `ofertas.json` (dry run) | done |
| **10 Push to the landing repo** | **next** |
| 11 Backup, systemd, 24 h dry run, go-live | pending |
| Final review of the whole branch (from `1fbb999`) | pending |

74 tests passed after Task 9.

## Affiliate links (Mercado Livre)

- The official share link (`meli.la/...`) opens the owner's social profile page with `matt_word`, `matt_tool` and a per-link `ref` code.
- Owner's test of the shortened version (product URL + `matt_word` + `matt_tool`), phone on mobile data, incognito: **price R$ 159,90 shown, but no click in the dashboard** (checked the same day).
- So automatic parameters are **not confirmed**: keep `ML_AFFILIATE_ATIVO=false`. The manual list is the working method.
- Manual method: `storage/links_pendentes.csv` -> create links in the dashboard -> add `product_url,affiliate_link` lines to `storage/links_afiliados.csv`.
- To check tomorrow: did the click appear late? Does a click on the official `meli.la` link appear (control test)? If only the official one counts, the options are staying manual, or logged-in browser automation, which needs the owner's explicit go-ahead after reading the affiliate terms (account ban risk). Nothing logged-in is built.

## Decisions taken during execution

- Product URL = path + `?pdp_filters=item_id:<wid>`. Stripping all parameters showed a higher price (R$ 1.009,48 instead of R$ 906,13).
- Ad redirect links (`click1...`) are skipped.
- No User-Agent override (it caused the block); `account-verification` counts as a block.
- Offers without an affiliate link are not exported (`EXIGIR_LINK_AFILIADO=true`).
- Export: up to 12 offers seen in the last 24 h; the crossed-out price is derived from the real discount.
- Listing prices sometimes omit cents (R$ 2.629 vs R$ 2.629,99 on the product page).

## Waiting on the owner

- Telegram: dedicated phone number, bot token and chat ID in `.env` (not in chat).
- Deploy key with write access to `radarpromo-landing` only.
- Affiliate terms: which WhatsApp groups/channels are accepted, and whether they must be registered.
- Server access for Task 11.

## Environment notes

- Mercado Livre started redirecting this PC to account verification on 2026-12-02 after many test runs. Do one live run first and do not repeat it if blocked.
- The project's `.venv` is broken (points to another user's Python). Recreate it, or use a temporary one: `pip install -r requirements.txt`, then `pytest -q`.
- `.env` and `storage/` exist only on this PC and are git-ignored.
- The execution ledger is in `.superpowers/sdd/2026-12-02-radarpromo-completion/progress.md` (git-ignored).

## Outside the current plan

Image generator and WhatsApp sending (need their own spec); landing page reading `ofertas.json`; Shopee, Amazon, Shein.
