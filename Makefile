COMPOSE_DIR  := ./asr-pipeline
COMPOSE_FILE := $(COMPOSE_DIR)/docker-compose.yaml
ENV_FILE     := $(COMPOSE_DIR)/api/app/.env
DATA_DIR     := $(COMPOSE_DIR)/data
# --env-file exige que .env existe : c'est pourquoi `env` est un prérequis des cibles compose
DC           := sudo docker compose --project-directory $(COMPOSE_DIR) -f $(COMPOSE_FILE) --env-file $(ENV_FILE)

.PHONY: demo env key seed up down logs reset

# Démo : .env + audios + stack
demo: env key seed up
	@echo "Démo prête : http://localhost:3000"

# Crée .env à partir de l'exemple, sans écraser l'existant
env:
	@test -f $(ENV_FILE) || (cp $(ENV_FILE).exemple $(ENV_FILE) && echo ".env créé : renseigne ta clé OpenRouter dans $(ENV_FILE)")

# Inscrit la clé OpenRouter dans .env : "make key" ou "make key KEY=sk-or-..."
# Sans argument, ne redemande rien si une clé valide est déjà présente (utile via `make reset`).
key: env
	@key="$(KEY)"; \
	existing=$$(sed -n 's/^LLM_API_KEY=//p' $(ENV_FILE) | tail -n 1 | tr -d '"'); \
	if [ -z "$$key" ] && [ -n "$$existing" ] && [ "$$existing" != "YOUR-API-KEY" ]; then \
	  echo "Clé déjà présente dans $(ENV_FILE) (make key KEY=... pour la remplacer)"; exit 0; \
	fi; \
	trap 'rm -f $(ENV_FILE).tmp' EXIT; \
	if [ -z "$$key" ]; then \
	  printf "Clé OpenRouter : "; \
	  if [ -t 0 ]; then stty -echo; read key; stty echo; else read key; fi; \
	  echo; \
	fi; \
	test -n "$$key" || { echo "Aucune clé saisie"; exit 1; }; \
	{ grep -v '^LLM_API_KEY=' $(ENV_FILE) || true; echo "LLM_API_KEY=$$key"; } > $(ENV_FILE).tmp; \
	mv $(ENV_FILE).tmp $(ENV_FILE); \
	echo "Clé enregistrée dans $(ENV_FILE)"

# Copie les audios de démo, sans écraser l'existant
seed:
	mkdir -p $(DATA_DIR)/audio/wav
	cp -n $(COMPOSE_DIR)/demo/audio/* $(DATA_DIR)/audio/wav/ || true

up: env
	$(DC) up -d --build --wait

down: env
	$(DC) down

logs: env
	$(DC) logs -f --tail=100

# Repart de zéro (volumes + audio). init.sql ne se rejoue que sur un volume vide.
# Ne touche pas à data/pgdata (reliquat d'un ancien montage, appartient à l'utilisateur postgres).
reset: env
	@printf "Supprime les volumes ET $(DATA_DIR)/audio. Continuer ? [y/N] "; \
	read ans; \
	case "$$ans" in y|Y) ;; *) echo "Annulé"; exit 1;; esac
	$(DC) down -v
	rm -rf $(DATA_DIR)/audio
	$(MAKE) demo
