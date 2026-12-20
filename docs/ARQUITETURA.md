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
│   ├── schemas.py           # validação de formulários
│   ├── seed.py              # 3 canais iniciais (dados, não código)
│   ├── domain/              # regras puras, sem I/O (testáveis isoladamente)
│   │   ├── enums.py         # vocabulário controlado
│   │   ├── scoring.py       # SCORE DE OPORTUNIDADE + categorias
│   │   ├── hooks.py         # 10 estruturas de gancho + checagens
│   │   ├── scripts.py       # presets de duração, batidas, orçamento de palavras
│   │   ├── captions.py      # SRT
│   │   └── pipeline.py      # travas de aprovação
│   ├── integrations/        # fontes externas, cada uma isolada
│   │   ├── base.py          # contrato + polite_get (espaçamento e retry)
│   │   ├── google_trends.py, google_news.py, wikipedia.py
│   │   └── llm.py           # Claude (opcional)
│   ├── services/            # orquestração (radar, geração, persistência)
│   └── web/                 # rotas, templates, CSS/JS
├── tests/                   # 50 testes (domínio, integrações simuladas, fluxo web)
├── docs/                    # arquitetura, plano, decisões, modelo CSV
├── data/  logs/             # banco SQLite e logs (fora do controle de versão)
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
- `claim` factual só é marcada como verificada com fonte vinculada.
- Editar roteiro aprovado → volta para `revisao`. Editar item aprovado do calendário → volta para `pronto`.
- `calendar_entry` → `aprovado/publicado` exige roteiro aprovado e título adaptado; `publicado` exige link real.
- Título idêntico em duas plataformas da mesma pauta gera aviso (adaptar, não duplicar).

Migrações: `create_all` no MVP. **Antes da primeira mudança de esquema com dados reais, adotar Alembic** (etapa 2).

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
| Credenciais vazadas | Segurança | Só em `.env`/ambiente, `.env` no `.gitignore`, nunca no banco/tela. Servidor escuta só em 127.0.0.1. |
| Aplicação sem login | Acesso indevido se exposta | Não expor na rede; autenticação antes de qualquer uso multiusuário (planejado). |
