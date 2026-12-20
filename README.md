# Dark Media Lab

Centro de operações local para canais faceless: radar de tendências com dados reais, oportunidades pontuadas, banco de pautas com checagem de fatos, máquina de ganchos, roteirizador, calendário editorial e aprovação humana.

- Arquitetura, APIs disponíveis, banco, fluxo e riscos: [`docs/ARQUITETURA.md`](docs/ARQUITETURA.md)
- Etapas de implementação e plano de 90 dias: [`docs/PLANO.md`](docs/PLANO.md)
- Registro de decisões: [`docs/DECISOES.md`](docs/DECISOES.md)

## Instalação e execução

Requer Python 3.11+.

```bash
python -m venv .venv
```

```bash
.venv/bin/pip install -e ".[dev]"
```

```bash
cp .env.example .env
```

```bash
.venv/bin/python -m app
```

Abra http://127.0.0.1:8000. O banco (`data/dml.db`) e os 3 canais iniciais são criados na primeira execução. O servidor escuta apenas em 127.0.0.1 (não há login: não exponha na rede).

No Windows, use `.venv\Scripts\python` no lugar de `.venv/bin/python`.

### Ativar geração com Claude (opcional)

No `.env`, defina `DML_LLM_PROVIDER=anthropic` e autentique com `ant auth login` (ou defina `ANTHROPIC_API_KEY` no ambiente). Sem isso, use o modo template ou copie o prompt pronto e cole a resposta JSON.

## Testes

```bash
.venv/bin/python -m pytest -q
```

## Status da v0.1 (MVP)

**Funcionando (testado):**
- Trend Radar com Google Trends (em alta, BR), Google Notícias (buscas por canal) e Wikipedia (crescimento 7d vs 21d); coleta em segundo plano, deduplicação, classificação por canal, registro de execuções.
- Oportunidades: os 12 campos, evidências com link, sugestão de "interesse atual" a partir das métricas, score 0–100 e categorias (Explosivo, Alto potencial, Evergreen, Experimental, Saturado). Sem evidência, interesse = 0.
- Banco de pautas: filtros, fontes, checagem de afirmações (texto bíblico / tradição / hipótese / fato / dado atual / opinião), importação e exportação CSV (`docs/modelo_pautas.csv`).
- Ganchos: 10 estruturas por template, geração por Claude ou JSON colado, avisos automáticos (tamanho, clickbait, maiúsculas…), avaliação 6×1–5, ranking por estrutura.
- Roteiros: 7 durações (15 s a 20 min) com batidas e orçamento de palavras; esqueleto, Claude ou JSON; editor de cenas (narração, texto na tela, motivo de retenção, prompts de imagem/vídeo, câmera, SFX, transição); checagens; aprovação com travas; export Markdown e SRT.
- Calendário: visão mensal, item por plataforma com título/legenda adaptados, aviso de título duplicado, aprovação e registro de publicação manual.
- Canais configuráveis (novo nicho sem código), página de integrações e logs.

**Depende de credencial ou da próxima etapa:** chamada real ao Claude (código pronto e testado com cliente simulado), YouTube Data/Analytics, TikTok/Instagram, ElevenLabs, geração de imagem/vídeo, analytics, monetização, publicação automática. Detalhes em `docs/ARQUITETURA.md §3`.
