# Arquitetura do `app/` (migração GLPI por API)

> **Estado:** em transição (02/12/2026). A estrutura de camadas já existe em `app/`.
> Os scripts foram movidos para `app/migrations/` e o cliente da API para
> `app/glpi/glpi_api.py`, sem mudança de comportamento. As demais pastas ainda estão
> vazias e vão recebendo as funções extraídas dos scripts. Este documento descreve a
> arquitetura-alvo e para onde vai cada parte do código atual.

## Contexto

O `app/` migra dados de um GLPI de origem (ex.: GLPI 10) para um GLPI de destino
(ex.: GLPI 11) pela API REST. Ele não acessa banco de dados: lê na origem e grava no
destino, item a item. Os fluxos de uso (migrar entre GLPIs que já existem, subir um
destino com `container/`, atualizar por dump) estão no [README.md](README.md).

Hoje o código está em seis arquivos:

| Arquivo | O que faz |
|---|---|
| `app/glpi/glpi_api.py` | Cliente HTTP da API e utilitários compartilhados |
| `app/migrations/migrate_entities.py` | Migra `Entity`, preservando a hierarquia |
| `app/migrations/migrate_service_levels.py` | Migra `SLA`, `Project` e qualquer itemtype simples, mais `ProjectTask` e `ProjectTaskLink` |
| `app/migrations/migrate_mail_receiver_rules.py` | Migra `Rule` com subtipo `RuleMailCollector` |
| `app/migrations/migrate_ticket_business_rules.py` | Migra `Rule` com subtipo `RuleTicket` (cópia do anterior) |
| `app/migrations/migrate_tickets.py` | Migra `Ticket` e seus atores, em lotes |

Cada script ainda faz tudo sozinho: lê argumentos, aplica a regra, fala com o GLPI,
guarda estado e imprime o resultado. Por isso há tanta duplicação: `sanitize_payload`
tem 5 cópias, `compute_changes` 3, `inspect_side` 4 e `main` 5. Também por isso cada
novo itemtype custa um script inteiro.

A arquitetura abaixo separa essas responsabilidades em quatro camadas. Assim, crescer
passa a significar acrescentar uma peça no lugar certo, e não copiar um arquivo.

---

## Visão geral

```
┌─────────────────────────────────────┐
│ 1. COMANDOS                         │  conhece argparse e o terminal
│    app/commands/                    │
└─────────────────┬───────────────────┘
                  │ chama
                  ▼
┌─────────────────────────────────────┐
│ 2. MIGRAÇÕES                        │  conhece a sequência de passos de cada migração
│    app/migrations/                  │
└─────────────────┬───────────────────┘
                  │ usa
                  ▼
┌─────────────────────────────────────┐
│ 3. REGRAS DE MIGRAÇÃO               │  conhece as regras: o que copiar, como comparar,
│    app/migrations_rules/            │  como traduzir ids (sem urllib, print ou os.getenv)
└─────────────────▲───────────────────┘
                  │ implementa os contratos
┌─────────────────┴───────────────────┐
│ 4. INFRAESTRUTURA                   │  conhece o GLPI, os arquivos locais e o .env
│    app/glpi/  app/armazenamento/    │
│    app/config/                      │
└─────────────────────────────────────┘

   app/commands/montagem.py é o único ponto que conhece a infraestrutura
   e a entrega pronta para as migrações.

   Fora das camadas: container/ (ambiente opcional de um GLPI destino),
   dados/ (estado local, fora do Git) e tests/.
```

### Regra de dependência

- Uma camada só importa as camadas abaixo dela.
- A **camada 3 não importa nenhuma outra camada**. Ela declara contratos
  (`contratos.py`) com o que precisa de fora: ler a origem, gravar no destino, guardar
  o de-para.
- A **infraestrutura implementa esses contratos**. A seta aponta para cima: a
  infraestrutura depende das regras, e não o contrário.
- As **migrações usam os contratos**, nunca a classe concreta `GLPIClient`.
- Só o `app/commands/montagem.py` cria os objetos concretos e os conecta.

| Camada | Diretório(s) | Pode importar |
|---|---|---|
| 1 · Comandos | `app/commands/` | `app/migrations/` e `app/migrations_rules/models/`; só o `montagem.py` importa a camada 4 |
| 2 · Migrações | `app/migrations/` | `app/migrations_rules/` |
| 3 · Regras de migração | `app/migrations_rules/` | nada do próprio pacote |
| 4 · Infraestrutura | `app/glpi/`, `app/armazenamento/`, `app/config/` | `app/migrations_rules/contratos.py` e `models/` |

Como a camada não aparece no nome da pasta, quem garante a separação é esta tabela.
Ela pode ser verificada automaticamente com `import-linter` (contratos `layers` e
`forbidden`): um `import urllib` dentro de `app/migrations_rules/` passa a quebrar o
teste.

O motivo da regra: as regras de migração (o que copiar, como comparar, como traduzir
ids) são a parte mais valiosa e mais estável. O GLPI muda de versão, a leitura pode
passar a vir de um dump SQL e a interface pode deixar de ser CLI. Nenhuma dessas
mudanças deve obrigar a reescrever as regras.

### Como decidir a camada de um código

| Pergunta | Se a resposta for sim |
|---|---|
| Muda se a CLI virar outra interface (Makefile, agendador, API)? | Comandos |
| É a ordem dos passos de um caso de uso (ler, comparar, gravar, ligar)? | Migrações |
| A regra vale venha o dado de onde vier? | Regras de migração |
| Muda se a leitura passar da API para o dump SQL, ou do GLPI 11 para o 12? | Infraestrutura |

### Por que os nomes

- **Cada pasta tem o nome do que faz.** `commands` recebe ordens do operador,
  `migrations` executa as migrações, `migrations_rules` decide como copiar, `glpi`
  conversa com a API, `armazenamento` guarda o estado e `config` lê o ambiente.
- **A camada 4 tem três pastas** porque elas mudam por motivos diferentes: a versão do
  GLPI, o lugar onde o estado é guardado e o ambiente.
- **Os arquivos de cada recurso usam o nome do itemtype do GLPI** em snake_case, igual
  em todas as camadas: `ticket.py` existe em `commands/`, `migrations/`,
  `migrations_rules/resources/` e `glpi/leitura/`. É o mesmo nome usado em
  `--itemtype` e na URL da API, e basta procurar `ticket.py` para achar tudo sobre
  tickets.

### Estado atual por camada

| Camada | O que já existe |
|---|---|
| 1 · Comandos | `app/commands/__main__.py`, vazio |
| 2 · Migrações | Os 5 scripts `migrate_*.py`, que ainda contêm também a parte de comando, as regras e a infraestrutura |
| 3 · Regras de migração | Pastas `models/`, `resources/` e `transformation/`, vazias |
| 4 · Infraestrutura | `app/glpi/glpi_api.py` (cliente + configuração + utilitários); `app/glpi/leitura/`, `app/armazenamento/` e `app/config/` vazias |

Hoje os scripts rodam com `python3 -m app.migrations.<script>`, a partir da raiz do
repositório.

---

## 1. Comandos (`app/commands/`)

### O que faz

- Recebe o comando do operador (`entity`, `generica`, `projetos`, `rule`, `ticket`,
  `inspecao`) e seus argumentos.
- Valida a entrada (por exemplo: `--limit >= 1`, `--start >= 0`).
- Converte os argumentos em um objeto `Opcoes` e chama a migração certa.
- Recebe o resultado da migração e o mostra no terminal: linhas `CREATE`, `UPDATE`,
  `SKIP`, `LINK`, `AVISO`, `ERROR` e o resumo.
- Converte erros em código de saída do processo.
- Monta a aplicação no `montagem.py`: lê a configuração, cria o cliente GLPI, os
  leitores, o gravador e o de-para, e entrega tudo às migrações.

### O que contém

| Módulo | Papel |
|---|---|
| `__main__.py` | Ponto de entrada único: `python3 -m app.commands <subcomando>` |
| `entity.py`, `generica.py`, `projetos.py`, `rule.py`, `ticket.py`, `inspecao.py` | Parser e handler de cada subcomando |
| `argumentos.py` | Conversões de argumento (CSV de campos etc.) |
| `saida.py` | Toda a saída no terminal |
| `montagem.py` | Composição: o único lugar que conhece a infraestrutura |

### O que não pode fazer

- Regra de migração: decidir o que copiar, comparar ou traduzir.
- Falar diretamente com o GLPI.
- Guardar estado.

### Por que existe

Hoje há 5 `main()` e 5 `build_parser()` quase iguais, e 94 `print()` espalhados no
meio da regra. Juntar a entrada e a saída num lugar só permite:

- trocar ou acrescentar interfaces (alvos no Makefile, agendador, uma API futura) sem
  tocar na regra;
- padronizar a saída, o que serve de base para relatórios e logs estruturados;
- substituir os dois scripts de regras por um único comando `rule --subtipo`.

---

## 2. Migrações (`app/migrations/`)

### O que faz

Cada módulo é um **caso de uso**: a migração de um recurso do início ao fim. Ele
conhece a ordem dos passos, mas não os detalhes de nenhum deles.

1. Pede ao leitor os itens da origem e do destino.
2. Usa as regras para limpar o payload, traduzir ids, achar o item correspondente no
   destino e comparar.
3. Decide a ação de cada item: criar, atualizar, pular ou ligar.
4. Em modo execução, pede ao gravador que grave; em dry-run, só registra.
5. Atualiza o de-para.
6. Devolve um `Resultado` (operações + resumo) para os comandos mostrarem.

### O que contém

| Módulo | Caso de uso |
|---|---|
| `opcoes.py` | `Opcoes`: modo (dry-run ou execução), `update_existing`, tamanho de lote, campos... |
| `inspecao.py` | Lista e resume os itens de um itemtype, na origem e/ou no destino |
| `generica.py` | Migra qualquer itemtype simples (`SLA`, `Project`...), com a 2ª passada de autorreferência |
| `entity.py` | Migra `Entity` respeitando a hierarquia |
| `project_task.py` | Migra `ProjectTask` usando o de-para de projetos |
| `project_task_link.py` | Migra `ProjectTaskLink` usando o de-para de tarefas |
| `fluxo_projetos.py` | Encadeia de forma explícita `generica` (Project) → `project_task` → `project_task_link` |
| `rule.py` | Migra `Rule` + `RuleCriteria` + `RuleAction` de um subtipo |
| `ticket.py` | Migra `Ticket` + atores, em lotes |

Enquanto a extração não termina, os cinco `migrate_*.py` continuam nesta pasta.

Esboço de uma migração:

```python
class MigrarGenerica:
    def __init__(self, origem: LeitorGLPI, destino: GravadorGLPI, depara: RepositorioDePara):
        ...

    def executar(self, opcoes: Opcoes) -> Resultado:
        ...
```

### O que não pode fazer

- Importar `argparse`, receber `argparse.Namespace` ou chamar `print`.
- Importar `GLPIClient`, `urllib` ou ler `os.environ`.
- Conter regra de transformação. Se uma decisão vale para qualquer origem de dados,
  ela pertence à camada 3.

### Por que existe

Hoje o caso de uso está misturado com todo o resto dentro de cada `migrate()`. Além
disso, a cadeia projetos → tarefas → vínculos fica escondida atrás das flags
`--with-tasks` e `--with-links` (`migrate_service_levels.py:217` e `:357`). Separar os
casos de uso:

- torna a ordem de cada migração visível e testável;
- permite reaproveitar `generica.py` para qualquer itemtype simples novo;
- dá um lugar natural para os componentes futuros: planner (ordem entre itemtypes),
  checkpoint (retomar uma execução) e verificação (conferir origem × destino).

---

## 3. Regras de migração (`app/migrations_rules/`)

### O que faz

Guarda o conhecimento de migração que não depende de onde os dados vêm:

- **Payload:** quais campos copiar, quais excluir e que só valores escalares entram.
- **Tradução de ids:** converter `users_id`, `groups_id`, `slas_id`... da origem para
  o destino usando o de-para, incluindo os aliases (`users_id_recipient` usa o de-para
  de `users_id`).
- **Correspondência:** como saber se um item já existe no destino (por campos-chave,
  por pai + nome, por uuid, por nome, por tupla, por de-para).
- **Diferenças:** quais campos mudaram entre a origem e o destino.
- **Hierarquia:** ordenar entidades por nível e decidir quais `projects_id` e
  `projecttasks_id` ligar na segunda passada.
- **Regras de cada recurso:** uuid estável das tarefas, tipos e limites válidos de
  vínculo, tipos de ator de ticket, subtipos de regra.
- **Modelos:** o de-para (id na origem → id no destino, com id provisório no dry-run)
  e o resultado (operações + contadores).
- **Contratos:** as interfaces que as migrações precisam da infraestrutura.

### O que contém

| Módulo | Conteúdo |
|---|---|
| `contratos.py` | `LeitorGLPI`, `GravadorGLPI`, `RepositorioDePara`, `CacheOrigem` |
| `models/depara.py` | Modelo do de-para e o id provisório (hoje `-1` num script e `-source_id` em outro) |
| `models/resultado.py` | Operações (`CREATE`, `UPDATE`, `SKIP`, `LINK`, `AVISO`, `ERROR`) e contadores |
| `transformation/payload.py` | `sanitize_payload` (uma só, no lugar das 5 cópias), `is_scalar`, campos excluídos padrão |
| `transformation/traducao_ids.py` | `FieldMapper`: tradução de ids pelo de-para, registrando os ids sem tradução |
| `transformation/correspondencia.py` | `build_key` e as estratégias de busca do item no destino |
| `transformation/diferencas.py` | `compute_changes` (uma só, no lugar das 3 cópias) |
| `transformation/hierarquia.py` | Ordem por nível e segunda passada de pai e autorreferência |
| `transformation/conversao.py` | `as_int` |
| `transformation/rotulo.py` | Rótulo legível de um item (`label`, `entity_label`) |
| `resources/entity.py` | Campos de `Entity`, `sort_entities`, regra de detecção da raiz |
| `resources/sla.py` | Campos e chave padrão de `SLA` |
| `resources/project.py` | Autorreferências de `Project` |
| `resources/project_task.py` | uuid5 estável de `ProjectTask` |
| `resources/project_task_link.py` | Tipos e limites válidos e payload de `ProjectTaskLink` |
| `resources/rule.py` | Campos de `Rule`/`RuleCriteria`/`RuleAction`, subtipos válidos, filtro por subtipo |
| `resources/ticket.py` | Campos excluídos, `MAP_ALIASES`, tipos de ator, montagem do `_actors` |

Esboço dos contratos:

```python
class LeitorGLPI(Protocol):
    def listar(self, itemtype: str, incluir_lixeira: bool = False) -> list[dict]: ...
    def ler(self, itemtype: str, item_id: int) -> dict | None: ...
    def listar_subitens(self, itemtype: str, item_id: int, subitemtype: str) -> list[dict]: ...

class GravadorGLPI(Protocol):
    def criar(self, itemtype: str, payload: dict) -> int: ...
    def atualizar(self, itemtype: str, item_id: int, payload: dict) -> None: ...

class RepositorioDePara(Protocol):
    def carregar(self, itemtype: str) -> dict[int, int]: ...
    def salvar(self, itemtype: str, depara: dict[int, int]) -> None: ...
```

### O que não pode fazer

- Importar `urllib`, `argparse` ou `os`, ler arquivos ou chamar `print`.
- Conhecer nomes de endpoint, flags da API ou bits de direito do GLPI.
- Depender de qualquer outra camada.

### Por que existe

É a parte que mais se repete hoje e a que mais vale proteger. Centralizar as regras:

- elimina a duplicação: a versão unificada de `sanitize_payload` serve entidades,
  registros, regras e tickets;
- faz o `FieldMapper`, que hoje só os tickets usam, traduzir ids em todos os módulos;
- permite testar todas as regras sem rede e sem GLPI, com payloads de exemplo;
- garante que trocar a versão do GLPI ou a forma de leitura não altere as regras.

---

## 4. Infraestrutura (`app/glpi/`, `app/armazenamento/`, `app/config/`)

### O que faz

Implementa os contratos da camada 3 e cuida de tudo que é externo:

- **Cliente GLPI:** sessão (`initSession`/`killSession`), tokens, paginação por
  `Content-Range`, requisições, erros HTTP e de conexão.
- **Particularidades da API do GLPI:**
  - `ProjectTask` só pode ser lida por id (varredura);
  - flags de criação (`_disablenotif`, `_skip_rules`, `_skip_auto_assign`);
  - bit de direito "Ver todos" em chamados (1024);
  - nomes dos subitens de ator (`Ticket_User`, `Group_Ticket`).
- **Leitura de cada recurso:** ativos + lixeira, regra + critérios + ações, tickets
  ordenados em lote, atores do ticket.
- **Armazenamento local em `dados/`:** o de-para persistido e o cache da origem.
- **Configuração:** leitura do `.env` da raiz, das variáveis `SOURCE_*`/`TARGET_*` e
  dos mapas JSON.

### O que contém

| Módulo | Conteúdo |
|---|---|
| `app/config/ambiente.py` | `load_env_file`, `parse_json_env`, `get_env_int` |
| `app/config/conexoes.py` | `GLPIConfig`, `get_config` |
| `app/glpi/cliente.py` | `GLPIClient`, `normalize_base_url`, erros próprios (`ErroGLPI` com status HTTP) |
| `app/glpi/particularidades.py` | `CREATE_FLAGS`, `UPDATE_FLAGS`, `TICKET_READALL` |
| `app/glpi/varredura.py` | `sweep_by_id`, recebendo `max_id`, `stop_after` e `pause` (não `args`) |
| `app/glpi/gravacao.py` | Implementa `GravadorGLPI` (criar e atualizar) |
| `app/glpi/leitura/generica.py` | `list_all_items` (ativos + lixeira, sem duplicar ids) |
| `app/glpi/leitura/project_task.py` | Leitura de `ProjectTask` por varredura |
| `app/glpi/leitura/rule.py` | `fetch_rule_bundle`, listagem por subtipo |
| `app/glpi/leitura/ticket.py` | `fetch_tickets`, leitura dos atores (`ACTOR_SOURCES`) |
| `app/armazenamento/depara_json.py` | `load_depara`, `save_depara` (escrita atômica via `.tmp`), em `dados/` |
| `app/armazenamento/cache_origem.py` | Cache da varredura da origem, em `dados/` |

Hoje tudo isso está no `app/glpi/glpi_api.py` e dentro dos scripts. O `glpi_api.py`
vai ser dividido: o cliente vai para `cliente.py`; a configuração, para `app/config/`;
`is_scalar`, para `transformation/payload.py`; e `parse_csv`, para
`app/commands/argumentos.py`.

### O que não pode fazer

- Decidir o que migrar ou como comparar; isso é da camada 3.
- Encerrar o programa. Hoje o `glpi_api.py` lança `SystemExit` em 11 pontos; a
  infraestrutura deve lançar seus próprios erros e deixar a decisão para cima.
- Receber `argparse.Namespace`.

### Por que existe

É a camada que absorve as mudanças externas. Se o GLPI subir para a versão 12, se a
leitura de `ProjectTask` passar a vir do dump SQL ou se o de-para sair do JSON para um
banco, só esta camada muda. Ela também isola as particularidades do GLPI que hoje
vivem em comentários no meio da regra (`migrate_service_levels.py:228` e `:377`;
`migrate_tickets.py:15` e `:34`).

---

## Composição (`app/commands/montagem.py`)

O `montagem.py` é o único ponto que conhece as quatro camadas ao mesmo tempo:

```python
def montar_migracao_ticket(config: Config) -> MigrarTicket:
    origem = GLPIClient(config.origem)
    destino = GLPIClient(config.destino)
    return MigrarTicket(
        origem=LeitorTicketAPI(origem),          # app/glpi/leitura/ticket.py
        destino=GravadorAPI(destino),            # app/glpi/gravacao.py
        depara=DeParaJson(config.pasta_dados),   # app/armazenamento/depara_json.py
        tradutor=FieldMapper(config.field_maps), # app/migrations_rules/transformation/traducao_ids.py
    )
```

Trocar uma implementação (um gravador de dry-run, um leitor de dump SQL, um de-para em
SQLite) é mudar uma linha aqui. Nenhuma outra camada percebe a troca.

---

## Fluxo de uma execução

Exemplo: `python3 -m app.commands ticket --limit 50 --execute` (hoje:
`python3 -m app.migrations.migrate_tickets --limit 50 --depara-file dados/tickets_depara.json --execute`).

```
COMANDOS         app/commands/ticket.py  valida args → Opcoes(limit=50, executar=True)
                     │
                     ▼
MIGRAÇÕES        MigrarTicket.executar(opcoes)
                     │  1. depara = RepositorioDePara.carregar("Ticket")
                     │  2. tickets = LeitorGLPI (lote de 50, ordem por id)
                     │  3. para cada ticket:
                     ▼
REGRAS               payload = sanitize_payload(...) + FieldMapper.map(...)
                     ja_migrado = id no depara?
                     mudancas = compute_changes(...)
                     atores = montar_atores(...)
                     │
                     ▼
MIGRAÇÕES            decide CREATE / UPDATE / SKIP
                     │  4. GravadorGLPI.criar(...) → novo id
                     │  5. RepositorioDePara.salvar(...)
                     ▼
INFRAESTRUTURA       GLPIClient POST /Ticket  ·  dados/tickets_depara.json (.tmp → replace)
                     │
                     ▼
COMANDOS         app/commands/saida.py imprime operações, resumo e ids sem de-para
```

---

## Tratamento de erros

| Camada | Responsabilidade |
|---|---|
| Infraestrutura | Lança `ErroGLPI(status, itemtype, detalhe)` e `ErroConexao`; nunca `SystemExit` |
| Regras de migração | Lança erros de regra (ex.: vínculo com `type` inválido) ou devolve `AVISO` no resultado |
| Migrações | Decide se o erro de um item vira `ERROR` e a execução continua, ou se interrompe o lote |
| Comandos | Mostra a mensagem e define o código de saída do processo |

Com isso, `try_get_item` passa a capturar `ErroGLPI` e verificar `status in (403, 404)`,
em vez de inspecionar `exc.__cause__`.

## Configuração

- Fica num único `.env`, na raiz do repositório (`cp .env.example .env`). O bloco 1 é
  da migração; o bloco 2, da stack de `container/`.
- No alvo, é lida uma única vez, no `montagem.py`, por `app/config/`, e chega pronta às
  outras camadas: credenciais, mapas de campos e raiz de entidade.
- Nenhum módulo fora de `app/config/` lê `os.environ`.
- Hoje cada script carrega o `.env` da pasta onde é executado; o `--env-file` tem
  `.env` como padrão em todos eles.

## Estado local (`dados/`)

- O de-para, os caches da origem e os relatórios das execuções ficam em `dados/`, só
  na máquina de quem executa. A pasta está no `.gitignore`.
- No alvo, `app/armazenamento/` grava em `dados/` por padrão. Hoje os padrões
  (`tickets_depara.json`, `tarefas_origem.json`) apontam para a pasta de execução; é
  preciso passar `--depara-file dados/...` e `--task-cache dados/...` (ver apêndice B).

## Testes por camada

Os testes ficam em `tests/`, espelhando o pacote: `tests/commands/`,
`tests/migrations/`, `tests/migrations_rules/`, `tests/glpi/`, `tests/armazenamento/`.

| Camada | Como testar |
|---|---|
| Regras de migração | Testes unitários puros, sem rede, com payloads de exemplo |
| Migrações | Contratos falsos em memória: conferem a ordem dos passos, o dry-run e os contadores |
| Infraestrutura | GLPI falso ou respostas gravadas; nunca contra o GLPI de produção |
| Comandos | Parsing de argumentos e formato da saída |

---

## Estrutura de pastas (alvo)

Os arquivos marcados com `*` já existem; os demais vão sendo criados na extração.

```
GLPI/
├── app/
│   ├── commands/                      camada 1
│   │   ├── __main__.py *
│   │   ├── entity.py  generica.py  projetos.py  rule.py  ticket.py  inspecao.py
│   │   ├── argumentos.py
│   │   ├── saida.py
│   │   └── montagem.py
│   ├── migrations/                    camada 2
│   │   ├── migrate_*.py *             (até a extração terminar)
│   │   ├── opcoes.py  inspecao.py  generica.py  entity.py
│   │   ├── project_task.py  project_task_link.py  fluxo_projetos.py
│   │   └── rule.py  ticket.py
│   ├── migrations_rules/              camada 3
│   │   ├── contratos.py
│   │   ├── models/                    depara.py  resultado.py
│   │   ├── transformation/            payload.py  traducao_ids.py  correspondencia.py
│   │   │                              diferencas.py  hierarquia.py  conversao.py  rotulo.py
│   │   └── resources/                 entity.py  sla.py  project.py  project_task.py
│   │                                  project_task_link.py  rule.py  ticket.py
│   ├── glpi/                          camada 4
│   │   ├── glpi_api.py *              (até ser dividido)
│   │   ├── cliente.py  particularidades.py  varredura.py  gravacao.py
│   │   └── leitura/                   generica.py  project_task.py  rule.py  ticket.py
│   ├── armazenamento/                 camada 4 · depara_json.py  cache_origem.py
│   └── config/                        camada 4 · ambiente.py  conexoes.py
├── container/ *                       ambiente opcional de um GLPI destino (fora das camadas)
├── dados/ *                           estado local, fora do Git
└── tests/ *                           espelha app/
```

## Como a arquitetura cresce

| Necessidade | O que muda |
|---|---|
| Itemtype simples novo (OLA, Calendar, ITILCategory) | Um `migrations_rules/resources/<itemtype>.py` com campos e chave; reaproveita `migrations/generica.py` e ganha um subcomando |
| Itemtype com filhos (ITILFollowup, TicketTask, Document_Item) | `resources/` + `migrations/<itemtype>.py` + `glpi/leitura/<itemtype>.py` |
| Nova versão do GLPI, ou leitura pelo dump SQL | Só `app/glpi/` |
| Rodar por Makefile, agendador ou API | Só `app/commands/` |
| De-para em banco em vez de JSON | Só `app/armazenamento/` (o contrato `RepositorioDePara` não muda) |
| Ordem automática entre itemtypes, retomada, conferência pós-migração | Novos casos de uso em `app/migrations/` (planner, checkpoint, verificação); o jornal de operações entra em `app/armazenamento/`, com seu contrato em `contratos.py` |

---

## Apêndice A: de onde vem cada parte do código atual

### `app/glpi/glpi_api.py`

| Símbolo | Linha | Camada | Destino |
|---|---|---|---|
| `load_env_file`, `parse_json_env` | 11, 30 | Infraestrutura | `app/config/ambiente.py` |
| `parse_csv` | 24 | Comandos | `app/commands/argumentos.py` |
| `normalize_base_url` | 43 | Infraestrutura | `app/glpi/cliente.py` |
| `is_scalar` | 50 | Regras de migração | `transformation/payload.py` |
| `GLPIConfig`, `get_config` | 55, 237 | Infraestrutura | `app/config/conexoes.py` |
| `GLPIClient` | 62–234 | Infraestrutura | `app/glpi/cliente.py` |

### `app/migrations/migrate_entities.py`

| Símbolo | Linha | Camada | Destino |
|---|---|---|---|
| `DEFAULT_ITEMTYPE`, `DEFAULT_FIELDS`, `EXCLUDED_FIELDS` | 16–31 | Regras de migração | `resources/entity.py` |
| `as_int` | 34 | Regras de migração | `transformation/conversao.py` |
| `entity_label` | 43 | Regras de migração | `transformation/rotulo.py` |
| `sanitize_payload` | 47 | Regras de migração | `transformation/payload.py` (o pai vira parâmetro) |
| `compute_changes` | 63 | Regras de migração | `transformation/diferencas.py` |
| `get_env_int` | 73 | Infraestrutura | `app/config/ambiente.py` |
| `detect_target_root_id` | 78 | Regras + Infraestrutura | A regra vai para `resources/entity.py`; a leitura do `.env` (linha 79) vai para a config |
| `inspect_side` | 93 | Migrações + Comandos | `migrations/inspecao.py` + `commands/saida.py` |
| `sort_entities` | 108 | Regras de migração | `resources/entity.py` |
| `migrate` | 118 | Migrações | `migrations/entity.py`; a busca por pai + nome (linha 134) vai para `transformation/correspondencia.py`; a resolução do pai (linhas 169–176), para `transformation/hierarquia.py` |
| `build_parser`, `main` | 220, 258 | Comandos | `commands/entity.py` |

### `app/migrations/migrate_service_levels.py`

| Símbolo | Linha | Camada | Destino |
|---|---|---|---|
| `DEFAULT_ITEMTYPE`, `DEFAULT_FIELDS` | 19–30 | Regras de migração | `resources/sla.py` |
| `DEFAULT_MATCH_FIELDS`, `ALL_FIELDS`, `EXCLUDED_FIELDS` | 32–42 | Regras de migração | `transformation/payload.py`, `transformation/correspondencia.py` |
| `SELF_REFERENCE_FIELDS` | 44 | Regras de migração | `resources/project.py` |
| `PENDENTE` | 48 | Regras de migração | `models/depara.py` |
| `sanitize_payload` | 50 | Regras de migração | `transformation/payload.py` (versão-base da unificação) |
| `build_key` | 70 | Regras de migração | `transformation/correspondencia.py` |
| `compute_changes` | 73 | Regras de migração | `transformation/diferencas.py` |
| `inspect_side` | 87 | Migrações + Comandos | `migrations/inspecao.py` + `commands/saida.py` |
| `list_all_items` | 101 | Infraestrutura | `glpi/leitura/generica.py` |
| `migrate`, 1ª passada | 145–183 | Migrações | `migrations/generica.py` |
| `migrate`, 2ª passada | 186–211 | Regras + Migrações | Decidir os links vai para `transformation/hierarquia.py`; gravar fica em `migrations/generica.py` |
| `sweep_by_id` | 221 | Infraestrutura | `glpi/varredura.py` |
| `sweep_tasks` | 254 | Infraestrutura | `glpi/leitura/project_task.py` + `armazenamento/cache_origem.py` |
| `migrate_tasks` | 269 | Migrações | `migrations/project_task.py`; o uuid5 (linha 293) vai para `resources/project_task.py`; a busca por uuid (linha 278), para `transformation/correspondencia.py` |
| `LINK_TYPES`, `SMALLINT` | 360–361 | Regras de migração | `resources/project_task_link.py` |
| `migrate_task_links` | 363 | Migrações | `migrations/project_task_link.py`; a validação (linha 395) e o payload (linha 412) vão para `resources/project_task_link.py` |
| `build_parser`, `main` | 437, 498 | Comandos | `commands/generica.py`, `commands/projetos.py` |

### `app/migrations/migrate_mail_receiver_rules.py` e `migrate_ticket_business_rules.py`

| Símbolo | Linha | Camada | Destino |
|---|---|---|---|
| Constantes de itemtype, campos e exclusões | 15–52 | Regras de migração | `resources/rule.py` |
| `RULE_SUBTYPE` | 16 | Regras de migração | `resources/rule.py` (lista de subtipos válidos) |
| `label` | 55 | Regras de migração | `transformation/rotulo.py` |
| `sanitize_payload` | 59 | Regras de migração | `transformation/payload.py` |
| `fetch_rule_bundle`, `list_*_rules` | 78, 94 | Infraestrutura | `glpi/leitura/rule.py` |
| `is_mail_receiver_rule` / `is_ticket_business_rule` | 89 | Regras de migração | `resources/rule.py` (uma função só) |
| `inspect_side` | 99 | Migrações + Comandos | `migrations/inspecao.py` + `commands/saida.py` |
| `migrate` | 114 | Migrações | `migrations/rule.py` |
| `build_parser`, `main` | 193, 222 | Comandos | `commands/rule.py` (`--subtipo`) |

### `app/migrations/migrate_tickets.py`

| Símbolo | Linha | Camada | Destino |
|---|---|---|---|
| `DEFAULT_LIMIT` | 14 | Comandos | `commands/ticket.py` |
| `TICKET_READALL`, `CREATE_FLAGS`, `UPDATE_FLAGS` | 15, 34–35 | Infraestrutura | `glpi/particularidades.py` |
| `EXCLUDED_FIELDS`, `MAP_ALIASES`, `ACTOR_TYPES` | 16–28 | Regras de migração | `resources/ticket.py` |
| `ACTOR_SOURCES` | 29 | Infraestrutura | `glpi/leitura/ticket.py` |
| `FieldMapper` | 37 | Regras de migração | `transformation/traducao_ids.py` |
| `load_depara`, `save_depara` | 53, 59 | Infraestrutura | `armazenamento/depara_json.py` |
| `fetch_tickets` | 65 | Infraestrutura | `glpi/leitura/ticket.py` |
| `fetch_actors` | 92 | Infraestrutura + Regras | A leitura vai para `glpi/leitura/ticket.py`; a montagem do `_actors`, para `resources/ticket.py` |
| `migrate` | 111 | Migrações | `migrations/ticket.py` |
| `build_parser`, `main` (+ validação da linha 224) | 185, 222 | Comandos | `commands/ticket.py` |

---

## Apêndice B: pontos que hoje violam as camadas

Estes pontos precisam ser corrigidos durante a extração:

1. **`argparse.Namespace` desce até a infraestrutura.** Acontece em todos os
   `migrate(args)` e em `sweep_by_id(args)`, `sweep_tasks(args)` e
   `migrate_tasks(args)` (`migrate_service_levels.py:221`, `:254`, `:269`). Usar
   `Opcoes` nas migrações e parâmetros simples na infraestrutura.
2. **Há `print` dentro da regra** (94 ao todo). Devolver `Resultado` e imprimir só em
   `commands/saida.py`.
3. **A infraestrutura encerra o programa:** `SystemExit` em 11 pontos do
   `glpi_api.py`, e `try_get_item` lê `exc.__cause__` (linha 140). Usar erros
   próprios.
4. **O `.env` é lido no meio da regra:** `parse_json_env` dentro dos `migrate`
   (`migrate_service_levels.py:116`, `migrate_tickets.py:112`, regras `:115–116`) e
   `get_env_int` em `detect_target_root_id` (`migrate_entities.py:79`). Ler no
   `montagem.py`.
5. **A migração chama métodos privados do cliente** em `migrate_tickets.py:81`, `:85`
   e `:121`. Expor métodos públicos no cliente ou no leitor.
6. **Há gravação em arquivo dentro do caso de uso:** `save_depara` em `migrate`
   (`migrate_tickets.py:169`) e o cache em `sweep_tasks`
   (`migrate_service_levels.py:257–266`). Mover para `app/armazenamento/`.
7. **Existe uma cadeia escondida por flags:** `migrate` → `migrate_tasks` →
   `migrate_task_links` (`migrate_service_levels.py:217` e `:357`). Torná-la explícita
   em `migrations/fluxo_projetos.py`.
8. **Os dois scripts de regras são o mesmo arquivo.** Fundir em um módulo com
   `--subtipo`.
9. **Os caminhos padrão de dados apontam para a pasta de execução:** `--depara-file`
   com padrão `tickets_depara.json` (`migrate_tickets.py:215`) e `--task-cache` com
   padrão `tarefas_origem.json` (`migrate_service_levels.py:489`). Sem as flags, os
   arquivos vão para a raiz do repositório, e o de-para de tickets não é encontrado
   (`load_depara` devolve vazio sem avisar, linhas 54–55), o que duplica tickets numa
   execução com `--execute`. O padrão deve ser `dados/`, definido em
   `app/armazenamento/`.

## Apêndice C: outros problemas conhecidos (fora da questão das camadas)

- `--recreate-existing` nas regras cria uma segunda regra com o mesmo nome em vez de
  substituir a existente (`migrate_mail_receiver_rules.py:137` e `:169`).
- "Resumo tarefas" é impresso duas vezes (`migrate_service_levels.py:348–355`).
- O `urlopen` não tem timeout (`glpi_api.py:223`) e não há nova tentativa em caso de
  falha de rede.
- Os ids provisórios do dry-run são diferentes entre os scripts: `-1`
  (`migrate_service_levels.py:48`) e `-source_id` (`migrate_entities.py:211`).
