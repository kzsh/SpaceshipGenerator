# Standard repo operations. Run `make` for the target list.

UV  := uv
PY  := uv run python

.PHONY: help gen batch serve pages lint format clean

help: ## List available targets
	@grep -hE '^[a-z-]+:.*?## ' $(MAKEFILE_LIST) | awk -F':.*?## ' '{printf "  %-8s %s\n", $$1, $$2}'

gen: ## Generate one ship: make gen SEED=<seed> (random seed if omitted)
	$(PY) test_generate.py $(if $(SEED),--seed $(SEED))

batch: ## Generate ships into output/: make batch COUNT=6
	$(PY) test_generate.py --count $(or $(COUNT),6)

serve: ## Serve the gallery at http://localhost:8765
	python3 serve.py

pages: ## Build the Pages site from output/ and push to gh-pages
	python3 deploy_pages.py

lint: ## Ruff check (original-reference excluded via pyproject)
	$(UV)x ruff check .

format: ## Ruff format
	$(UV)x ruff format .

clean: ## Remove caches and empty output directories
	rm -rf __pycache__ .ruff_cache
	find output -maxdepth 1 -type d -empty -delete
