# Migração de dados entre GLPIs

Ferramentas para levar dados de um GLPI de **origem** para um GLPI de **destino**.
O repositório tem três partes, usadas em momentos diferentes:

| Parte | O que faz | Quando usar |
|---|---|---|
| `app/` | Lê os dados na origem e grava no destino, item a item, pela API REST dos dois GLPIs | Sempre que for migrar dados (fluxos A e B) |
| `container/` | Sobe um GLPI 11.0.5 completo (MariaDB + GLPI + nginx) | Só quando for preciso criar o destino (fluxo B) ou atualizar por dump (fluxo C) |
| `dados/` | Guarda o de-para, os caches e os relatórios das execuções | Preenchida pelo uso; fica só na máquina de quem executa, nunca vai para o Git |

## Fluxos

```
              ┌──────────────── máquina de quem migra ─────────────────┐
              │  python3 -m app.migrations.<script>                     │
              │    lê .env (URLs e tokens)  ·  grava dados/ (local)     │
              └────────────┬───────────────────────────┬───────────────┘
                           │ GET                        │ GET + POST/PUT
                           ▼                            ▼
                    GLPI ORIGEM                  GLPI DESTINO
                    (já existe; não              A) um GLPI que já existe, ou
                     passa pelo nginx)           B) a stack de container/:
                                                    :8081 nginx → glpi:80 → db:3306
```

| Fluxo | Situação | O que usar |
|---|---|---|
| **A** | Origem e destino já existem | `app/` + `.env` (bloco 1). `container/` não é usado. |
| **B** | É preciso criar o destino: um ensaio descartável na própria máquina, ou o destino oficial num servidor com Docker | `container/` (compose ou swarm) para subir o destino; depois, `app/` como no fluxo A |
| **C** | Atualizar um GLPI 10 bare-metal para GLPI 11 em Docker copiando o banco inteiro (dump), sem API | `container/` + o guia do fluxo C, no fim deste arquivo |

## Estrutura do repositório

```
GLPI/
├── app/                        código da migração por API (Python)
│   ├── commands/               camada 1 · comandos do operador
│   ├── migrations/             camada 2 · scripts de migração (migrate_*.py)
│   ├── migrations_rules/       camada 3 · regras de migração
│   │   ├── models/
│   │   ├── resources/
│   │   └── transformation/
│   ├── glpi/                   camada 4 · cliente da API do GLPI (glpi_api.py)
│   │   └── leitura/
│   ├── armazenamento/          camada 4 · estado local (de-para, caches)
│   └── config/                 camada 4 · leitura do .env
├── container/                  stack opcional de um GLPI destino
│   ├── docker-compose.yml      para uma máquina
│   ├── docker-swarm.yml        para um cluster Docker Swarm
│   ├── nginx/default.conf      porta de entrada do GLPI da stack
│   └── Makefile                comandos da stack (make help)
├── dados/                      local, fora do Git
├── tests/
├── .env.example                modelo de configuração (cp .env.example .env)
├── ARCHITECTURE.md             arquitetura em camadas do app/
└── README.md
```

## Arquitetura do código (`app/`)

O código está organizado em quatro camadas. Cada uma só importa as de baixo: os
comandos chamam as migrações, as migrações usam as regras, e a infraestrutura é quem
fala com o GLPI, com os arquivos locais e com o `.env`. O detalhamento está no
[ARCHITECTURE.md](ARCHITECTURE.md).

| Camada | Diretório | Responsabilidade | Estado atual |
|---|---|---|---|
| 1 · Comandos | `app/commands/` | Recebe o comando do operador e mostra o resultado | `__main__.py` criado, ainda vazio |
| 2 · Migrações | `app/migrations/` | Executa cada migração passo a passo | Os 5 scripts `migrate_*.py`; cada um ainda contém também a parte de comando e as regras |
| 3 · Regras de migração | `app/migrations_rules/` | Decide o que copiar, como comparar e como traduzir ids (sem acesso à rede) | Vazia: as regras ainda estão dentro dos scripts |
| 4 · Infraestrutura | `app/glpi/`, `app/armazenamento/`, `app/config/` | Fala com a API do GLPI, guarda o estado local e lê o `.env` | `app/glpi/glpi_api.py` (sessão, paginação, leitura e gravação); as demais pastas vazias |

A reorganização é incremental: os scripts já rodam na estrutura nova, e as funções
vão sendo extraídas deles para as camadas 1, 3 e 4.

### Scripts de migração

| Script | O que migra | Como evita duplicar ao rodar de novo |
|---|---|---|
| `migrate_entities.py` | `Entity`, preservando a hierarquia | Pai + nome |
| `migrate_service_levels.py` | `SLA` e qualquer itemtype simples via `--itemtype` (ex.: `Project`). Com `--with-tasks`, também `ProjectTask`; com `--with-links`, também `ProjectTaskLink` | Campos de `--match-fields`; tarefas pelo uuid; vínculos por origem + destino + tipo |
| `migrate_mail_receiver_rules.py` | `Rule` do tipo `RuleMailCollector`, com critérios e ações | Nome da regra |
| `migrate_ticket_business_rules.py` | `Rule` do tipo `RuleTicket`, com critérios e ações | Nome da regra |
| `migrate_tickets.py` | `Ticket` e seus atores (requerente, atribuído, observador), em lotes | Arquivo de de-para (`--depara-file`) |

## Pré-requisitos

- **Python 3.10 ou mais novo.** Os scripts usam só a biblioteca padrão; não há nada
  para instalar com `pip`.
- **Acesso de rede** da máquina até as URLs dos dois GLPIs.
- **API REST habilitada nos dois GLPIs**, com App-Token e token de usuário. O passo a
  passo está nos comentários do `.env.example`. O usuário precisa de um perfil que veja
  tudo (ex.: Super-Admin): sem o direito "Ver todos" em Chamados, a origem lista só
  parte dos tickets.
- **Só para os fluxos B e C:** Docker com Compose v2 e `make`. Para o Swarm, um nó
  iniciado com `docker swarm init`.

## Configuração

```bash
cp .env.example .env
```

- **Bloco 1 (MIGRAÇÃO):** obrigatório para usar `app/`. URLs e tokens da origem e do
  destino, e os de-para opcionais.
- **Bloco 2 (CONTAINER):** só para os fluxos B e C. Senhas do banco da stack, endereço
  e porta.

Os scripts leem o `.env` da pasta onde são executados: rode-os sempre a partir da raiz
do repositório.

## Fluxo A — Migrar entre dois GLPIs pela API

Regras gerais:

- Rode a partir da raiz: `python3 -m app.migrations.<script> ...`.
- **Todo script roda em dry-run por padrão:** mostra o que faria e não grava nada. Só
  grava no destino com `--execute`. Rode sempre o dry-run antes.
- Rodar de novo é seguro: o que já existe no destino aparece como `SKIP`. Com
  `--update-existing`, o que já existe recebe as diferenças da origem (entidades,
  registros e tickets).
- Guarde as saídas em `dados/`, por exemplo: `... | tee dados/entidades_dryrun.txt`.
- **Usuários, grupos, categorias, tipos de requisição e calendários não são migrados
  pelos scripts:** eles precisam existir no destino. Se os ids forem diferentes entre
  origem e destino, preencha `GLPI_FIELD_MAPS` no `.env`. O script de tickets lista, no
  fim, os ids que passaram sem de-para; confira essa lista antes do `--execute`.

Ordem recomendada (cada passo usa o que o anterior criou):

**1. Conferir o acesso aos dois lados** (só leitura):

```bash
python3 -m app.migrations.migrate_entities inspect --side both
```

**2. Entidades:**

```bash
python3 -m app.migrations.migrate_entities migrate | tee dados/entidades_dryrun.txt
python3 -m app.migrations.migrate_entities migrate --execute | tee dados/entidades_execucao.txt
```

**3. SLA:**

```bash
python3 -m app.migrations.migrate_service_levels migrate --itemtype SLA
```

**4. Regras** (coletor de e-mail e regras de negócio de tickets):

```bash
python3 -m app.migrations.migrate_mail_receiver_rules migrate
python3 -m app.migrations.migrate_ticket_business_rules migrate
```

Não use `--recreate-existing`: hoje ele cria uma segunda regra com o mesmo nome em vez
de substituir a existente.

**5. Projetos, tarefas e vínculos:**

```bash
python3 -m app.migrations.migrate_service_levels migrate --itemtype Project \
  --fields all --match-fields name,entities_id,is_deleted --include-deleted \
  --with-tasks --task-cache dados/tarefas_origem.json --with-links
```

- `--fields all` é necessário: sem ele, o script usa a lista de campos de SLA.
- As tarefas são lidas uma a uma por id (de 1 até `--task-max-id`, padrão 3000),
  porque a listagem da API só traz as tarefas em que o usuário está na equipe. O
  resultado fica no `--task-cache`; apague o arquivo para ler de novo. Aumente
  `--task-max-id` se a origem tiver ids maiores.

**6. Tickets, em lotes:**

```bash
python3 -m app.migrations.migrate_tickets --limit 50 --depara-file dados/tickets_depara.json
python3 -m app.migrations.migrate_tickets --limit 50 --depara-file dados/tickets_depara.json --execute
```

- **Sempre passe `--depara-file dados/tickets_depara.json`.** É esse arquivo que
  registra os tickets já migrados. Sem ele, o script não encontra o de-para e uma
  execução com `--execute` duplica os tickets no destino.
- `--order DESC` (padrão) começa pelos mais recentes; `--order ASC`, pelos mais
  antigos. Para o próximo lote: `--start 50`, `--start 100`...
- Os tickets são criados sem disparar e-mails nem regras de negócio no destino.

## Fluxo B — Subir um GLPI destino com `container/`

Os dois arquivos sobem a mesma stack (MariaDB 10.6 + GLPI 11.0.5 + nginx); muda só
onde ela roda. Use um **ou** o outro.

| Arquivo | Onde roda | Comando |
|---|---|---|
| `docker-compose.yml` | Uma máquina: o notebook de quem vai ensaiar, ou um servidor avulso com Docker | `make up` |
| `docker-swarm.yml` | Um cluster Docker Swarm da empresa | `make swarm-up` |

Quando usar:

- **Ensaio:** subir um destino descartável, migrar, conferir e apagar tudo com
  `make rm-volumes`, sem tocar no destino real.
- **Destino oficial num servidor único com Docker:** compose.
- **Destino oficial no cluster Swarm:** swarm (só se a empresa usa Swarm).

### Passo a passo (compose)

1. Preencha o bloco 2 do `.env` (as duas senhas são obrigatórias).
2. Suba a stack:
   ```bash
   cd container
   make up            # ou, da raiz: make -C container up
   make logs-glpi     # acompanhe a primeira inicialização
   ```
3. Acesse `http://localhost:8081` (ou a porta definida em `GLPI_HTTP_PORT`). Se abrir
   o assistente de instalação, conclua-o com os dados do bloco 2 (servidor `db`,
   usuário e senha do banco).
4. Troque as senhas das contas padrão do GLPI: `glpi`, `tech`, `normal` e `post-only`.
5. Habilite a API e gere os tokens (passo a passo no `.env.example`). No bloco 1 do
   `.env`, use `TARGET_GLPI_URL=http://localhost:8081`.
6. Siga o fluxo A.

### Swarm

```bash
docker swarm init     # uma vez por cluster
cd container
make swarm-up
```

- A porta é publicada em todos os nós do cluster.
- O banco e o GLPI ficam fixos no nó manager, porque os volumes são locais.
- O Swarm não deixa alterar uma config depois de criada: a cada mudança no
  `nginx/default.conf`, troque o sufixo do nome da config no `docker-swarm.yml`
  (`glpi_nginx_default_conf_v2` → `_v3`) antes do deploy.

### Onde o nginx entra

O nginx é a porta de entrada do GLPI que a stack sobe. Ele é o único serviço com porta
aberta no host; `glpi` e `db` ficam só na rede interna da stack. Tanto o navegador
quanto o script de migração acessam o destino por ele:

```
app/ ──GET/POST/PUT──► host:8081 ──► nginx ──► glpi:80 ──► db:3306
```

| Configuração | Para que serve |
|---|---|
| `listen 80` + porta publicada `8081` | Ponto único de acesso ao GLPI da stack |
| `proxy_pass http://glpi:80` | Encaminha para o container `glpi` pela rede interna |
| `proxy_set_header Host` e `X-Forwarded-*` | O GLPI monta links e redirecionamentos com o endereço que o usuário acessou (`host:8081`) |
| `client_max_body_size 100M` | Anexos e documentos maiores que o padrão de 1 MB do nginx |
| `proxy_*_timeout 300` | Requisições longas (listagens grandes da API, telas de atualização) não caem por tempo |

O GLPI de origem nunca passa por esse nginx. Se o destino já existe em outro servidor,
a stack inteira (compose, swarm e nginx) não é usada.

Acesso pela rede:

- Por padrão, a stack só aceita conexões da própria máquina
  (`GLPI_BIND_ADDRESS=127.0.0.1`). Para liberar para outras máquinas, use
  `GLPI_BIND_ADDRESS=0.0.0.0`, e só depois de trocar as senhas padrão do GLPI.
- A stack usa HTTP, sem TLS. Fora de `localhost`, App-Token, token de usuário e sessão
  trafegam em texto puro. Para uso pela rede, ative HTTPS no nginx.

### Comandos da stack

Rode dentro de `container/` (ou da raiz com `make -C container <alvo>`). `make help`
lista todos.

| Comando | O que faz |
|---|---|
| `make build` | Baixa ou atualiza as imagens |
| `make up` / `make down` / `make restart` / `make ps` | Sobe, derruba, reinicia e mostra o status |
| `make logs` / `make logs-db` / `make logs-glpi` / `make logs-nginx` | Logs |
| `make edit-nginx-conf` | Edita o `nginx/default.conf` |
| `make backup` | Dump do banco + arquivos do projeto + volumes, em `container/backups/<data>/` |
| `make restore BACKUP_SOURCE=backups/<data>` | Restaura um backup feito com `make backup` |
| `make restore-dump DUMP_DIR=backups/migration` | Fluxo C: **apaga** o banco da stack e importa o dump |
| `make swarm-up` | Deploy no Swarm |
| `make export-db` | Exporta o banco para `glpi_clean.sql` |
| `make clean-db` | **Apaga** tickets, acompanhamentos, logs, eventos e fila de e-mails |
| `make rm-images` | Remove as imagens |
| `make rm-volumes` | **Apaga** containers e volumes: o GLPI volta vazio |
| `make prune` | Remove imagens sem uso |

## Segurança dos dados

- **O que fica só na máquina de quem executa:** o `.env` (tokens e senhas) e a pasta
  `dados/` (de-para, cópia das tarefas da origem, relatórios com títulos de chamados).
  O `.gitignore` já exclui os dois, além de dumps (`*.sql`), backups e saídas que os
  scripts gravem fora de `dados/`.
- **Backups do `make backup`:** ficam em `container/backups/` e contêm o banco inteiro
  e os volumes do GLPI (documentos, anexos e plugins), que podem ter dados da empresa.
  O `.env` não entra no backup. Não compartilhe nem versione.
- **Antes de cada commit,** confira o que vai entrar: `git add -A --dry-run`.

---

## Fluxo C — Atualização por dump: GLPI 10 (instalação tradicional) → GLPI 11 (Docker)

> Guia da atualização por dump: o banco e os arquivos de um GLPI 10 instalado direto
> no servidor são restaurados num GLPI 11 em Docker, que atualiza o banco sozinho. Não
> usa a API nem os scripts de `app/`.
>
> Os passos 4 a 7 estão automatizados: `cd container && make restore-dump DUMP_DIR=backups/migration`.
> Para executá-los à mão, rode os comandos dentro de `container/`, com a variável
> `MYSQL_ROOT_PASSWORD` exportada no shell.

### Ambiente Docker (destino)

| Item | Valor |
|---|---|
| Versão GLPI | 11.0.5 (`glpi/glpi:11.0.5`) |
| Banco | MariaDB 10.6 (`mariadb:10.6`) |
| Volume dados | `glpi_glpi_data` → `/var/glpi` |
| Volume plugins | `glpi_glpi_plugins` → `/var/www/glpi/plugins` |
| Volume marketplace | `glpi_glpi_marketplace` → `/var/www/glpi/marketplace` |

> O GLPI 11 detecta que o banco está na versão 10 e executa a migração automática
> na primeira inicialização. Não é necessário rodar nenhum script manual.

> **Mesma engine:** a stack usa MariaDB 10.6. Se a origem usar outra versão ou outro
> banco (MySQL), confirme a compatibilidade do dump ou ajuste a imagem do serviço `db`
> em `container/docker-compose.yml`.

### Passo 1 — Verificar caminhos no servidor de origem

Execute **no servidor de origem**. Ajuste `GLPI_DIR` para o diretório de instalação
do GLPI (em instalações a partir do tarball, costuma ser `/var/www/html/glpi`). Use o
mesmo terminal nos passos 1 e 2: as variáveis são reaproveitadas.

```bash
GLPI_DIR="/caminho/da/instalacao/glpi"

# Confirmar versão
cat "$GLPI_DIR/version"

# Verificar se há diretório de dados customizado (geralmente não há em instalações tarball padrão)
cat "$GLPI_DIR/config/local_define.php" 2>/dev/null || echo "Sem local_define.php — usando padrão"

# Servidor, usuário e nome do banco (sem exibir a senha)
grep -E "dbhost|dbuser|dbdefault" "$GLPI_DIR/config/config_db.php"
```

Para instalação tarball padrão do GLPI 10, os diretórios relevantes são:

| Diretório | Conteúdo |
|---|---|
| `$GLPI_DIR/files/` | Documentos, uploads, sessões, logs |
| `$GLPI_DIR/plugins/` | Plugins instalados |
| `$GLPI_DIR/marketplace/` | Plugins do marketplace |
| `$GLPI_DIR/config/` | Configurações (incluído no dump do banco, mas útil como referência) |

### Passo 2 — Criar o backup no servidor de origem

Execute **no servidor de origem** como root ou com `sudo`.

#### 2.1 — Criar diretório de backup

```bash
BACKUP_DIR="/tmp/glpi_migration_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$BACKUP_DIR"
echo "Backup em: $BACKUP_DIR"
```

Anote o caminho exibido: ele é usado no passo 3.

#### 2.2 — Dump do banco (MariaDB)

O MariaDB usa `mysqldump` ou `mariadb-dump` (ambos funcionam):

```bash
# Nome do banco (valor de dbdefault no passo 1) e um usuário com acesso a todas as tabelas
DB_NAME="glpi"
DB_ADMIN_USER="root"

mysqldump \
  -u "$DB_ADMIN_USER" \
  -p \
  --single-transaction \
  --skip-extended-insert \
  --routines \
  --triggers \
  --default-character-set=utf8mb4 \
  "$DB_NAME" > "$BACKUP_DIR/database.sql"

echo "Dump gerado: $(du -sh $BACKUP_DIR/database.sql)"
```

> `--skip-extended-insert` gera um INSERT por linha, facilitando depuração.
> `--single-transaction` garante consistência sem bloquear o MariaDB.

Verifique que o dump não começa com avisos:

```bash
head -3 "$BACKUP_DIR/database.sql"
# Deve iniciar com: -- MariaDB dump ... ou -- MySQL dump ...
```

#### 2.3 — Backup dos arquivos de dados

```bash
# Arquivos de dados (documentos, uploads, cache, logs)
tar -czf "$BACKUP_DIR/glpi_data.tar.gz" -C "$GLPI_DIR/files" .
tar -czf "$BACKUP_DIR/glpi_plugins.tar.gz" -C "$GLPI_DIR/plugins" .

if [ -d "$GLPI_DIR/marketplace" ]; then
  tar -czf "$BACKUP_DIR/glpi_marketplace.tar.gz" -C "$GLPI_DIR/marketplace" .
else
  echo "Marketplace não encontrado, ignorado."
fi

echo "Tamanho total:"
du -sh "$BACKUP_DIR"
```

### Passo 3 — Transferir o backup para o host Docker

Execute **no host Docker**, dentro da pasta `container/` do projeto:

```bash
ORIGEM="usuario@servidor-origem"                       # acesso SSH ao servidor de origem
ORIGEM_PORTA_SSH="22"
BACKUP_REMOTO="/tmp/glpi_migration_AAAAMMDD_HHMMSS"    # diretório exibido no passo 2.1
DESTINO_LOCAL="./backups/migration"

mkdir -p "$DESTINO_LOCAL"
rsync -avz --progress -e "ssh -p $ORIGEM_PORTA_SSH" "$ORIGEM:$BACKUP_REMOTO/" "$DESTINO_LOCAL/"

echo "Arquivos recebidos:"
ls -lh "$DESTINO_LOCAL/"
```

> Alternativa com `scp`:
> ```bash
> scp -P "$ORIGEM_PORTA_SSH" -r "$ORIGEM:$BACKUP_REMOTO/." "$DESTINO_LOCAL/"
> ```

Depois de conferir os arquivos aqui, apague o diretório do backup no servidor de
origem (o do passo 2.1): ele guarda o banco inteiro em `/tmp`.

### Passo 4 — Preparar o ambiente Docker

Execute **no host Docker**, dentro da pasta `container/` do projeto:

```bash
# Parar qualquer container em execução
docker compose --env-file ../.env down

# Criar volumes (se ainda não existirem)
docker volume create glpi_glpi_data
docker volume create glpi_glpi_plugins
docker volume create glpi_glpi_marketplace
```

---

### Passo 5 — Restaurar os arquivos nos volumes

O volume `glpi_data` do container mapeia `/var/glpi`, que equivale ao `files/` do
bare-metal. Plugins e marketplace têm volumes próprios.

```bash
DESTINO_LOCAL="./backups/migration"

# Dados (documentos, uploads, etc.)
docker run --rm \
  -v glpi_glpi_data:/target \
  -v "$(pwd)/$DESTINO_LOCAL":/backup:ro \
  alpine:3.20 \
  sh -c "rm -rf /target/* /target/.[!.]* 2>/dev/null; tar -xzf /backup/glpi_data.tar.gz -C /target"

# Plugins
docker run --rm \
  -v glpi_glpi_plugins:/target \
  -v "$(pwd)/$DESTINO_LOCAL":/backup:ro \
  alpine:3.20 \
  sh -c "rm -rf /target/* /target/.[!.]* 2>/dev/null; tar -xzf /backup/glpi_plugins.tar.gz -C /target"

# Marketplace (se o arquivo existir)
[ -f "$DESTINO_LOCAL/glpi_marketplace.tar.gz" ] && \
  docker run --rm \
    -v glpi_glpi_marketplace:/target \
    -v "$(pwd)/$DESTINO_LOCAL":/backup:ro \
    alpine:3.20 \
    sh -c "rm -rf /target/* /target/.[!.]* 2>/dev/null; tar -xzf /backup/glpi_marketplace.tar.gz -C /target" || \
  echo "Sem marketplace para restaurar."
```

---

### Passo 6 — Restaurar o banco de dados

```bash
DESTINO_LOCAL="./backups/migration"

# Subir apenas o container do banco
docker compose --env-file ../.env up -d db

# Aguardar MySQL estar pronto
until docker exec glpi_mysql mysqladmin ping -h 127.0.0.1 -u root -p"${MYSQL_ROOT_PASSWORD}" --silent 2>/dev/null; do
  echo "Aguardando MySQL..."; sleep 3
done

# Recriar o banco limpo
docker exec -i glpi_mysql mysql -u root -p"${MYSQL_ROOT_PASSWORD}" -e \
  "DROP DATABASE IF EXISTS \`glpi\`; CREATE DATABASE \`glpi\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"

# Importar o dump
# grep -v filtra avisos do MariaDB/mysqldump que possam contaminar o SQL
grep -v '^mysqldump:\|^mariadb-dump:' "$DESTINO_LOCAL/database.sql" | \
  docker exec -i glpi_mysql mysql -u root -p"${MYSQL_ROOT_PASSWORD}" glpi

echo "Banco restaurado."
```

---

### Passo 7 — Subir a stack completa

```bash
docker compose --env-file ../.env up -d
```

Acompanhe os logs — o GLPI 11 irá detectar o banco na versão 10 e rodar a
migração automática. Isso pode levar alguns minutos:

```bash
docker compose --env-file ../.env logs -f glpi
```

Aguarde até surgir uma mensagem indicando que o GLPI está pronto.

---

### Passo 8 — Validação pós-migração

Acesse `http://<host-docker>:8081` e verifique (de outra máquina, só com `GLPI_BIND_ADDRESS=0.0.0.0` no `.env`):

- [ ] Login com credenciais de produção funciona
- [ ] Tickets, usuários e inventário estão presentes
- [ ] Documentos e imagens anexadas carregam corretamente
- [ ] Plugins aparecem em **Configuração → Plugins** (verifique compatibilidade com v11)
- [ ] Sem erros críticos em **Configuração → Logs de erros**
- [ ] Ações automáticas (cron) ativas: **Configuração → Ações automáticas**
- [ ] Testar envio/recebimento de e-mail se configurado

---

### Observações importantes

#### Plugins

Verifique compatibilidade de cada plugin com o GLPI 11 antes de liberar para os
usuários. Plugins incompatíveis devem ser desativados ou atualizados:
**Configuração → Plugins**

#### URL de acesso (url_base)

Se a URL mudar (ex.: de `http://servidor-producao/glpi` para `http://novo-host:8081`),
corrija no banco após a importação:

```bash
docker exec -i glpi_mysql mysql -u root -p"${MYSQL_ROOT_PASSWORD}" glpi -e \
  "UPDATE glpi_configs SET value='http://novo-host:8081' WHERE name='url_base';"
```

Ou ajuste via interface: **Configuração → Configuração Geral → URL da aplicação**

#### Configurações de e-mail e LDAP

Ficam salvas no banco e serão restauradas automaticamente. Valide a conectividade
pois o container pode ter restrições de rede diferentes do bare-metal.

#### Rollback

O servidor de produção **não é alterado** em nenhum momento deste processo.
Caso algo dê errado, basta não redirecionar o DNS e continuar usando o bare-metal
enquanto investiga:

```bash
docker compose --env-file ../.env logs -f glpi
```
