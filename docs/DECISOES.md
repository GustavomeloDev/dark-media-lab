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

**2026-12-21 · Alembic com linha de base = esquema da v0.1; bancos existentes são marcados, não recriados.**
A revisão `0001` reproduz o esquema da v0.1 (verificado contra o esquema extraído de um banco gerado pelo código da v0.1). Um banco sem versão só é marcado (`stamp`) se a estrutura for idêntica; caso contrário, nada é alterado e o operador é avisado.

**2026-12-21 · A aplicação só faz automaticamente o que não altera dados.**
Criar banco novo e marcar banco v0.1 (com backup antes) rodam na inicialização. Qualquer migração pendente exige o comando manual `migrar`; o servidor não sobe enquanto isso, para não rodar código novo sobre esquema antigo.

**2026-12-21 · Migração precisa declarar se é destrutiva.**
`destructive = None` é recusado; `True` exige `--permitir-destrutiva`. Obriga quem escreve a migração a pensar no impacto e impede que uma remoção de coluna passe despercebida.

**2026-12-21 · FKs desligadas e DDL transacional durante migrações no SQLite.**
No modo batch o SQLite recria tabelas; com `foreign_keys=ON`, recriar `channels` apagaria pautas por `ON DELETE CASCADE` (comprovado em teste). O driver `sqlite3` faz commit implícito antes de DDL; com BEGIN manual, uma migração com erro é desfeita por inteiro (também comprovado em teste).

**2026-12-21 · Comparação de esquema estrutural, não textual.**
O SQL gravado em `sqlite_master` varia com a versão do SQLAlchemy (espaços, ordem de restrições). Comparar colunas, tipos, chaves e índices via PRAGMA evita recusar um banco v0.1 válido por diferença cosmética.

**2026-12-21 · Backup pela API do SQLite, publicado sem sobrescrever.**
Copiar o arquivo com o banco aberto pode capturar uma escrita pela metade. O backup é feito em arquivo temporário, verificado e publicado com operação que falha se o nome já existir.

**2026-12-21 · Restauração com dupla confirmação, backup prévio e reversão.**
Digitar `RESTAURAR` (e marcar a caixa, na tela); backup `pre-restauracao` sempre antes; se o banco restaurado não passar na verificação, o anterior é reposto. A tela só restaura arquivos da pasta de backups, para não aceitar caminhos arbitrários num servidor sem login.

**2026-12-21 · Sem rotação automática de backups.**
Apagar backups automaticamente contraria a regra de não perder dados. O custo é espaço em disco; a limpeza fica manual.

