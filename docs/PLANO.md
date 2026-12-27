# Plano de execução

## A. Implementação do software, por etapas

Cada etapa termina com: testes passando, erros verificados, documentação atualizada, lista do que funciona e do que depende de credencial.

| Etapa | Escopo | Estado |
|---|---|---|
| **1. MVP** | Dashboard, Trend Radar (Trends/Notícias/Wikipedia), Oportunidades com score, Banco de pautas (+CSV, fontes, checagem), Máquina de ganchos, Roteirizador (template / Claude / JSON), editor de cenas, export .md/.srt, Calendário com aprovação, Canais configuráveis, Integrações e logs | ✅ **Concluída (v0.1)** — 50 testes |
| 2. Fundação de dados | ✅ Alembic (migrações), backup/restauração do SQLite com tela própria — **concluído (v0.2)**, 82 testes. Restante: YouTube Data API (busca por tema, concorrência, vídeos em crescimento → evidência), coleta agendada diária, relatório do radar | Em andamento |
| 3. Produção assistida | AI Video Director (biblioteca de estilos visuais por canal, consistência de personagens, prompts por ferramenta), módulo de legendas/copy (5 títulos, 3 descrições, 3 legendas curtas, 3 com storytelling, SEO, pergunta), ElevenLabs com timestamps → SRT com tempo real, biblioteca de prompts | Planejada |
| 4. Medição e aprendizado | YouTube Analytics (OAuth), importação de CSV de métricas do TikTok/Instagram, laboratório de testes A/B/C (uma variável por vez), relatórios semanais, calculadora de monetização com custos reais | Planejada |
| 5. Distribuição autorizada | Publicação via APIs oficiais **após** auditoria dos apps, sempre com aprovação humana; adaptação por plataforma | Planejada |

### Segurança local (Etapa 3 — autenticação e segurança)

| Subetapa | Escopo | Estado |
|---|---|---|
| 3.1 Blindagem sem login | Inicialização recusada fora do loopback; `Host` só local; `Origin`/`Referer` obrigatórios e da própria aplicação em POST/PUT/PATCH/DELETE; cabeçalhos de segurança (CSP, X-Frame-Options, nosniff, Referrer-Policy); limite de 2 MB nas importações | ✅ Concluída — 139 testes |
| 3.2 Contas de usuário | Tabela `users` (migração 0002, só cria tabela); hash scrypt autodescritivo; um único administrador criado pelo terminal (`python -m app.auth criar-usuario`); sem login ainda | ✅ Concluída — 194 testes |
| 3.3 Login e sessão | Login/logout; sessão por cookie (só o SHA-256 do token no banco; 8 h sem uso, 24 h no máximo); todas as rotas protegidas por middleware; limite de tentativas persistente (5 falhas/15 min → 15 min); migração 0003 (só cria tabelas) | ✅ Concluída — 313 testes |
| 3.4 Token CSRF | Token HMAC derivado da sessão em todos os formulários POST; validação central (dependência global) em POST/PUT/PATCH/DELETE; isenção única e testada do `POST /login`; logout exige token; 403 sem executar nada; aviso de sessão encerrada no login; sem migração | ✅ Concluída — 351 testes |
| 3.5 Redefinição de senha | Comando `python -m app.auth redefinir-senha`: troca do hash, fim de todas as sessões e do bloqueio numa única transação; login protegido contra troca simultânea; senha exatamente como digitada e sem caracteres de controle; avisos ao restaurar backup; sem migração | ✅ Concluída — 421 testes |
| 3.6 | Reconfirmação em ações críticas e auditoria | Planejada |

A aplicação exige **login** e continua **só local** (sem HTTPS). A redefinição de senha, prevista para a 3.6 no plano original, foi antecipada para a 3.5; reconfirmação e auditoria passaram para a 3.6.

### Produção mais rápida (fora da numeração)

| Entrega | Escopo | Estado |
|---|---|---|
| Pacote JSON | Importação de pauta, fontes, afirmações com trecho, ganchos e roteiro numa só transação, com prompt e prévia; botões de cópia e preenchimento no calendário; atalhos para os ganchos de cada pauta; fatos-chave com tipo e situação da checagem; sem migração | ✅ Implementada — 608 testes |

### Produção de vídeo em fila

A geração roda em sessão na nuvem, numa ferramenta separada (`producao/`) que o aplicativo não importa. A aprovação final é humana e não há publicação automática.

| Entrega | Escopo | Estado |
|---|---|---|
| 0 | Medição: 10 min 20 s do comando ao MP4, com voz rápida e imagens em 4 passos; dupla conferência da fala detectou 50 de 50 trocas "sal/sol" | ✅ Concluída |
| 1 | Pedido de produção no aplicativo e limites nos prompts, com avisos | ✅ Implementada — 646 testes |
| 2 | Validação do pedido, fila, retomada e comandos, com geradores falsos (`producao/README.md`) | ✅ Implementada — 244 testes próprios |
| 3 | Voz real (Chatterbox, voz Cadu) e dupla conferência da fala, sem internet; números por extenso só na voz; tempos de cada palavra para as legendas (`docs/CONFERENCIA.md`). Vídeo 3: 9 min 49 s, acima da meta de 5 | ✅ Implementada — 409 testes próprios |
| 4 | Imagens reais (RealVisXL Lightning), montagem no estilo do vídeo 2, folha de cenas e relatório. Vídeo 3 do zero: uns 29 min em processador comum e uns 16 em processador com cálculo em 16 bits; a meta era 15 | ✅ Implementada — 474 testes próprios; o vídeo 3 foi recusado pelas mãos e bocas deformadas e refeito com o diretor e o revisor de imagens |
| 5 | `produzir`: um comando que conduz as etapas em blocos, com o diretor e o revisor visuais, aprovação ligada ao SHA-256 do arquivo, preparação da nuvem em um script e modelos em 12 conexões | ✅ Implementada — 550 testes próprios. Ambiente `dark-media-lab` criado. Teste real feito no ambiente `gu-melo`: uma versão de teste do vídeo 3, aprovada pelo revisor e não publicada, e o vídeo 4, publicado (`docs/TESTES_REAIS.md`). Do início à entrega, 1 h 12 min no vídeo 4, contra 30 a 38 previstos sem veto. As duas pendências foram resolvidas em 26/12/2026: uma sessão nova do `dark-media-lab` abriu com os modelos já guardados, e o vídeo 5 foi produzido inteiro nele e publicado, em 52 min |
| 6 | Menos rascunhos: na cena com objeto em destaque, a posição já é pedida na primeira rodada, e depois de 2 rodadas com o objeto coberto pelo texto só valem ideias sem ele | ✅ Implementada — 582 testes próprios. **Falta medir** num vídeo com objeto em destaque |

Requisitos já decididos:
- **Entrega 2 — reaproveitar pelo conteúdo.** Editar um prompt invalida a aprovação e gera outro pedido. Frases e imagens prontas são identificadas pelo próprio conteúdo e pelas configurações usadas, não pelo código do pedido: trocar uma imagem não refaz a narração.
- **Entrega 2 — entregar cada MP4 assim que ficar pronto,** sem esperar a fila.
- **Entrega 3 — desempate da conferência.** A frase "e o sal segue viagem" foi dita certa, mas reprovada nas 4 tentativas (alarme falso confirmado de ouvido). Incluir um desempate e testá-lo com esse caso, sem deixar passar a troca real.
- **Falha nas 4 tentativas:** o vídeo sai com `-REVISAR` no nome e o relatório indica a frase e o tempo.
- **Prompt acima do limite do gerador:** dividir em blocos e avisar; nunca cortar em silêncio.

Evolução, fora destas entregas: gráfico comparativo e uso de foto real enviada pelo usuário.

**Por que esta ordem:** sem métricas reais (etapa 4) não há como saber o que funciona; sem dados de concorrência (etapa 2) o score continua majoritariamente julgamento. Publicação automática fica por último porque é a de maior risco e a de menor ganho de tempo.

## B. Plano de 90 dias da operação

Metas são de **processo e aprendizado**, mensuráveis e sob seu controle. Não há promessa de viralização, número de inscritos ou monetização em prazo.

### Fase 1 — Dias 1 a 30: validação e construção
- Definir identidade de cada canal: nome, promessa, tom de voz, paleta, tipografia, estilo visual (preencher em **Canais › Diretrizes**).
- Definir 3 a 4 formatos recorrentes por canal (ex.: "Personagens esquecidos", "O jogo que mudou tudo", "Seu cérebro faz isso").
- Montar banco de **100 pautas** (≈33 por canal), cada uma com ângulo e ao menos 2 fatos-chave com fonte (usar a importação CSV — `docs/modelo_pautas.csv`).
- Rotina sustentável: ex. **1 vídeo/dia por canal** só se a checagem couber no tempo; caso contrário, 4/semana.
- Para cada vídeo: 10 ganchos, avaliação dos 6 critérios, 1 escolhido.
- Metas: 100 pautas; ≥60 vídeos publicados no total; 100% com fontes e checagem; registrar retenção de cada vídeo (manual até a etapa 4).
- Saída da fase: lista dos 3 formatos com melhor retenção média por canal.

### Fase 2 — Dias 31 a 60: otimização e crescimento
- Analisar retenção (gráfico de queda nos primeiros 3 s e no meio) e taxa de "escolheram assistir" (Shorts).
- Testes controlados: mesmo tema, **um** fator variando (gancho A/B/C, ou duração, ou abertura visual).
- Transformar os 2 melhores formatos de cada canal em séries.
- Iniciar 1 vídeo longo (5–10 min) por canal a partir dos temas com melhor desempenho em Shorts.
- Metas: ≥12 testes registrados com conclusão; tempo de produção por vídeo medido e reduzido; abandonar formatos abaixo da mediana após ≥5 tentativas.

### Fase 3 — Dias 61 a 90: escala
- Concentrar recursos nos formatos comprovados; aumentar volume só onde a qualidade se manteve.
- Calendário com 4 semanas de antecedência.
- Avaliar receitas complementares: afiliados coerentes com o nicho, produtos digitais, patrocínio (Corinthians/curiosidades), comunidade.
- Relatório de 90 dias: o que funcionou, custo por vídeo, projeção com cenários (pessimista/base/otimista) separando estimativa de receita recebida.
- Decisão sobre novo canal somente se um canal atual tiver rotina estável e formato comprovado.

### Monetização — referências a verificar antes de usar
Requisitos mudam; confirme nas páginas oficiais na data:
- **YouTube Partner Program:** requisitos de inscritos + horas de exibição (longos) ou visualizações de Shorts em 90 dias; política de conteúdo inautêntico/repetitivo.
- **TikTok Creator Rewards:** disponibilidade por país, idade, seguidores, visualizações e vídeos com mais de 1 minuto.
- **Instagram:** programas de bônus variam por região e convite.
