.PHONY: test test-geovox test-roblox test-originals test-automuse test-mcstudio test-omniversal test-modular install clean

GEOVOX_DIR = Minecraft Innovations/GeoVox
AUTOMUSE_DIR = Audio Innovations/AutoMuse
MCSTUDIO_DIR = Minecraft Innovations/Minecraft Studio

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

install:
	cd "$(GEOVOX_DIR)" && pip install -e ".[all]" pytest
	cd "$(AUTOMUSE_DIR)" && pip install -e . pytest
	cd "$(MCSTUDIO_DIR)" && pip install -e . pytest

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
