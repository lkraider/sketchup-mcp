VERSION := $(shell python3 -c "import re; print(re.search(r'version\s*=\s*\"(.+?)\"', open('pyproject.toml').read()).group(1))")

.PHONY: rbz clean test test-integration sync

rbz: clean
	@echo "Building su_mcp v$(VERSION)..."
	mkdir -p dist
	cd su_mcp && zip -r ../dist/su_mcp_v$(VERSION).rbz su_mcp/ extension.json
	zip -j dist/su_mcp_v$(VERSION).rbz su_mcp.rb
	@echo "Created dist/su_mcp_v$(VERSION).rbz"

clean:
	rm -rf dist/su_mcp_v$(VERSION).rbz

test:
	uv run pytest tests/ -m "not integration" -v

test-integration:
	uv run pytest tests/integration/ -m integration -v

sync:
	uv sync
