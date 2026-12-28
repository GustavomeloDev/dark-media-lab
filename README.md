# Dark Media Lab

Centro de operações local para canais faceless: radar de tendências com dados reais, oportunidades pontuadas, banco de pautas com checagem de fatos, máquina de ganchos, roteirizador, calendário editorial e aprovação humana.

- Arquitetura, APIs disponíveis, banco, fluxo e riscos: [`docs/ARQUITETURA.md`](docs/ARQUITETURA.md)
- Etapas de implementação e plano de 90 dias: [`docs/PLANO.md`](docs/PLANO.md)
- Registro de decisões: [`docs/DECISOES.md`](docs/DECISOES.md)
- Shorts em cartoon, desenhados por código: [`cartoon/README.md`](cartoon/README.md)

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

Abra http://127.0.0.1:8000. Numa instalação nova, o banco (`data/dml.db`) é criado pelas migrações e os 3 canais iniciais são inseridos.

## Segurança local

A aplicação exige **login** (Etapa 3.3) e funciona **só no próprio computador**. Para isso:

- `DML_HOST` só aceita `127.0.0.1` (padrão), `localhost` ou `::1`; qualquer outro valor (ex.: `0.0.0.0`) faz o servidor **recusar a inicialização**. Não há exceção.
- Só são aceitas requisições com cabeçalho `Host` local (`127.0.0.1`, `localhost` ou `[::1]`, em qualquer porta). Isso bloqueia ataques de *DNS rebinding*.
- Ações que alteram dados (POST/PUT/PATCH/DELETE) só são aceitas se o `Origin` — ou, na falta dele, o `Referer` — for a própria aplicação, e se trouxerem o **token CSRF** da sessão (veja abaixo). Formulários enviados por outros sites recebem **403** e nada é alterado. Se aparecer esse erro ao usar a aplicação, abra-a pelo endereço local (ex.: http://127.0.0.1:8000) e verifique se alguma extensão do navegador remove esses cabeçalhos.
- Cabeçalhos de segurança em todas as respostas: `X-Frame-Options: DENY`, `Content-Security-Policy` (scripts só do próprio servidor; não pode ser aberta dentro de outro site), `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`.
- Importações (CSV de pautas, JSON de ganchos, de roteiros e pacote): limite de **2 MB** (2 × 1024 × 1024 bytes); acima disso nada é importado.

### Login e sessão (Etapa 3.3)

Todas as páginas exigem login, menos `/login` e os arquivos de `/static/`. Sem sessão válida, abrir uma página leva ao login e, depois de entrar, de volta a ela; envios de formulário sem sessão são recusados (vão para o login sem executar nada). O botão **Sair** (no menu lateral) encerra a sessão no servidor.

- **Sessão:** cookie `dml_session` (HttpOnly, SameSite=Strict, apagado ao fechar o navegador). O banco guarda só o SHA-256 do token. A sessão expira após **8 h sem uso** ou **24 h desde o login**, o que vier primeiro.
- **Limite de tentativas:** **5 falhas em 15 min** para o mesmo nome bloqueiam esse nome por **15 min** (contados da falha que atingiu o limite). Vale também para nomes que não existem; tentativas durante o bloqueio não verificam a senha nem estendem o prazo; um login certo zera a contagem. O bloqueio sobrevive a reinícios.
- A mensagem de erro é a mesma para usuário inexistente, senha errada ou conta inativa.
- Páginas com login não ficam em cache (`Cache-Control: no-store`).

Variáveis (no `.env`; valor inválido ou fora do intervalo volta ao padrão, com aviso no log):

| Variável | Padrão | Intervalo |
|---|---|---|
| `DML_SESSION_IDLE_HOURS` | 8 | 1–168 |
| `DML_SESSION_MAX_HOURS` | 24 | 1–168 |
| `DML_LOGIN_MAX_FAILURES` | 5 | 1–20 |
| `DML_LOGIN_WINDOW_MINUTES` | 15 | 1–1440 |
| `DML_LOGIN_LOCK_MINUTES` | 15 | 1–1440 |
| `DML_COOKIE_SECURE` | false | true/false (true só com HTTPS) |

- **Sessão encerrada:** se a sessão terminar (expirou ou foi encerrada) com uma página aberta, a tela de login avisa: "Sua sessão terminou. Entre de novo para continuar." Se você estava enviando um formulário, o aviso diz também que **a última ação não foi executada**.

### Token CSRF (Etapa 3.4)

Todo formulário que altera dados leva um campo oculto `csrf_token`, derivado da sessão atual (HMAC-SHA256 do token da sessão; nada novo no banco, sem migração). Toda requisição POST/PUT/PATCH/DELETE sem esse token, ou com o token de outra sessão, recebe **403** e **nada é alterado**. A única exceção é o próprio `POST /login`, que ainda não tem sessão e continua protegido pelas checagens de `Host` e `Origin`/`Referer`. O **Sair** também exige o token.

Se aparecer "Envio recusado: não foi possível confirmar que este formulário pertence à sua sessão atual", em geral a página foi aberta antes de você sair e entrar de novo (por exemplo, em outra aba). Use **Voltar à página anterior**, confira os dados (o texto digitado costuma ser mantido) e envie de novo. **Não recarregue a página do erro**: isso reenviaria o mesmo token antigo. O valor do token nunca aparece em logs, URLs ou mensagens de erro.

**Avisos:** sem HTTPS, a aplicação continua restrita a `127.0.0.1`; não a exponha na rede. Guarde a senha num gerenciador de senhas: se esquecer, veja [Redefinir a senha](#redefinir-a-senha-etapa-35). Restaurar um backup encerra as sessões que vieram dele (só a de quem restaurou pela tela continua).

### Conta de administrador (Etapa 3.2)

A conta é criada **só pelo terminal** e usada para entrar na interface web (`/login`).

```bash
.venv/bin/python -m app.auth criar-usuario --usuario admin
```

Windows:

```bash
.venv\Scripts\python -m app.auth criar-usuario --usuario admin
```

- A senha é digitada duas vezes, sem aparecer na tela. Ela nunca é aceita por argumento, variável de ambiente, arquivo ou redirecionamento: sem terminal interativo o comando recusa.
- Senha: de 12 a 256 caracteres, sem regras de composição (frases longas são boas senhas), diferente do nome de usuário. Espaços no início e no fim fazem parte da senha. Caracteres de controle são recusados: costumam aparecer quando a colagem falha no terminal; nesse caso, digite a senha.
- Nome de usuário: 3 a 32 caracteres, letras `a-z` (sem acento), números, `.`, `-` ou `_`; convertido para minúsculas.
- Só um administrador é permitido nesta versão.
- Só o hash da senha é guardado (scrypt com sal aleatório). A senha e o hash nunca aparecem na tela nem nos logs.
- O banco precisa estar na revisão mais recente (veja abaixo).

### Redefinir a senha (Etapa 3.5)

Só pelo terminal, na pasta do projeto. Não é preciso saber a senha atual nem parar o servidor.

```bash
.venv/bin/python -m app.auth redefinir-senha
```

Windows:

```bash
.venv\Scripts\python -m app.auth redefinir-senha
```

O comando mostra o banco e a conta, pede a senha nova duas vezes (mesmas regras acima) e só grava depois que você digitar `REDEFINIR`. Qualquer outra resposta, ou Ctrl+C, cancela sem alterar nada.

- A troca da senha, o encerramento de **todas** as sessões e a remoção do bloqueio por tentativas são gravados juntos: ou tudo, ou nada. Páginas abertas vão pedir login na próxima ação.
- Se o banco estiver ocupado, o comando avisa e nada muda; tente de novo.
- Sem conta criada, use `criar-usuario`. Conta inativa não é reativada. Com migração pendente, rode antes `python -m app.dbtools migrar`.
- Backups antigos guardam a senha antiga: veja [Restaurar um backup](#restaurar-um-backup).

No Windows, use `.venv\Scripts\python` no lugar de `.venv/bin/python` (exemplos abaixo).

## Banco de dados: migrações, backup e restauração

O esquema é controlado por **Alembic** (`app/migrations/`). Backups usam a **API de backup do SQLite** (cópia consistente mesmo com o banco aberto) e cada arquivo é verificado (`integrity_check`, chaves estrangeiras, tabelas, revisão) antes de ser aceito. Tudo também está na tela **Sistema → Banco de dados**.

### Atualizar uma instalação existente

O banco **não é recriado**. Um banco da v0.1 (sem controle de versão) é marcado com a revisão `0001` (a linha de base, idêntica ao esquema da v0.1); depois as migrações pendentes são aplicadas. As revisões `0002` (Etapa 3.2, tabela `users`) e `0003` (Etapa 3.3, tabelas `sessions` e `login_attempts`) só criam tabelas, sem alterar nenhuma tabela ou registro existente. Um backup verificado é feito antes de tudo.

1. Pare o servidor.
2. Atualize o código e instale a nova dependência (Alembic):

```bash
.venv/bin/pip install -e ".[dev]"
```

3. Veja o estado do banco (só leitura):

```bash
.venv/bin/python -m app.dbtools status
```

4. Marque/migre (cria `data/backups/dml-…-antes-migracao.db` antes):

```bash
.venv/bin/python -m app.dbtools migrar
```

Windows (PowerShell ou CMD), mesmos passos:

```bash
.venv\Scripts\pip install -e ".[dev]"
```

```bash
.venv\Scripts\python -m app.dbtools status
```

```bash
.venv\Scripts\python -m app.dbtools migrar
```

**O passo 4 é obrigatório depois de atualizar para a Etapa 3.3:** migrações nunca rodam sozinhas. Enquanto houver migração pendente (como a `0003`), o servidor não inicia, não altera o banco e mostra o comando `migrar`. Migrações marcadas como destrutivas exigem `--permitir-destrutiva`; migrações sem classificação são recusadas.

Se o banco tiver estrutura que o sistema não reconhece (tabelas a mais/a menos, revisão desconhecida, arquivo corrompido), nada é alterado e o servidor não inicia: rode `status` para ver o motivo.

### Backups

```bash
.venv/bin/python -m app.dbtools backup
```

```bash
.venv/bin/python -m app.dbtools backup --destino /caminho/para/pasta --rotulo antes-da-limpeza
```

```bash
.venv/bin/python -m app.dbtools backups
```

```bash
.venv/bin/python -m app.dbtools verificar data/backups/ARQUIVO.db
```

Windows: `.venv\Scripts\python -m app.dbtools backup --destino D:\Backups\dml`.

- Nome único: `dml-AAAAMMDD-HHMMSS-microssegundos-rotulo.db`. O arquivo é gerado em temporário, verificado e só então publicado com uma operação que **falha se o nome já existir** — nenhum backup é sobrescrito.
- Pasta padrão: `data/backups/` (mude com `DML_BACKUP_DIR` no `.env`). Backups ficam fora do Git.
- Não há limpeza automática: apague backups antigos manualmente quando quiser.

### Restaurar um backup

Pela tela: **Banco de dados → Restaurar…** no backup desejado → confira a comparação de registros → marque a caixa e digite `RESTAURAR`.

Pela linha de comando (pare o servidor antes):

```bash
.venv/bin/python -m app.dbtools restaurar data/backups/ARQUIVO.db
```

Windows:

```bash
.venv\Scripts\python -m app.dbtools restaurar data\backups\ARQUIVO.db
```

Garantias: o backup passa por verificação completa antes (arquivo inválido nunca é restaurado); um backup automático do banco atual (`…-pre-restauracao.db`) é criado antes da substituição; o resultado é verificado e, se falhar, o estado anterior é reposto. Para desfazer uma restauração, restaure o arquivo `pre-restauracao`.

**A senha também volta no tempo:** depois de restaurar, vale a senha da época do backup, mesmo que você a tenha trocado depois. A tela e o terminal avisam antes de confirmar. Se não lembrar dela, ou se a troca foi por suspeita de vazamento, rode `redefinir-senha` logo após restaurar. Backup sem conta (anterior à Etapa 3.2): use `criar-usuario`. Backup de revisão anterior: rode primeiro `python -m app.dbtools migrar`.

### Desenvolvimento: criar uma nova migração

Depois de alterar `app/models.py`:

```bash
.venv/bin/alembic -x db_url=sqlite:///data/dev.db upgrade head
```

```bash
.venv/bin/alembic -x db_url=sqlite:///data/dev.db revision --autogenerate -m "descricao curta"
```

Revise o arquivo gerado em `app/migrations/versions/` e defina `destructive = False` (só adiciona) ou `True` (remove/renomeia coluna ou tabela, muda tipo). O teste `test_head_schema_matches_sqlalchemy_models` falha se um modelo mudar sem migração.

### Ativar geração com Claude (opcional)

No `.env`, defina `DML_LLM_PROVIDER=anthropic` e autentique com `ant auth login` (ou defina `ANTHROPIC_API_KEY` no ambiente). Sem isso, use o modo template ou copie o prompt pronto e cole a resposta JSON.

### Importar um pacote JSON (pauta completa de uma vez)

1. Em **Banco de pautas**, clique em **Importar pacote** (ou abra uma oportunidade aberta e use o botão dela).
2. Escolha canal e duração, escreva o tema, clique em **Atualizar prompt** e depois em **Copiar prompt**.
3. Cole o prompt num assistente que consiga abrir links. Se ele disser que não abriu alguma fonte, não aproveite o pacote.
4. Cole o JSON, clique em **Pré-visualizar**, confira e clique em **Gravar pacote**.
5. Na pauta, abra cada fonte, procure o trecho com Ctrl+F e só então marque a afirmação como verificada.

O modelo está em `docs/exemplo_pacote.json` (os trechos e o link dele são só demonstração). Regras principais:

- Qualquer erro recusa o pacote inteiro e nada é gravado. Campo desconhecido, chave repetida e pauta com o mesmo título no canal também são recusados.
- Cada afirmação, exceto `opiniao`, precisa de `source` e de `excerpt`, o trecho literal da fonte. O trecho vai para a nota da fonte como "Trecho informado pela IA, conferir".
- Os fatos-chave são montados a partir das afirmações que não são opinião. Ao excluir uma afirmação, o fato-chave igual sai junto (fica se outra afirmação tiver o mesmo texto); os roteiros não são alterados.
- A página da pauta e os prompts de ganchos e roteiros mostram o tipo e a situação de cada fato-chave, ou "sem checagem registrada" quando não há afirmação com o mesmo texto.
- Afirmações entram sempre como não verificadas e o roteiro como rascunho.
- Limites: 2 MB, 30 fontes, 60 afirmações, 30 ganchos e 60 cenas.

### Baixar o pedido de produção

Na tela do roteiro, o bloco **Produção do vídeo** mostra o botão **Baixar pedido de produção** quando o roteiro está aprovado e sem bloqueios. Uma afirmação incluída depois da aprovação bloqueia o pedido até ser verificada. O arquivo `pedido-<id>.json` leva só a identificação do roteiro, a narração, o texto na tela e os prompts de imagem; o formato está em `docs/PEDIDO_PRODUCAO.md`.

O mesmo bloco avisa quando o texto na tela ou o prompt de imagem passa dos limites (título de 30 caracteres, detalhe de 60, prompt de 45 palavras). Os avisos também aparecem na prévia do pacote. Eles nunca impedem aprovar nem baixar, e nada é cortado: roteiros antigos continuam funcionando.

O pedido vira as falas de um Short em cartoon com `python3 cartoon/pedido.py pedido-12.json NOME`; o prompt de imagem não é usado nesse método. A pasta `cartoon/` é um projeto à parte, para a sessão na nuvem: o aplicativo funciona sem ela e sem ffmpeg. Veja [`cartoon/README.md`](cartoon/README.md).

### Publicar com o calendário

Na tela do item, **Preencher com dados do roteiro** completa só título e legenda vazios e não salva: revise e clique em **Salvar**. O bloco **Pronto para publicar** copia o título, a descrição com hashtags e o comentário fixado, sempre com os textos salvos.

## Testes

```bash
.venv/bin/python -m pytest -q
```

649 testes (50 da v0.1, 32 de migração/backup/restauração, 5 de codificação UTF-8, 53 de segurança local, 55 de contas de usuário, 118 de login e sessão, 38 de token CSRF, 73 de redefinição de senha, 139 do pacote JSON, 24 de fatos-chave e afirmações, 38 de pedido de produção e limites do vídeo, 21 de cópia no calendário, atalhos e serviços de conteúdo, 3 da ligação com os Shorts em cartoon). Os testes usam só bancos temporários e falham se `data/dml.db` ou `data/backups` mudarem.

## Status da v0.1 (MVP)

**Funcionando (testado):**
- Trend Radar com Google Trends (em alta, BR), Google Notícias (buscas por canal) e Wikipedia (crescimento 7d vs 21d); coleta em segundo plano, deduplicação, classificação por canal, registro de execuções.
- Oportunidades: os 12 campos, evidências com link, sugestão de "interesse atual" a partir das métricas, score 0–100 e categorias (Explosivo, Alto potencial, Evergreen, Experimental, Saturado). Sem evidência, interesse = 0.
- Banco de pautas: filtros, fontes, checagem de afirmações (texto bíblico / tradição / hipótese / fato / dado atual / opinião), importação e exportação CSV (`docs/modelo_pautas.csv`).
- Ganchos: 10 estruturas por template, geração por Claude ou JSON colado, avisos automáticos (tamanho, clickbait, maiúsculas…), avaliação 6×1–5, ranking por estrutura.
- Roteiros: 7 durações (15 s a 20 min) com batidas e orçamento de palavras; esqueleto, Claude ou JSON; editor de cenas (narração, texto na tela, motivo de retenção, prompts de imagem/vídeo, câmera, SFX, transição); checagens; aprovação com travas; export Markdown e SRT.
- Calendário: visão mensal, item por plataforma com título/legenda adaptados, aviso de título duplicado, aprovação e registro de publicação manual.
- Canais configuráveis (novo nicho sem código), página de integrações e logs.

**v0.2 — segurança do banco (testado):** migrações Alembic com linha de base compatível com bancos da v0.1, inicialização que nunca aplica migração pendente sozinha, backups verificados com nome único, restauração com confirmação, backup prévio automático e reversão se o resultado falhar; tela "Banco de dados" e CLI `python -m app.dbtools`.

**Depende de credencial ou da próxima etapa:** chamada real ao Claude (código pronto e testado com cliente simulado), YouTube Data/Analytics, TikTok/Instagram, ElevenLabs, geração de imagem/vídeo, analytics, monetização, publicação automática. Detalhes em `docs/ARQUITETURA.md §3`.

## Licença

Código sob a licença [MIT](LICENSE). As peças de desenho, as fontes e a voz dos Shorts têm licença própria, em [`cartoon/README.md`](cartoon/README.md#licenças). Os modelos e programas externos não são distribuídos aqui.
