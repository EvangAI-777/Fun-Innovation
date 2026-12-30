.PHONY: test versions test-geovox test-roblox test-originals test-automuse test-mcstudio test-omniversal test-modular install install-luau clean

GEOVOX_DIR = Minecraft Innovations/GeoVox
AUTOMUSE_DIR = Audio Innovations/AutoMuse
MCSTUDIO_DIR = Minecraft Innovations/Minecraft Studio

# Where install-luau puts Luau, so the tests find it there
export PATH := $(HOME)/.local/bin:$(PATH)

test: test-geovox test-roblox test-originals test-automuse test-mcstudio test-omniversal test-modular

test-geovox:
	cd "$(GEOVOX_DIR)" && pytest -v

test-roblox:
	set -e; for p in "Roblox Innovations"/*/; do (cd "$$p" && python -m pytest tests -v); done

test-originals:
	cd INVALID_REQUEST && python -m pytest tests -v

test-automuse:
	cd "$(AUTOMUSE_DIR)" && python -m pytest -v

test-mcstudio:
	cd "$(MCSTUDIO_DIR)" && python -m pytest -v

test-omniversal:
	set -e; for p in "OMNI INNOVATIONS"/*/; do (cd "$$p" && python -m pytest tests -v); done

test-modular:
	pytest tests/modular/ -v

versions:
	python3 tools/versions.py

install:
	cd "$(GEOVOX_DIR)" && pip install -e ".[all]" pytest
	cd "$(AUTOMUSE_DIR)" && pip install -e . pytest
	cd "$(MCSTUDIO_DIR)" && pip install -e . pytest

# Roblox's language, for test-roblox. This is the one for Linux, the same as in CI.
# Mac and Windows have theirs at https://github.com/luau-lang/luau/releases
install-luau:
	mkdir -p "$(HOME)/.cache/luau" "$(HOME)/.local/bin"
	curl -sSfL -o "$(HOME)/.cache/luau/luau.zip" https://github.com/luau-lang/luau/releases/download/0.751/luau-ubuntu.zip
	python3 -m zipfile -e "$(HOME)/.cache/luau/luau.zip" "$(HOME)/.cache/luau"
	install -m 755 "$(HOME)/.cache/luau/luau" "$(HOME)/.local/bin/luau"

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
