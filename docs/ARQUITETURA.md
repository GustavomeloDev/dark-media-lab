# Dark Media Lab — Arquitetura

> Documento vivo. Registra o que **existe** no código (v0.1) e o que está **planejado**. Itens planejados estão sempre marcados como tal.

## 1. Análise do projeto (resumo)

O pedido descreve uma operação de mídia com 3 canais faceless e 13 módulos. O risco principal **não é técnico**: é produzir em volume conteúdo genérico, impreciso ou que viole direitos/políticas — e perder monetização. Por isso a arquitetura foi desenhada em torno de quatro princípios:

1. **Dados reais ou nenhum dado.** Sinais de tendência só entram por coletores de fontes reais; nada é simulado. Telas sem integração mostram estado vazio honesto.
2. **Checagem antes de escala.** Afirmações factuais são entidades no banco; roteiro sem fonte ou com afirmação pendente **não pode ser aprovado**.
3. **Humano no comando.** IA e templates geram rascunhos; aprovação de roteiro e de publicação exige uma pessoa (com nome registrado). Alterar algo aprovado derruba a aprovação.
4. **Nicho = configuração.** Canais são linhas no banco (palavras-chave, buscas, artigos monitorados, diretrizes). Novo nicho não exige código.

## 2. Arquitetura técnica

**Monólito modular local**, um processo Python:

| Camada | Escolha | Por quê |
|---|---|---|
| Web/API | FastAPI + Jinja2 (HTML renderizado no servidor) | Sem build de front-end, roda em qualquer máquina, formulários simples e robustos. |
| Banco | SQLite via SQLAlchemy 2 | Arquivo único, zero instalação; troca para PostgreSQL mudando `DML_DATABASE_URL`. |
| Migrações e backup | Alembic + API de backup do SQLite (`app/dbtools/`) | Esquema versionado sem recriar o banco; backups consistentes e verificados (ver §5.1). |
| Validação | Pydantic v2 | Toda entrada (formulário, CSV, JSON de IA) passa por esquema. |
| Integrações | Módulos isolados em `app/integrations/` com contrato comum (`SignalData`, `CollectResult`) | Uma integração quebrada não derruba as outras; fácil adicionar fontes. |
| IA | `anthropic` SDK (Claude), opcional | Saída estruturada por JSON Schema; sem chave, o sistema funciona em modo template/manual. |
| Tarefas | `BackgroundTasks` do FastAPI | Coleta do radar fora da requisição. Fila dedicada (planejado) só quando houver agendamento diário. |
| Logs | `logging` com arquivo rotativo + tabela `run_logs` | Auditoria de cada coleta/chamada de IA na tela "Integrações e logs". |

Por que não microsserviços / React / Docker agora: para um operador local, cada um desses adiciona custo de manutenção sem ganho no MVP. A separação em camadas (`domain` puro, `integrations`, `services`, `web`) permite extrair partes depois.

## 3. Ferramentas e APIs — o que é realmente utilizável

Legenda: ✅ implementado e testado ao vivo · 🟡 possível, exige credencial/aprovação · ⛔ sem API pública conhecida (uso manual).
Situação conforme o conhecimento disponível e testes de rede feitos em 20/12/2026. **Reconfirmar na documentação oficial antes de implementar cada item.**

| Ferramenta | Situação | Observações |
|---|---|---|
| Google Trends — "em alta" (RSS `trends.google.com/trending/rss?geo=BR`) | ✅ | Sem credencial. Não é API documentada; pode mudar. Dá volume aproximado de buscas e notícias associadas. |
| Google Trends — API oficial | 🟡 | Anunciada em acesso restrito (alfa). Pedir acesso; até lá, só o RSS. |
| Google Notícias (RSS de busca) | ✅ | Sem credencial. Termos: uso pessoal/não comercial — usar só como radar interno, nunca republicar. Limita rajadas (429): o coletor espaça chamadas. |
| Wikimedia Pageviews API | ✅ | Oficial, sem credencial. Mede crescimento de interesse (7d vs 21d). Recomenda User-Agent com contato (`DML_CONTACT`). |
| YouTube Data API v3 | 🟡 | Chave do Google Cloud. Busca, estatísticas públicas de vídeos, concorrência. Cota diária limitada (busca é cara). **Próxima etapa.** |
| YouTube Analytics API | 🟡 | OAuth do dono do canal. Retenção, origem de tráfego, receita/RPM (se monetizado). |
| Upload no YouTube via API | 🟡 | OAuth; projetos de API não auditados publicam vídeos como **privados** até passar por auditoria. |
| TikTok Creative Center / Creator Search Insights | ⛔ | Interfaces web/app, sem API pública para isso. Uso manual; registrar achados como evidência (link). |
| TikTok Content Posting / Display API | 🟡 | App precisa de revisão; apps não auditados publicam só como privado. |
| TikTok Research API | ⛔ | Restrita a pesquisadores acadêmicos qualificados. |
| Instagram Graph API (Reels: publicação e insights) | 🟡 | Conta Business/Creator + app Meta aprovado. |
| Reddit API | 🟡 | Exige app OAuth registrado e respeito aos termos de dados; acesso anônimo foi bloqueado (403) nos testes. |
| Claude API (Anthropic) | ✅ código / 🟡 credencial | Implementado com saída estruturada e fallback de recusa. Credencial: `ant auth login` ou `ANTHROPIC_API_KEY`. Testado com cliente simulado; **sem teste ao vivo** (sem credencial neste ambiente). |
| ElevenLabs (narração) | 🟡 | API pública; endpoint com timestamps permite legendas com tempo **real** (hoje o SRT é estimado). |
| Sora (OpenAI) | 🟡 | Geração de vídeo via API da OpenAI — confirmar acesso, preço e termos de uso comercial. |
| Veo (Google) | 🟡 | Via Gemini API / Vertex AI. O app **Flow** é interface web, sem API. |
| Nano Banana (Gemini image) | 🟡 | Via Gemini API. |
| CapCut | ⛔ | Sem API pública de edição conhecida. O sistema entrega roteiro, SRT e prompts para montagem manual. |

## 4. Estrutura de diretórios

```
dark-media-lab/
├── app/
│   ├── __main__.py          # python -m app  → servidor local
│   ├── main.py              # fábrica da aplicação, filtros, tratamento de erros
│   ├── config.py            # configurações (.env, prefixo DML_)
│   ├── db.py / models.py    # banco e modelos
│   ├── migrations/          # Alembic: env.py, script.py.mako, versions/0001_baseline_v0_1.py
│   ├── dbtools/             # segurança do banco: migrations.py (estado/migrar), backup.py
│   │                        # (backup/verificar/restaurar), __main__.py (CLI python -m app.dbtools)
│   ├── schemas.py           # validação de formulários
│   ├── seed.py              # 3 canais iniciais (dados, não código)
│   ├── domain/              # regras puras, sem I/O (testáveis isoladamente)
│   │   ├── enums.py         # vocabulário controlado
│   │   ├── scoring.py       # SCORE DE OPORTUNIDADE + categorias
│   │   ├── hooks.py         # 10 estruturas de gancho + checagens
│   │   ├── scripts.py       # presets de duração, batidas, orçamento de palavras
│   │   ├── captions.py      # SRT
│   │   ├── production.py    # limites do texto na tela e do prompt de imagem (só avisos)
│   │   └── pipeline.py      # travas de aprovação
│   ├── integrations/        # fontes externas, cada uma isolada
│   │   ├── base.py          # contrato + polite_get (espaçamento e retry)
│   │   ├── google_trends.py, google_news.py, wikipedia.py
│   │   └── llm.py           # Claude (opcional)
│   ├── services/            # orquestração (radar, geração, persistência, pedido de produção)
│   └── web/                 # rotas, templates, CSS/JS
├── producao/                # fila de vídeo: projeto à parte, com dependências e testes próprios
├── tests/                   # 82 testes (domínio, integrações simuladas, fluxo web, banco)
│   └── fixtures/schema_v0_1.sql  # esquema exato da v0.1, para simular bancos existentes
├── docs/                    # arquitetura, plano, decisões, modelo CSV
├── alembic.ini              # para o comando `alembic` (desenvolvimento)
├── data/  logs/             # banco SQLite, data/backups/ e logs (fora do controle de versão)
└── .env.example
```

## 5. Banco de dados

```
channels ─┬─< trend_signals            (sinais brutos coletados; nunca criados à mão)
          ├─< opportunities ─< evidence (12 campos + score 0-100 + categoria)
          └─< pautas ─┬─< sources
                      ├─< claims ─> sources   (afirmação + tipo + verificada?)
                      ├─< hooks               (estrutura, origem, avaliação 6×1-5, avisos)
                      ├─< scripts ─< scenes   (batida, narração, tela, retenção, prompts, câmera, SFX…)
                      └─< calendar_entries ─> scripts  (plataforma, título/legenda adaptados, status, link)
run_logs                                     (auditoria de coletas e chamadas de IA)
```

Regras gravadas no domínio (e testadas):
- `opportunity`: sem evidência com link → `s_interest = 0` e categoria nunca é EXPLOSIVO/ALTO_POTENCIAL.
- `script` → `aprovado` exige: ≥1 fonte, todas as afirmações verificadas, classificação de afirmações quando o canal exige (canal Bíblia), nenhuma cena com `[ ]`, título e nome de quem aprova.
- Pedido de produção exige roteiro `aprovado` **e** nenhum bloqueio de aprovação no momento do download, conferidos na mesma leitura do banco.
- `claim` factual só é marcada como verificada com fonte vinculada.
- Editar roteiro aprovado → volta para `revisao`. Editar item aprovado do calendário → volta para `pronto`.
- `calendar_entry` → `aprovado/publicado` exige roteiro aprovado e título adaptado; `publicado` exige link real.
- Título idêntico em duas plataformas da mesma pauta gera aviso (adaptar, não duplicar).

### 5.1 Migrações, backup e restauração (v0.2)

**Migrações (Alembic).** `create_all` foi removido: o esquema só muda por arquivos em `app/migrations/versions/`. A revisão `0001` (linha de base) cria exatamente o esquema da v0.1 — verificado por comparação estrutural com o esquema extraído de um banco gerado pelo código da v0.1 (`tests/fixtures/schema_v0_1.sql`).

Ao iniciar, `prepare_database()` classifica o banco e age assim:

| Estado | Como é detectado | Ação automática |
|---|---|---|
| vazio | arquivo inexistente ou sem tabelas | cria pelo histórico de migrações |
| legado (v0.1) | sem `alembic_version` e estrutura idêntica à linha de base | backup + `stamp 0001` (nenhuma tabela é tocada) |
| atualizado | revisão = mais recente | nenhuma |
| pendente | revisão conhecida, mas antiga | **nenhuma**: não inicia; pede `python -m app.dbtools migrar` |
| desconhecido | estrutura diferente, revisão desconhecida ou arquivo ilegível | **nenhuma**: não inicia, banco intocado |

A comparação de estrutura usa `PRAGMA table_info / foreign_key_list / index_list` (colunas, tipos, nulidade, padrões, chaves, índices), não o texto do SQL — não depende da versão do SQLAlchemy que criou o banco.

Salvaguardas do `migrar`:
- Cada migração declara `destructive = False | True`. Não classificada (`None`) → recusada; `True` → só com `--permitir-destrutiva`.
- Backup verificado antes de qualquer alteração em banco com dados.
- Conexão dedicada (`migration_engine`): chaves estrangeiras **desligadas** durante a migração (no modo batch o SQLite recria a tabela; com FKs ligadas, um `ON DELETE CASCADE` apagaria filhos) e **DDL transacional** (BEGIN manual): uma migração que falha no meio é desfeita por inteiro. Depois do commit, `PRAGMA foreign_key_check`.
- O downgrade da linha de base é bloqueado; a reversão é feita por restauração de backup.

**Backup.** `sqlite3.Connection.backup()` a partir de conexão somente leitura → arquivo temporário na pasta de destino → verificação completa → publicação com `os.link` (atômico, falha se o nome existir; em sistemas de arquivos sem hard link, cópia com abertura exclusiva `"xb"`). Nome: `dml-AAAAMMDD-HHMMSS-ffffff-rotulo.db`.

**Verificação** (`verify_file`, sempre em modo somente leitura): cabeçalho `SQLite format 3`, `integrity_check` (ou `quick_check` na listagem), `foreign_key_check`, presença das 12 tabelas, revisão conhecida por este código (ou estrutura idêntica à v0.1), contagem de registros por tabela.

**Restauração** (`restore_backup`): exige o texto `RESTAURAR` (e, na tela, uma caixa marcada) → verificação completa do backup → backup automático `pre-restauracao` do banco atual → cópia pela API de backup do SQLite para o arquivo em uso → verificação do resultado; se falhar, o banco anterior é reposto a partir do backup automático. Na tela, a restauração só aceita nomes de arquivo dentro da pasta de backups (sem caminhos), é recusada durante uma coleta do radar e descarta as conexões da aplicação antes e depois. Backup da v0.1 restaurado é marcado com a linha de base em seguida.

## 6. Fluxo de funcionamento

```
[Coletar] Google Trends / Notícias / Wikipedia
      │  (espaçado, deduplicado, classificado por canal: exige acerto no título)
      ▼
 Sinais ──(humano: promover / descartar)──► Oportunidade
      │  evidência anexada · sugestão de "interesse" calculada das métricas · score 0-100 · categoria
      ▼
 Pauta (ângulo + fatos-chave + fontes)
      │
      ├─► Ganchos: template (10 estruturas) | Claude | colar JSON  → avisos automáticos → avaliação humana → escolha
      ├─► Roteiro: esqueleto por duração | Claude | colar JSON → editor de cenas → checagens de qualidade
      │            └─ afirmações do roteiro vão para a CHECAGEM como pendentes
      ├─► Checagem: fonte + verificação por afirmação
      │
      ├─► Pacote JSON (/pautas/pacote): cria pauta + fontes + afirmações + ganchos + roteiro numa transação,
      │   direto ou a partir de uma oportunidade aberta; entra sempre pendente de checagem e como rascunho
      ▼
 Aprovação humana do roteiro (travas) ──► Export .md (entregáveis) + .srt (legendas)
      ▼
 Calendário: item por plataforma com título/legenda adaptados ──► aprovação ──► publicação MANUAL + link
      ▼
 (Etapas 3-4) métricas reais → relatórios → aprendizado
```

## 7. Riscos técnicos e operacionais

| Risco | Impacto | Mitigação |
|---|---|---|
| Política de "conteúdo inautêntico"/repetitivo do YouTube atinge canais de IA em massa | Perda de monetização | Narração e roteiro originais, checagem, variação de formato, aprovação humana; sem publicação em massa. |
| Direitos autorais (futebol: transmissões, fotos; música) | Strikes, desmonetização | Diretriz no canal Corinthians; prompts visuais originais; trilha sugerida por estilo, nunca faixa protegida. |
| Alucinação de IA (versículos, placares, datas) | Desinformação, perda de confiança | IA usa só fatos fornecidos; afirmações extraídas e checadas antes da aprovação. |
| Feeds sem contrato (Trends/News RSS) mudam ou bloqueiam | Radar parcial | Coletores isolados, erros registrados, espaçamento + retry; migrar para APIs oficiais quando houver acesso. |
| Limites de requisição (429) | Coleta lenta | `polite_get` com intervalo e `Retry-After`; coleta em segundo plano; trava contra coletas simultâneas. |
| Score editorial tratado como previsão | Decisões ruins | Texto explícito na interface; substituir julgamento por métricas reais quando o Analytics existir. |
| Custos de IA/vídeo acima da receita | Prejuízo | Módulo de monetização com custos reais (etapa 4); começar com produção enxuta. |
| SQLite com uso concorrente | Travamentos | Uso local mono-usuário; migrar para PostgreSQL se houver equipe. |
| Perda ou corrupção do banco | Perda de pautas, roteiros e histórico | Backups verificados (tela/CLI), backup automático antes de migrar e de restaurar. Backup só é automático nesses dois momentos: faça backups regulares e guarde cópias fora do computador. |
| Migração que altera dados | Perda de registros | Migrações nunca automáticas (exceto criar banco novo / marcar v0.1), classificação destrutiva obrigatória, FKs desligadas no batch, DDL transacional, backup prévio. |
| Credenciais vazadas | Segurança | Só em `.env`/ambiente, `.env` no `.gitignore`, nunca no banco/tela. Servidor escuta só em 127.0.0.1. |
| Aplicação sem HTTPS | Senha e cookie trafegam sem criptografia se expostos | Só escuta em 127.0.0.1 (recusa outro endereço); login e sessão desde a Etapa 3.3. |
