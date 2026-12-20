# Registro de decisões

Formato: data · decisão · motivo · consequência.

**2026-12-20 · Monólito modular local (FastAPI + Jinja2 + SQLite).**
Uso por um operador, sem infraestrutura. Camadas separadas (`domain`, `integrations`, `services`, `web`) permitem extrair partes depois. Trocar para PostgreSQL é mudar uma variável.

**2026-12-20 · HTML renderizado no servidor, sem framework de front-end.**
Menos dependências e manutenção; todas as ações são formulários reais (nenhum botão sem função).

**2026-12-20 · Fontes do radar sem credencial: Google Trends RSS, Google Notícias RSS, Wikimedia Pageviews.**
Testadas ao vivo neste ambiente. Reddit (403 anônimo) e YouTube (exige chave) ficaram para a etapa 2. TikTok Creative Center não tem API pública.

**2026-12-20 · Coleta espaçada (1,5 s) com retry em 429 e execução em segundo plano.**
Na primeira coleta em rajada, Google Notícias e Wikimedia responderam 429. Com espaçamento, 0 erros em 127 sinais (≈3 min).

**2026-12-20 · Classificação de sinal genérico exige palavra-chave no título (ou duas no resumo).**
Na coleta real, "ciclone" foi associado ao canal Bíblia por citar a cidade de Natal no resumo. Precisão acima de cobertura; sinais sem canal continuam visíveis.

**2026-12-20 · Score de oportunidade é editorial; "interesse atual" exige evidência.**
Regra do briefing ("nunca apresentar tendência sem evidência"). O sistema sugere a nota a partir das métricas reais, mas a decisão é humana.

**2026-12-20 · IA opcional, com três modos equivalentes (template, Claude, colar JSON).**
O sistema precisa funcionar sem chave. O modo "colar JSON" permite usar qualquer assistente, com a mesma validação. Modelo padrão: `claude-opus-5-5`, pensamento adaptativo, saída estruturada por JSON Schema e fallback de recusa no servidor (`fallbacks: "default"`).

**2026-12-20 · Afirmações factuais são entidades; aprovação é bloqueada sem checagem.**
O maior risco dos três nichos é erro factual (versículos, placares, "fatos" virais). Afirmações geradas pela IA entram como pendentes.

**2026-12-20 · Publicação somente manual nesta versão.**
APIs de publicação exigem auditoria de app (YouTube/TikTok) e a aprovação humana é obrigatória. O sistema registra o link publicado.

**2026-12-20 · Legendas SRT com tempo estimado (2,5 palavras/s).**
Sem áudio ainda. Na etapa 3, tempos reais virão do TTS com timestamps.
