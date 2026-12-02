# RadarPromo Bot — Avaliação do repo e ajustes antes de alimentar a landing

Avaliado: `felipemacielux/radarpromo_bot` @ `1fbb999` (2 commits, ~1.100 linhas). 23 testes passam (precisa de `setuptools`, ver P0-4).
Limite da avaliação: li todo o código, mas **não consegui abrir o Chrome aqui**. Os itens marcados *(validar)* são prováveis e devem ser confirmados no primeiro run no servidor.

## O que já está bom (manter)
- Histórico git limpo: nenhum `.env`, `.db`, chave ou proxy com credencial em nenhum commit. Seguro ter ficado público.
- Separação de responsabilidades (scraper → filtro → dedup; afiliado isolado em `affiliate/`), seletores e rate limit em `config.yaml`, nenhuma porta exposta, `restart: unless-stopped`, unit systemd e script de backup.
- `link_resolver` em passthrough é exatamente o combinado.

## Estado real vs. o que a doc diz
- Só **Mercado Livre** coleta de verdade. Shopee, Amazon e Shein retornam `[]`.
- **Não existe** (apesar de citado no plano): histórico de preço, imagem do produto, cupom, gerador de imagem, legenda, envio ao WhatsApp, `site_updater`. O repo é só o módulo de coleta.
- `link_resolver` não é chamado em lugar nenhum; `horarios_execucao` do `config.yaml` é ignorado (o `main.py` roda a cada 6 h).

---

## P0 — Corrigir antes do primeiro `docker compose up`

1. **`claude.md` → `CLAUDE.md`.** No Ubuntu (case-sensitive) o Claude Code não carrega `claude.md`. `git mv claude.md CLAUDE.md`.
2. **Chrome como root no container *(validar)*.** `driver_factory.py` não passa `--no-sandbox`/`--disable-dev-shm-usage`; Chrome recusa subir como root no Docker. Adicionar as duas flags (ou criar usuário não-root no Dockerfile).
3. **Versão do driver *(validar)*.** `uc.Chrome()` baixa o ChromeDriver mais novo; o Chromium do Debian pode estar em outra versão → `SessionNotCreatedException`. Passar `version_main=<major do chromium instalado>` (ler de `chromium --version`).
4. **`setuptools` no `requirements.txt`.** `undetected-chromedriver` importa `distutils`, removido no Python 3.12+. Funciona no Docker (3.11), mas quebra se rodar no host Ubuntu 24.04.
5. **Xvfb com lock velho.** O `CMD` faz `Xvfb :99 &`. Em `restart`, o container mantém `/tmp/.X99-lock` e o Xvfb não sobe. Trocar por: `sh -c "rm -f /tmp/.X99-lock; Xvfb :99 -screen 0 1920x1080x24 & sleep 2; exec python main.py"` (ou `xvfb-run`).
6. **Fuso horário.** Container roda em UTC. Adicionar `TZ=America/Sao_Paulo` no compose (e `tzdata` na imagem).
7. **Banco dentro da pasta de código.** `data/` é pacote Python *e* volume (`./data:/app/data`), e o `.gitignore` só cobre `*.db` (não `-wal/-journal`). Mover o banco para `/app/storage` com `DB_PATH` por env e volume `./storage:/app/storage`; ajustar `backup_sqlite.sh`.

## P1 — Corrigir dados (afetam diretamente o que vai para a landing)

8. **URL do ML sem canonicalizar *(validar)*.** Links da listagem costumam vir com parâmetros/fragmento de tracking que mudam a cada carga; `url` é `UNIQUE`, então o mesmo produto pode virar várias linhas e o dedup falha. Confirme com `SELECT url FROM produtos` após 2 execuções. Corrigir: extrair o ID `MLB…` e guardar URL limpa (`https://produto.mercadolivre.com.br/MLB-…`).
9. **Falta `imagem`.** O `OfferCard` da landing exige. Capturar o `<img>` do card (atenção: lazy-load, o `src` pode ser placeholder; usar `data-src`/`srcset` e rolar a página antes). Nova coluna `imagem`.
10. **Preço sem centavos.** O seletor `.andes-money-amount__fraction` só traz a parte inteira (149,90 vira 149). Somar o `__cents` correspondente.
11. **Produtos sem avaliação são descartados.** `filtro.py` faz `avaliacao or 0` contra mínimo 4.0; cards da listagem do ML muitas vezes não têm nota → pode zerar o resultado. Decidir: aceitar `None` (recomendado, com desconto maior) ou exigir nota.
12. **Desconto "falso" não é detectado.** O desconto usa só o preço riscado da própria loja. Criar tabela `precos(produto_id, preco, visto_em)` e gravar **toda** observação; o filtro compara com a mediana dos últimos 30 dias. Hoje, produto visto há <7 dias nem é atualizado (`deve_republicar` bloqueia o `UPDATE`), então não há histórico nenhum.
13. **`ultima_vez_visto` faz papel duplo.** Separar "visto" (atualiza sempre) de "publicado/exportado" (`exportado_em`/`postado_em`). Sem isso, a lógica de não repetir oferta mistura os dois.
14. **Falha silenciosa.** `buscar_ofertas` engole exceção e retorna `[]`; um seletor quebrado ou bloqueio parece "dia sem ofertas". Adicionar: `try/except` por loja no `rodar_pipeline_completo`, detecção de CAPTCHA/bloqueio (pausar a loja com backoff, como o `CLAUDE.md` manda), e **alerta** (Telegram) após N execuções com 0 ofertas.
15. **User-Agent incoerente.** A lista mistura Windows/Mac/Firefox, mas o navegador real é Chromium Linux. Essa divergência (UA × plataforma/client hints × versão) é sinal de bot. Melhor **não sobrescrever** o UA, ou derivá-lo do Chromium instalado.
16. **Agendador.** Usar `max_instances=1`, `coalesce=True`, `misfire_grace_time`, e honrar `horarios_execucao` do `config.yaml`. Evitar o scrape bloqueante antes do `scheduler.start()`.
17. **Seletores de 08/09.** Têm 3 meses. Fazer um run de teste e conferir contagem de cards e campos antes de confiar.

## P2 — O que falta para "encaminhar os dados para a landing"

18. **Novo módulo `exporter/site_updater.py`** (o bot ainda não tem). Lê o SQLite, aplica `resolver_link()` (único lugar que toca afiliado) e grava `ofertas.json` no formato abaixo, valida o schema, e só dá `git commit/push` se o conteúdo mudou.
19. **Colunas novas em `produtos`:** `imagem`, `cupom` (pode ser vazio), `categoria` (opcional), `exportado_em`. Criar migração simples (`ALTER TABLE ... ADD COLUMN` com checagem), porque `CREATE TABLE IF NOT EXISTS` não altera tabela existente.
20. **Seleção para a landing, sem depender do WhatsApp:** ofertas das últimas 24 h, ordenadas por desconto (a 1ª vira o Hero), sem repetidas; gravar 10–12 (a landing mostra 9 e, acima disso, "Ver mais ofertas no grupo").
21. **`.env.example`:** acrescentar `TZ`, `DB_PATH`, `LANDING_REPO_PATH`, `LANDING_GIT_BRANCH`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `DRY_RUN`. O push usa **deploy key** SSH com escrita só no repo `radarpromo-landing`.
22. **Backup:** o cron do `backup_sqlite.sh` não é instalado por nada; documentar/instalar. Cópia fica no mesmo disco, então acrescentar cópia para 2º disco ou repo privado.
23. **Lojas:** subir para produção só com Mercado Livre (já validado) e expandir depois. A landing funciona com uma loja só.

### Contrato do `ofertas.json` (compatível com `radarpromo-landing/src/types.ts`)

```json
{
  "atualizado_em": "2026-12-02T18:00:00-03:00",
  "ofertas": [
    {
      "id": "MLB123456789",
      "titulo": "…",
      "preco": "149,90",
      "preco_original": "249,90",
      "desconto": 40,
      "imagem": "https://…",
      "cupom": "",
      "link": "https://…",
      "loja": "Mercado Livre"
    }
  ]
}
```

Regras: `preco`/`preco_original` string pt-BR; `desconto` inteiro; `link` e `imagem` `https`; `titulo + loja` único; `loja` com nome de exibição (não o slug `mercadolivre`).

---

## Ordem sugerida para o Claude Code no servidor

1. P0-1 a P0-7 → `docker compose build` → run único de teste, conferir se o Chrome sobe e quantos cards o ML retorna.
2. P1-8 a P1-11 → conferir no banco: URLs únicas, imagem preenchida, centavos corretos.
3. P1-12 a P1-14 e P1-16 (histórico, status, alertas, agendador).
4. P2-18 a P2-21 → `ofertas.json` gerado em `DRY_RUN` (sem push), validar contra o `types.ts` e depois ligar o push.
5. Instalar o serviço systemd e o cron de backup; deixar 24 h rodando antes de ligar o push real.

Pendências fora deste repo: landing precisa ler `ofertas.json` em vez do mock, centralizar o link do WhatsApp e ganhar o aviso de afiliado (ver `PLANO_FINAL_RADARPROMO.md`, seção 3.4). A estrutura de pastas proposta lá com `src/` está **superada**: manter o layout plano atual do repo.