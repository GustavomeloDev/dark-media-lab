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

**2026-12-21 · Etapa 3.1: blindagem sem login antes de autenticação.**
A aplicação já escutava só em 127.0.0.1, mas qualquer site aberto no navegador podia enviar formulários para ela (CSRF) e, sem checagem de `Host`, uma página externa podia ler respostas (DNS rebinding). As defesas desta etapa não exigem dependências nem migrações. A aplicação continua sem login e só local.

**2026-12-21 · Inicialização recusada fora do loopback, sem exceção.**
`DML_HOST` só aceita `127.0.0.1`, `localhost` ou `::1`, verificado em `python -m app` e em `create_app`, antes de abrir banco, logs ou porta. `DML_HOST`/`DML_PORT` passaram a ser lidos pelas configurações (também valem no `.env`). Sem login, não há uso seguro em rede.

**2026-12-21 · `Host` aceito: 127.0.0.1, localhost e [::1].**
`[::1]` foi incluído porque `::1` é um endereço de escuta permitido; sem ele, a aplicação iniciada em `::1` recusaria as próprias páginas. Middleware próprio, porque o `TrustedHostMiddleware` do Starlette não separa corretamente o host IPv6 entre colchetes.

**2026-12-21 · Origem obrigatória em POST/PUT/PATCH/DELETE.**
Esquema, host e porta do `Origin` (ou do `Referer`, se não houver `Origin`) precisam ser iguais aos da requisição. `Origin: null`, origem ausente ou inválida → 403, sem executar a ação. Navegadores modernos enviam `Origin` em todo POST; `Referrer-Policy: same-origin` mantém o `Referer` disponível como alternativa. Não substitui o token CSRF da Etapa 3.4, que virá junto com sessões.

**2026-12-21 · CSP com `style-src 'unsafe-inline'`.**
Os templates usam 92 atributos `style=`; removê-los fugiria do escopo. Scripts continuam restritos ao próprio servidor (`script-src 'self'`, sem inline), verificado em navegador nas 20 telas sem nenhuma violação.

**2026-12-21 · Limite de 2 MB nas importações, sem ler além do limite.**
O conteúdo importado (arquivo CSV ou JSON colado) tem limite exato de 2 × 1024 × 1024 bytes, verificado na rota. Antes disso, um middleware limita o corpo HTTP dessas rotas (recusa pelo `Content-Length` sem ler nada, ou interrompe a leitura ao passar do teto). O teto do formulário urlencoded é 3 × 2 MB porque cada byte do JSON pode virar `%XX`. O limite padrão do Starlette para campos de formulário (1 MB) foi elevado só nas rotas de importação de JSON; antes, JSON acima de ~1 MB já falhava com um erro 400 sem explicação.

**2026-12-21 · Etapa 3.2: contas sem login.**
A tabela `users` e a criação da conta vêm antes do login (3.3) para que a migração e o hash sejam revisados isoladamente. A interface web não muda.

**2026-12-21 · Senhas com scrypt da biblioteca padrão.**
Sem dependências novas. n=2¹⁵, r=8, p=1, sal de 16 bytes (`secrets`), hash de 32 bytes, comparação com `hmac.compare_digest`; `maxmem` explícito (o padrão de 32 MiB não basta). Formato autodescritivo `scrypt$n=…,r=…,p=…$sal$hash`, para subir o custo no futuro sem invalidar contas. Ao ler um hash guardado, parâmetros fora de limites razoáveis ou valor malformado resultam em senha recusada, nunca em exceção ou consumo absurdo de memória. Usuário inexistente executa uma verificação de mesmo custo (`verify_password_or_dummy`), para o tempo não revelar se o nome existe.

**2026-12-21 · Senha: 12 a 256 caracteres, sem regras de composição.**
Comprimento protege mais que exigir símbolos; o máximo evita custo excessivo. Só se recusa senha igual ao nome de usuário. Nome de usuário em minúsculas, só ASCII (`a-z`, números, `.`, `-`, `_`), para evitar nomes visualmente iguais com caracteres diferentes.

**2026-12-21 · Um único administrador, criado só pelo terminal.**
A tabela é genérica, mas um segundo usuário é recusado com mensagem clara. A senha só é lida com `getpass`, duas vezes; argumento, variável de ambiente, arquivo e entrada não interativa são recusados, para a senha não ficar em histórico do shell, lista de processos ou arquivos.

**2026-12-21 · Migração 0002 exige o comando `migrar`.**
Mantida a regra de que a inicialização não aplica migrações pendentes. Com a `0002`, também um banco v0.1 deixa de ser marcado sozinho na inicialização (há migração pendente depois da linha de base). `migrar` faz backup verificado antes e aplica tudo numa transação. O downgrade da `0002` é bloqueado, como o da linha de base: para voltar atrás, restaure um backup.

**2026-12-21 · Etapa 3.3: login por middleware central.**
`AuthMiddleware` fica entre a checagem de origem e o limite de corpo: tudo exige sessão, menos `/login` e `/static/`. Rotas futuras e inexistentes nascem protegidas (sem sessão, `/nao-existe`, `/docs` e `/openapi.json` vão para o login, sem revelar 404). POST sem sessão vai para `/login` sem `next` e sem ler o corpo.

**2026-12-21 · Sessão opaca no banco, não cookie assinado.**
Token de 256 bits (`secrets.token_urlsafe(32)`); o banco guarda só o SHA-256, então um backup ou cópia do banco não permite entrar. Logout e conta inativa invalidam no servidor. Validade: `agora < min(último uso + 8 h, criação + 24 h)`; o último uso é gravado no máximo a cada 60 s (a ociosidade pode, portanto, encerrar até 60 s antes). Cookie sem Max-Age (morre ao fechar o navegador), HttpOnly, SameSite=Strict; `Secure` só com `DML_COOKIE_SECURE=true`, porque o uso local é por http.

**2026-12-21 · Limite de tentativas por nome, persistido no banco.**
Chave: nome digitado normalizado e truncado em 64 caracteres, exista ou não. Tentativas durante o bloqueio não são registradas (não estendem o prazo) e não verificam a senha. As tentativas do processo são serializadas por um lock, para que requisições simultâneas não passem juntas pela checagem. Registros mais antigos que janela + bloqueio são apagados a cada tentativa. Limitação conhecida: bloquear por nome permite que alguém local trave o login do administrador por 15 min digitando senhas erradas (aceitável numa aplicação só local).

**2026-12-21 · Custo constante na verificação de senha.**
`verify_password_or_dummy` passou a executar sempre exatamente um scrypt: antes, uma senha vazia contra usuário existente respondia sem scrypt e contra inexistente com scrypt, o que revelava se o nome existia. Coberto por teste (contagem de chamadas e medição de tempo).

**2026-12-21 · Erros do banco sem parâmetros.**
O engine da aplicação usa `hide_parameters=True`: mensagens de erro do SQLAlchemy (que vão para o log) não mostram valores, como hashes de senha.

**2026-12-21 · Restaurar backup encerra as sessões vindas dele.**
Um backup guarda as sessões ativas naquele momento; sem isso, restaurá-lo faria uma sessão encerrada depois voltar a valer. Pela tela, a sessão de quem restaurou é mantida; pelo terminal, todas são encerradas. A mensagem da restauração de um backup v0.1 agora informa a revisão realmente alcançada (ex.: "marcado com a linha de base (0001) e atualizado até a revisão 0003").

**2026-12-21 · Banco desatualizado não abre a aplicação sem login.**
Se a verificação de sessão falhar por erro do banco (ex.: backup antigo restaurado sem as tabelas de sessão), a resposta é 503 com instrução de rodar `status`/`migrar`, nunca acesso sem login.

**2026-12-21 · Etapa 3.4: token CSRF derivado da sessão, sem migração.**
`csrf = base64url(HMAC-SHA256(chave = token puro da sessão, "dml-csrf-v1"))`. O token puro só existe no cookie HttpOnly (o banco guarda o SHA-256), então quem não tem o cookie não calcula o token, e o valor no HTML não revela a sessão. Muda a cada login, vale em várias abas e sobrevive a reinícios. Descartados: token aleatório no banco (migração 0004 sem ganho), chave do servidor em memória (invalidaria formulários a cada reinício), chave em arquivo/`.env` (segredo novo para administrar), token por requisição (quebra abas e o botão voltar), bibliotecas externas (dependência nova).

**2026-12-21 · Validação central por dependência global do FastAPI.**
`FastAPI(dependencies=[Depends(require_csrf)])`: vale para todas as rotas, inclusive as incluídas depois, e roda antes da função da rota. Não é middleware para não ler o corpo duas vezes: o Starlette guarda o formulário lido, e a checagem e `form_data` usam o mesmo limite por campo (`form_part_limit`), o que mantém a importação de JSON entre 1 e 2 MB funcionando; o 413 do limite de 2 MB continua vindo antes. Comparação com `hmac.compare_digest`; campo presente uma única vez e em ASCII. Os testes percorrem as rotas dentro dos grupos (`_IncludedRouter`) do FastAPI, exigem pelo menos as 42 rotas POST atuais e falham se uma rota ficar sem a dependência (inclusive rota Starlette pura ou `Mount` novo).

**2026-12-21 · Isenção única e exata: `POST /login`.**
O login ainda não tem sessão. Ele continua protegido por `Host`, `Origin`/`Referer`, SameSite=Strict e uso só em loopback; um CSRF de login só conseguiria entrar na conta do atacante, o que exigiria a senha do único administrador. Descartado o token pré-sessão (cookie próprio) por complexidade sem ganho real aqui. Testes falham se surgir outra isenção, em rota ou em formulário.

**2026-12-21 · Recusa por 403 com texto fixo, sem mandar recarregar.**
Recarregar a página do erro reenviaria o mesmo token antigo; por isso a mensagem orienta a voltar, conferir e reenviar, e a página de erro ganhou o botão "Voltar à página anterior". Validado no Chromium: aba antiga, logout e novo login em outra aba, envio recusado (403), voltar com o texto preservado e o token novo, reenvio aceito. O campo oculto tem `autocomplete="off"` como defesa extra para navegadores que restauram campos ocultos ao voltar (no Chromium não foi necessário). O log registra só o motivo (ausente, inválido, sem sessão), nunca o valor.

**2026-12-21 · Aviso de sessão encerrada com texto fixo.**
Quando havia um cookie de sessão que já não vale, o redirecionamento para `/login` leva só um código (`aviso=sessao` em GET, `aviso=sessao-acao` em alteração) e o servidor mostra um de dois textos fixos; a frase "a última ação não foi executada" só aparece no segundo caso. Qualquer outro valor é ignorado e nunca exibido. Logout voluntário apaga o cookie, então não gera aviso.

**2026-12-22 · Etapa 3.5: redefinição de senha só pelo terminal, antes de reconfirmação e auditoria.**
Sem ela, esquecer a senha deixava o administrador sem saída. `redefinir-senha` usa a conta única, não pede a senha atual (não resolveria o esquecimento) e exige digitar `REDEFINIR`. Quem tem o terminal e o arquivo do banco já poderia alterá-lo; o comando não amplia esse acesso. Descartados: apagar e recriar o usuário (muda o id e pode deixar o banco sem conta), senha temporária gerada (apareceria na tela), exigir o servidor parado (não há como garantir). Conta inativa é recusada, não reativada.

**2026-12-22 · Redefinição numa única transação, condicionada ao estado lido.**
Hash novo, fim de todas as sessões e limpeza das tentativas da conta têm um só commit; por isso `revoke_all_except`, que faz commit próprio, não foi reutilizada. O hash é calculado antes, para a trava durar pouco. A primeira instrução é um UPDATE que só vale se a conta estiver ativa e com o hash lido no início. Após erro ou Ctrl+C na gravação, a conta é relida para informar o que de fato aconteceu.

**2026-12-22 · Login relê a conta com a trava de escrita.**
O login lia o hash, rodava o scrypt e depois gravava a sessão; uma redefinição nesse intervalo deixava a senha antiga abrir sessão. Agora a primeira escrita da transação obtém a trava do SQLite e só então `password_hash` e `is_active` são relidos, como colunas: `select(User)` devolveria o objeto já carregado na sessão do SQLAlchemy. O lock do processo não bastava, porque o comando roda em outro processo.

**2026-12-22 · Senha exatamente como digitada; controle recusado só ao definir.**
O login web tirava os espaços das pontas da senha e o terminal não, então essas contas não entravam. A senha agora vem do formulário sem alteração (o nome de usuário continua sem espaços). Caracteres de controle e metades de caractere (inválidas em UTF-8) são recusados ao criar ou redefinir, com a dica de digitar em vez de colar; o login não aplica a regra, para não trancar contas existentes.

**2026-12-22 · O terminal nunca repete o que foi digitado.**
O `argparse` mostrava o argumento recusado, que podia ser a senha (`--senha ...`); a mensagem agora é fixa. Se o terminal não conseguir esconder a digitação, o comando recusa em vez de só avisar, como faria o `getpass`.

**2026-12-22 · Restaurar backup restaura também a senha.**
Manter a senha atual faria o banco deixar de ser igual ao backup. Em troca, há avisos antes de confirmar (tela e terminal), na mensagem de sucesso e, com texto fixo, na tela de login, porque quem restaura pode ser desconectado antes de ler a mensagem.

**2026-12-23 · Pacote JSON grava tudo ou nada, conferindo de novo com a trava.**
A gravação faz a primeira escrita (que obtém a trava do SQLite) e só então confere de novo canal, duplicata e oportunidade; checar antes de escrever deixava dois envios simultâneos criarem a mesma pauta. A releitura usa `populate_existing`, porque a sessão tem `expire_on_commit=False` e devolveria o objeto antigo. Os serviços de ganchos e roteiros ganharam versões `stage_*`, sem commit.

**2026-12-23 · Pacote estrito: campo desconhecido, chave repetida e tipo fora da lista são erros.**
Ignorar um campo esconderia erros de digitação e tentativas de marcar algo como verificado; o leitor padrão de JSON aceitaria a última de duas chaves iguais (recusado com `object_pairs_hook`). As outras importações de JSON continuam tolerantes, como antes.

**2026-12-23 · Trecho literal obrigatório, guardado na nota da fonte.**
Toda afirmação, exceto opinião, traz `excerpt` para ser localizado na fonte com Ctrl+F. Ele fica na nota da fonte, identificado como informado pela IA, o que evita uma migração. O aplicativo não abre os links nem confere os trechos: isso é humano.

**2026-12-23 · Fatos-chave do pacote vêm das afirmações.**
Um campo separado permitiria um fato-chave fora da checagem. Pelo mesmo motivo, os prompts deixaram de chamar os fatos-chave de "verificados pelo editor".

**2026-12-23 · Duplicata comparada no Python.**
Mesma regra do CSV (canal + título sem espaços nas pontas e em minúsculas). O `lower()` do SQLite só converte letras ASCII e trataria "É" e "é" como diferentes. Pauta duplicada é recusada com link para a existente; nunca é mesclada nem sobrescrita.

**2026-12-23 · Calendário copia só o que está salvo.**
Os botões não usam o título da pauta ou do roteiro no lugar de um título vazio, e avisam se a cópia falhar (a área de transferência ficaria com o texto anterior). O preenchimento a partir do roteiro só completa campos vazios e não salva.

**2026-12-23 · Fato-chave e afirmação ligados pelo texto.**
Os fatos-chave continuam sendo linhas de texto, sem chave estrangeira (evita migração). A correspondência usa o texto sem espaços nas pontas e em minúsculas, ignorando o marcador de lista que o aplicativo já descarta ao ler os fatos. Excluir uma afirmação remove a linha igual na mesma transação, relida com a trava de escrita, e não toca nos roteiros: a mensagem avisa para revisá-los.

**2026-12-23 · Prompts mostram tipo e situação de cada fato.**
Sem isso, tradição, hipótese e itens pendentes chegavam à IA como fatos comuns. O rótulo é calculado na hora e não é gravado em `key_facts`; o esqueleto de roteiro continua usando só o texto do fato.

**2026-12-24 · Pedido de produção exige aprovação e ausência de bloqueios.**
Incluir uma afirmação depois da aprovação não muda a situação do roteiro; só a situação deixaria sair um texto com afirmação pendente. Situação, bloqueios e conteúdo são lidos numa única transação, porque cada `SELECT` isolado veria um momento diferente do banco.

**2026-12-24 · O código de integridade não é assinatura.**
Ele detecta arquivo alterado ou incompleto. Provar a aprovação exigiria um segredo guardado nos dois lados, sem ganho real para um único usuário.

**2026-12-24 · Limites do vídeo só avisam.**
Título de 30 caracteres, detalhe de 60 e prompt de imagem de 45 palavras vêm da medição: o gerador lê até 77 tokens, não entende negação e transformou "warm gold" em pepitas de ouro. Recusar ou cortar inutilizaria roteiros já aprovados ou mudaria o que foi aprovado.

**2026-12-24 · A fila de produção é um projeto à parte.**
`producao/` e `app/` não se importam; o elo é o contrato do pedido. O computador do usuário não precisa de ffmpeg nem de modelos, e os testes de cada lado rodam separados.

**2026-12-24 · Itens prontos são identificados pelo conteúdo; a escolha do `refazer` fica no roteiro.**
Trocar um prompt gera outro pedido. Se a escolha ficasse no pedido, a frase refeita voltaria à versão antiga no vídeo novo.

**2026-12-24 · A trava da fila é do sistema operacional (`flock`), e as etapas a herdam.**
Um arquivo de trava comum ficaria para trás depois de uma queda. Herdada pelas etapas, ela também impede outra fila de entrar enquanto um processo antigo ainda grava.

**2026-12-24 · Entre pedidos do mesmo roteiro, só a data de aprovação decide qual vale.**
Dois arquivos na pasta saíam ambos como prontos, sem indicar o atual. O nome não serve (o navegador renomeia) e a data do arquivo muda ao copiar. Sem data ou com empate, a ferramenta avisa em vez de adivinhar, porque escolher errado publicaria um texto antigo.

**2026-12-24 · Só `baixar-modelos` usa a internet.**
Versão e SHA-256 de cada arquivo estão no repositório. `rodar` confere bibliotecas e modelos antes de começar e, se faltar algo, diz o que fazer. Um download no meio da fila poderia trazer outra versão sem ninguém notar.

**2026-12-24 · Número sem leitura certa vira aviso.**
O texto por extenso vai só para a voz; legenda e relatório ficam com o original. Um palpite silencioso só seria percebido depois de publicado.

**2026-12-24 · Na conferência, a dúvida reprova.**
Os dois ouvintes têm que concordar. A palavra ouvida sozinha resolve o alarme falso e também barra a troca que só o Whisper pegava. O custo é tempo: de 10% a 30% das frases certas são geradas de novo.

**2026-12-24 · Tentativas extras: uma e, se preciso, duas.**
Na entrega 2 eram três de uma vez, para carregar o modelo só uma vez. Medido com a voz real, gerar uma frase custa quase tanto quanto carregá-lo. O máximo continua em quatro.

**2026-12-25 · O texto do vídeo fica nas posições do vídeo 2.**
Primeira linha do título em y=300, legenda em y=1360 e aviso de IA em y=1440, com 192 px livres à direita para os botões. A primeira montagem seguiu as [“Universal Video Ad Safe Zones”](https://services.google.com/fh/files/misc/universalsafezones-youtube.pdf), que são de anúncios: elas reservam 672 px embaixo, para botões que um Short comum não tem, e empurravam a legenda para o meio da imagem.

**2026-12-25 · Título que não cabe não aparece, e o relatório avisa.**
Cortar mudaria o sentido de um texto aprovado, e diminuir abaixo de 60 px o deixaria ilegível no celular. Encurtar é decisão de quem escreve.

**2026-12-25 · O aviso de imagem criada por IA depende só de haver imagem gerada.**
Não existe campo no pedido nem opção no comando para desligá-lo.

**2026-12-25 · Imagem gerada passo a passo, sem a receita pronta do diffusers.**
A versão do diffusers que a voz exige não carrega a receita do SDXL com a versão do transformers que ela também exige. Usar só as peças evita um segundo ambiente de 1 GB e versões diferentes das mesmas bibliotecas.

**2026-12-25 · Volume em duas passadas.**
A primeira mede e a segunda aplica o mesmo ganho ao vídeo todo. Numa passada só, o ganho muda durante a fala.

**2026-12-25 · Imagens passam por um diretor e por um revisor independente.**
O vídeo 3 foi recusado pelo usuário: mãos deformadas junto à boca em três cenas e dentes derretidos em outra, aprovadas por quem as tinha escolhido, olhando miniaturas. Agora são várias opções por cena, reprovação com a imagem ampliada e um segundo agente, que não escolheu, com poder de veto.

**2026-12-25 · 8 passos na imagem final, e não 4.**
Com a mesma semente a composição é a mesma, mas em 4 passos a pele e os tecidos saem com grão e manchas coloridas. Custa uns 25 s a mais por imagem num processador com cálculo em 16 bits. Os 4 passos ficam para os rascunhos.

**2026-12-25 · `produzir` conduz por arquivos e não chama agentes.**
O comando faz o que é da máquina, guarda o estado e termina dizendo que agente falta e com que texto. A sessão chama os agentes (`.claude/skills/produzir/SKILL.md`). Assim a ordem, os vetos e a retomada são testáveis sem agentes, e o texto que o revisor recebe é sempre o mesmo, sem a opinião do diretor.

**2026-12-25 · A imagem do vídeo é o próprio arquivo aprovado.**
Antes, a fila recebia o prompt e a semente e pintava de novo. Agora a imagem final é um item da fila desde o começo, e a montagem confere o SHA-256 que o revisor viu.

**2026-12-25 · A aprovação é de um arquivo, pelo SHA-256, e o nome diz quando ela falta.**
MP4 com imagens de verdade sai com `-NAO-APROVADO` no nome e um aviso no alto do relatório, em qualquer comando. Só o `VÍDEO APROVADO` para aquele SHA-256 tira a marca; se o arquivo mudar, ela volta. O vídeo do gerador falso, em `rodar`, mantém o nome antigo: o relatório dele já diz que é teste e que não foi aprovado. O registro protege de engano, e não de quem edite os arquivos de propósito.

**2026-12-25 · Rascunhos em rodadas: 2 ideias × 1 semente por cena.**
Ideias diferentes ajudam mais do que outra semente da mesma ideia. São 14 imagens num vídeo de 7 cenas, em vez de 28; só a cena sem candidato bom ganha mais.

**2026-12-25 · Blocos de 24 minutos.**
A nuvem encerra em 30 min um comando em segundo plano. Depois de 16 min nada novo começa, e em 24 o que estiver em andamento é parado; os itens prontos ficam guardados. Aumentar o limite no ambiente dependeria de uma configuração que o repositório não controla.

**2026-12-25 · Modelos em 12 conexões e conferência da rede por endereço.**
A nuvem só guarda a cópia pronta da máquina se a preparação acabar em uns 5 minutos. Com 12 conexões, os 13 GB levaram 45 s. O Hugging Face manda baixar de um endereço que varia, então `conferir-rede` o descobre na hora e diz qual falhou.

**2026-12-26 · Um diretor por pedido, com um trabalho numerado.**
O plano pela metade parecia um plano novo, e o comando pedia outro diretor com o primeiro ainda trabalhando. Agora cada trabalho tem um número e fica aberto até o diretor gravar esse número em `terminei`, ou a sessão avisar que o agente acabou (`--diretor-terminou`), porque um agente pode cair sem escrever nada. Se ele acabar sem resolver, o motivo volta num pedido novo; três vezes seguidas param o pedido, em vez de repetir o mesmo aviso para sempre.

**2026-12-26 · Rede do ambiente: os desvios conhecidos do Hugging Face e mais `*.cdn.hf.co`.**
A lista só com nomes exatos falhou na preparação automática do `dark-media-lab`: o download foi desviado para `us.gcp.cdn.hf.co`, que nos testes nunca tinha aparecido como desvio. O curinga cobre os próximos desvios sem abrir a rede inteira, e o SHA-256 de cada arquivo continua sendo conferido com a lista fixa.

**2026-12-26 · Objeto coberto pelo texto: muda a ideia, e não a semente.**
No vídeo 4, 36 dos 54 rascunhos foram para uma cena em que o título cobria a Lua. Agora a primeira rodada já pede a posição numa ideia e tira o objeto da outra. O diretor registra no plano o rascunho coberto e a palavra do objeto; em 2 rodadas da mesma cena, só valem ideias novas sem essa palavra. O registro é do diretor porque só ele vê a imagem; quem conta é o programa, que guarda tudo no estado, para um plano reescrito não zerar a conta. Duas escolhas para não trocar economia por qualidade nem por parada: o rascunho já visto e não coberto continua valendo, e um registro errado é avisado, mas não conta nem gasta tentativa. Os limites de vetos e de rodadas não mudaram.

**2026-12-26 · Lua sem horizonte.**
Pedir a posição por palavras não basta para a Lua. Em 25 rascunhos com o gerador de verdade e o texto do vídeo por cima, o título ou o detalhe cobriu a Lua em 13 dos 17 com paisagem embaixo, mesmo pedindo “just above the horizon”, e em 1 dos 8 sem horizonte (janela, céu liso, acima das nuvens). O sol ficou livre nos 4 rascunhos pintados. São poucas imagens, com 1 a 3 sementes por ideia: orientam o diretor, mas não provam a economia num vídeo.
