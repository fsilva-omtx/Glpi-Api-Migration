# Operação da stack de container/ (GLPI 11 destino: MariaDB + GLPI + nginx).
# Rode nesta pasta (cd container && make up) ou da raiz (make -C container up).
# As variáveis vêm do backend/.env do projeto.

ENV_FILE := ../backend/.env
ifneq (,$(wildcard $(ENV_FILE)))
include $(ENV_FILE)
export
endif

SHELL := /bin/bash
COMPOSE := docker compose --env-file $(ENV_FILE)
PROJECT_NAME := glpi
DB_CONTAINER := glpi_mysql
DB_NAME := $(or $(GLPI_DB_NAME),glpi)

# A senha vai por variável de ambiente (MYSQL_PWD), não na linha de comando.
DB_EXEC := MYSQL_PWD="$$MYSQL_ROOT_PASSWORD" docker exec -e MYSQL_PWD
BACKUP_DIR := backups
TIMESTAMP := $(shell date +%Y%m%d_%H%M%S)
BACKUP_PATH := $(BACKUP_DIR)/$(TIMESTAMP)
BACKUP_FILE := $(BACKUP_PATH)/database.sql
PROJECT_ARCHIVE := $(BACKUP_PATH)/project_files.tar.gz

# O .env (tokens e senhas) nunca entra no backup: cada máquina tem o seu.
PROJECT_FILES := backend/.env.example container/Makefile container/docker-compose.yml container/docker-swarm.yml container/nginx/default.conf
GLPI_DATA_VOLUME := $(PROJECT_NAME)_glpi_data
GLPI_PLUGINS_VOLUME := $(PROJECT_NAME)_glpi_plugins
GLPI_MARKETPLACE_VOLUME := $(PROJECT_NAME)_glpi_marketplace
GLPI_DATA_ARCHIVE := $(BACKUP_PATH)/glpi_data.tar.gz
GLPI_PLUGINS_ARCHIVE := $(BACKUP_PATH)/glpi_plugins.tar.gz
GLPI_MARKETPLACE_ARCHIVE := $(BACKUP_PATH)/glpi_marketplace.tar.gz
VOLUME_BACKUP_IMAGE := alpine:3.20
EXPORT_FILE := glpi_clean.sql
BACKUP_SOURCE ?=
STACK_NAME ?= $(PROJECT_NAME)
SWARM_FILE := docker-swarm.yml
DUMP_DIR ?= backups/migration

.PHONY: help check-env build up down restart ps logs logs-db logs-glpi logs-nginx backup restore restore-dump swarm-up export-db clean-db rm-images rm-volumes prune edit-nginx-conf

help:
	@echo "Stack do GLPI destino (rode nesta pasta ou com make -C container <alvo>):"
	@echo "  make build       - baixa/atualiza as imagens"
	@echo "  make up          - sobe os containers em background"
	@echo "  make down        - derruba os containers"
	@echo "  make restart     - reinicia os containers"
	@echo "  make ps          - mostra status dos containers"
	@echo "  make logs        - mostra logs de todos os servicos"
	@echo "  make logs-db     - mostra logs do MariaDB"
	@echo "  make logs-glpi   - mostra logs do GLPI"
	@echo "  make logs-nginx  - mostra logs do nginx"
	@echo "  make edit-nginx-conf - edita o nginx/default.conf"
	@echo "  make backup      - dump do banco + arquivos do projeto + volumes"
	@echo "  make restore BACKUP_SOURCE=backups/<timestamp> - restaura banco, volumes e arquivos do projeto"
	@echo "  make swarm-up    - deploy da stack no Docker Swarm usando $(SWARM_FILE)"
	@echo "  make export-db   - exporta o banco completo para $(EXPORT_FILE)"
	@echo "  make clean-db    - APAGA tickets, followups, logs, eventos e mailqueue"
	@echo "  make rm-images   - remove as imagens usadas pelo compose"
	@echo "  make rm-volumes  - APAGA containers e volumes (o GLPI volta vazio)"
	@echo "  make prune       - limpeza de imagens dangling"
	@echo ""
	@echo "Atualizacao por dump (bare-metal -> Docker), nao e a migracao por API do backend/app/:"
	@echo "  make restore-dump DUMP_DIR=backups/migration - APAGA o banco do container e importa o dump"

check-env:
	@test -f "$(ENV_FILE)" || { echo "Arquivo $(ENV_FILE) nao encontrado. Na raiz do projeto: cp backend/.env.example backend/.env"; exit 1; }
	@test -n "$$MYSQL_ROOT_PASSWORD" || { echo "Preencha MYSQL_ROOT_PASSWORD no backend/.env"; exit 1; }
	@test -n "$$GLPI_DB_PASSWORD" || { echo "Preencha GLPI_DB_PASSWORD no backend/.env"; exit 1; }

build: check-env
	@mkdir -p $(BACKUP_DIR)
	$(COMPOSE) pull

up: check-env
	@mkdir -p $(BACKUP_DIR)
	$(COMPOSE) up -d

down: check-env
	$(COMPOSE) down

restart: check-env
	$(COMPOSE) restart

ps: check-env
	$(COMPOSE) ps

logs: check-env
	$(COMPOSE) logs -f --tail=200

logs-db: check-env
	$(COMPOSE) logs -f --tail=200 db

logs-glpi: check-env
	$(COMPOSE) logs -f --tail=200 glpi

logs-nginx: check-env
	$(COMPOSE) logs -f --tail=200 nginx

edit-nginx-conf:
	$${EDITOR:-vi} nginx/default.conf

backup: check-env
	@mkdir -p $(BACKUP_PATH)
	@echo "Gerando backup em $(BACKUP_FILE)"
	$(DB_EXEC) $(DB_CONTAINER) mysqldump -u root $(DB_NAME) > $(BACKUP_FILE)
	@echo "Compactando arquivos do projeto em $(PROJECT_ARCHIVE)"
	tar -czf $(PROJECT_ARCHIVE) -C .. $(PROJECT_FILES)
	@echo "Compactando volume $(GLPI_DATA_VOLUME) em $(GLPI_DATA_ARCHIVE)"
	docker run --rm -v $(GLPI_DATA_VOLUME):/source:ro -v $(CURDIR)/$(BACKUP_PATH):/backup $(VOLUME_BACKUP_IMAGE) sh -c "tar -czf /backup/glpi_data.tar.gz -C /source ."
	@echo "Compactando volume $(GLPI_PLUGINS_VOLUME) em $(GLPI_PLUGINS_ARCHIVE)"
	docker run --rm -v $(GLPI_PLUGINS_VOLUME):/source:ro -v $(CURDIR)/$(BACKUP_PATH):/backup $(VOLUME_BACKUP_IMAGE) sh -c "tar -czf /backup/glpi_plugins.tar.gz -C /source ."
	@echo "Compactando volume $(GLPI_MARKETPLACE_VOLUME) em $(GLPI_MARKETPLACE_ARCHIVE)"
	docker run --rm -v $(GLPI_MARKETPLACE_VOLUME):/source:ro -v $(CURDIR)/$(BACKUP_PATH):/backup $(VOLUME_BACKUP_IMAGE) sh -c "tar -czf /backup/glpi_marketplace.tar.gz -C /source ."
	@echo "Backup concluido em $(BACKUP_PATH) (contem o banco inteiro: mantenha so nesta maquina)"

restore: check-env
	@test -n "$(BACKUP_SOURCE)" || (echo "Defina BACKUP_SOURCE=backups/<timestamp>" && exit 1)
	@test -f "$(BACKUP_SOURCE)/database.sql" || (echo "Arquivo ausente: $(BACKUP_SOURCE)/database.sql" && exit 1)
	@test -f "$(BACKUP_SOURCE)/project_files.tar.gz" || (echo "Arquivo ausente: $(BACKUP_SOURCE)/project_files.tar.gz" && exit 1)
	@test -f "$(BACKUP_SOURCE)/glpi_data.tar.gz" || (echo "Arquivo ausente: $(BACKUP_SOURCE)/glpi_data.tar.gz" && exit 1)
	@test -f "$(BACKUP_SOURCE)/glpi_plugins.tar.gz" || (echo "Arquivo ausente: $(BACKUP_SOURCE)/glpi_plugins.tar.gz" && exit 1)
	@test -f "$(BACKUP_SOURCE)/glpi_marketplace.tar.gz" || (echo "Arquivo ausente: $(BACKUP_SOURCE)/glpi_marketplace.tar.gz" && exit 1)
	@echo "Parando ambiente atual"
	$(COMPOSE) down
	@echo "Restaurando arquivos do projeto"
	tar -xzf $(BACKUP_SOURCE)/project_files.tar.gz -C ..
	@echo "Criando volumes necessarios"
	docker volume create $(GLPI_DATA_VOLUME)
	docker volume create $(GLPI_PLUGINS_VOLUME)
	docker volume create $(GLPI_MARKETPLACE_VOLUME)
	@echo "Restaurando volume $(GLPI_DATA_VOLUME)"
	docker run --rm -v $(GLPI_DATA_VOLUME):/target -v $(CURDIR)/$(BACKUP_SOURCE):/backup:ro $(VOLUME_BACKUP_IMAGE) sh -c "rm -rf /target/* /target/.[!.]* /target/..?* 2>/dev/null; tar -xzf /backup/glpi_data.tar.gz -C /target"
	@echo "Restaurando volume $(GLPI_PLUGINS_VOLUME)"
	docker run --rm -v $(GLPI_PLUGINS_VOLUME):/target -v $(CURDIR)/$(BACKUP_SOURCE):/backup:ro $(VOLUME_BACKUP_IMAGE) sh -c "rm -rf /target/* /target/.[!.]* /target/..?* 2>/dev/null; tar -xzf /backup/glpi_plugins.tar.gz -C /target"
	@echo "Restaurando volume $(GLPI_MARKETPLACE_VOLUME)"
	docker run --rm -v $(GLPI_MARKETPLACE_VOLUME):/target -v $(CURDIR)/$(BACKUP_SOURCE):/backup:ro $(VOLUME_BACKUP_IMAGE) sh -c "rm -rf /target/* /target/.[!.]* /target/..?* 2>/dev/null; tar -xzf /backup/glpi_marketplace.tar.gz -C /target"
	@echo "Subindo banco para restaurar dump"
	$(COMPOSE) up -d db
	@echo "Aguardando MariaDB ficar pronto"
	until $(DB_EXEC) $(DB_CONTAINER) mysqladmin ping -h 127.0.0.1 -u root --silent; do sleep 2; done
	@echo "Limpando e restaurando banco $(DB_NAME)"
	$(DB_EXEC) -i $(DB_CONTAINER) mysql -u root -e "DROP DATABASE IF EXISTS \`$(DB_NAME)\`; CREATE DATABASE \`$(DB_NAME)\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
	grep -v '^mysqldump:\|^mariadb-dump:' $(BACKUP_SOURCE)/database.sql | $(DB_EXEC) -i $(DB_CONTAINER) mysql -u root $(DB_NAME)
	@echo "Subindo stack completa"
	$(COMPOSE) up -d
	@echo "Restore concluido a partir de $(BACKUP_SOURCE)"

restore-dump: check-env
	@test -f "$(DUMP_DIR)/database.sql" || (echo "Arquivo ausente: $(DUMP_DIR)/database.sql" && exit 1)
	@test -f "$(DUMP_DIR)/glpi_data.tar.gz" || (echo "Arquivo ausente: $(DUMP_DIR)/glpi_data.tar.gz" && exit 1)
	@test -f "$(DUMP_DIR)/glpi_plugins.tar.gz" || (echo "Arquivo ausente: $(DUMP_DIR)/glpi_plugins.tar.gz" && exit 1)
	@echo "Parando ambiente atual"
	$(COMPOSE) down
	@echo "Criando volumes"
	docker volume create $(GLPI_DATA_VOLUME)
	docker volume create $(GLPI_PLUGINS_VOLUME)
	docker volume create $(GLPI_MARKETPLACE_VOLUME)
	@echo "Restaurando volume $(GLPI_DATA_VOLUME)"
	docker run --rm -v $(GLPI_DATA_VOLUME):/target -v $(CURDIR)/$(DUMP_DIR):/backup:ro $(VOLUME_BACKUP_IMAGE) sh -c "rm -rf /target/* /target/.[!.]* /target/..?* 2>/dev/null; tar -xzf /backup/glpi_data.tar.gz -C /target"
	@echo "Restaurando volume $(GLPI_PLUGINS_VOLUME)"
	docker run --rm -v $(GLPI_PLUGINS_VOLUME):/target -v $(CURDIR)/$(DUMP_DIR):/backup:ro $(VOLUME_BACKUP_IMAGE) sh -c "rm -rf /target/* /target/.[!.]* /target/..?* 2>/dev/null; tar -xzf /backup/glpi_plugins.tar.gz -C /target"
	@if [ -f "$(DUMP_DIR)/glpi_marketplace.tar.gz" ]; then \
	        echo "Restaurando volume $(GLPI_MARKETPLACE_VOLUME)"; \
	        docker run --rm -v $(GLPI_MARKETPLACE_VOLUME):/target -v $(CURDIR)/$(DUMP_DIR):/backup:ro $(VOLUME_BACKUP_IMAGE) sh -c "rm -rf /target/* /target/.[!.]* /target/..?* 2>/dev/null; tar -xzf /backup/glpi_marketplace.tar.gz -C /target"; \
	else \
	        echo "Sem marketplace para restaurar, ignorado."; \
	fi
	@echo "Subindo banco"
	$(COMPOSE) up -d db
	@echo "Aguardando MariaDB ficar pronto"
	until $(DB_EXEC) $(DB_CONTAINER) mysqladmin ping -h 127.0.0.1 -u root --silent 2>/dev/null; do sleep 3; done
	@echo "Recriando banco $(DB_NAME)"
	$(DB_EXEC) -i $(DB_CONTAINER) mysql -u root -e "DROP DATABASE IF EXISTS \`$(DB_NAME)\`; CREATE DATABASE \`$(DB_NAME)\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
	@echo "Importando dump"
	grep -v '^mysqldump:\|^mariadb-dump:' $(DUMP_DIR)/database.sql | $(DB_EXEC) -i $(DB_CONTAINER) mysql -u root $(DB_NAME)
	@echo "Subindo stack completa"
	$(COMPOSE) up -d
	@echo "Restauracao do dump concluida. Acompanhe: make logs-glpi"

swarm-up: check-env
	docker stack deploy -c $(SWARM_FILE) $(STACK_NAME)

export-db: check-env
	@echo "Exportando banco para $(EXPORT_FILE)"
	$(DB_EXEC) $(DB_CONTAINER) mysqldump -u root $(DB_NAME) > $(EXPORT_FILE)
	@echo "Export concluido: $(EXPORT_FILE)"

clean-db: check-env
	$(DB_EXEC) -i $(DB_CONTAINER) mysql -u root $(DB_NAME) -e "SET FOREIGN_KEY_CHECKS=0; DELETE FROM glpi_tickets; DELETE FROM glpi_itilfollowups; DELETE FROM glpi_logs; DELETE FROM glpi_events; DELETE FROM glpi_mailqueue; SET FOREIGN_KEY_CHECKS=1;"

rm-images: check-env
	$(COMPOSE) down --rmi all

rm-volumes: check-env
	$(COMPOSE) down -v

prune:
	docker image prune -f
