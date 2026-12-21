COMPOSE_DIR  := ./asr-pipeline
COMPOSE_FILE := $(COMPOSE_DIR)/docker-compose.yaml
ENV_FILE     := $(COMPOSE_DIR)/api/app/.env
DATA_DIR     := $(COMPOSE_DIR)/data
DC           := docker compose --project-directory $(COMPOSE_DIR) -f $(COMPOSE_FILE) --env-file $(ENV_FILE)

.PHONY: demo env key seed up live down logs reset

# Démo : .env + audios + stack (sans le recorder)
demo: env key seed up
	@echo "Démo prête : http://localhost:3000"

# Crée .env à partir de l'exemple, sans écraser l'existant
env:
	@test -f $(ENV_FILE) || (cp $(ENV_FILE).example $(ENV_FILE) && echo ".env créé : renseigne ta clé OpenRouter dans $(ENV_FILE)")

# Inscrit la clé OpenRouter dans .env : "make key" ou "make key KEY=sk-or-..."
key: env
	@key="$(KEY)"; \
	if [ -z "$$key" ]; then printf "Clé OpenRouter : "; stty -echo; read key; stty echo; echo; fi; \
	test -n "$$key" || { echo "Aucune clé saisie"; exit 1; }; \
	{ grep -v '^LLM_API_KEY=' $(ENV_FILE) || true; echo "LLM_API_KEY=$$key"; } > $(ENV_FILE).tmp; \
	mv $(ENV_FILE).tmp $(ENV_FILE); \
	echo "Clé enregistrée dans $(ENV_FILE)"

# Copie les audios de démo, sans écraser l'existant
seed:
	mkdir -p $(DATA_DIR)/audio
	cp -n $(COMPOSE_DIR)/demo/audio/* $(DATA_DIR)/audio/ || true

up:
	$(DC) up -d --build --wait

# Même chose avec le recorder (flux réels)
live: env seed
	$(DC) --profile live up -d --build --wait

down:
	$(DC) --profile live down

logs:
	$(DC) --profile live logs -f --tail=100

# Repart de zéro (volumes + data). init.sql ne se rejoue que sur un volume vide.
reset:
	@printf "Supprime les volumes ET $(DATA_DIR). Continuer ? [y/N] " && read ans && [ "$$ans" = "y" ]
	$(DC) --profile live down -v
	rm -rf $(DATA_DIR)
	$(MAKE) demo