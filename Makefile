# ─────────────────────────────────────────────────────────────────────────────
#
#   ██████╗  █████╗  ██████╗ ███████╗██████╗      ██╗  ██╗ █████╗ ██████╗
#   ██╔══██╗██╔══██╗██╔════╝ ██╔════╝██╔══██╗     ██║  ██║██╔══██╗██╔══██╗
#   ██████╔╝███████║██║  ███╗█████╗  ██████╔╝     ███████║███████║██████╔╝
#   ██╔═══╝ ██╔══██║██║   ██║██╔══╝  ██╔══██╗     ██╔══██║██╔══██║██╔═══╝
#   ██║     ██║  ██║╚██████╔╝███████╗██║  ██║     ██║  ██║██║  ██║██║
#   ╚═╝     ╚═╝  ╚═╝ ╚═════╝ ╚══════╝╚═╝  ╚═╝     ╚═╝  ╚═╝╚═╝  ╚═╝╚═╝
#
#   Event-driven music generation · Windows / Linux / macOS / Android
#
#   make help                 show every target
#   make linux                build + package the portable Linux build   (on Linux)
#   make windows              build + package the portable Windows build (on Windows)
#   make macos                build + package the portable macOS build   (on macOS)
#   make android              build the Android APK                      (any host)
#
# ─────────────────────────────────────────────────────────────────────────────

VERSION ?= 0.1.0
DIST_DIR := dist
BUILD_DIR := build
VENV := .venv

# ── Host platform detection ───────────────────────────────────────────────────
ifeq ($(OS),Windows_NT)
  HOST_OS := windows
else
  UNAME_S := $(shell uname -s 2>/dev/null)
  ifeq ($(UNAME_S),Linux)
    HOST_OS := linux
  else ifeq ($(UNAME_S),Darwin)
    HOST_OS := macos
  else
    HOST_OS := unknown
  endif
endif

ifeq ($(HOST_OS),windows)
  PY := $(VENV)/Scripts/python.exe
  SYSTEM_PYTHON ?= py -3.12
else
  PY := $(VENV)/bin/python
  # numpy 2.3 needs Python 3.11+; prefer a 3.12 interpreter when present.
  SYSTEM_PYTHON ?= $(shell command -v python3.12 2>/dev/null || command -v python3)
endif

ifeq ($(HOST_OS),linux)
  JOBS ?= $(shell nproc 2>/dev/null || echo 4)
else ifeq ($(HOST_OS),macos)
  JOBS ?= $(shell sysctl -n hw.ncpu 2>/dev/null || echo 4)
else
  JOBS ?= 4
endif

# Native audio bridge build directories (relative to the repository root).
BRIDGE_DIR_windows := audio/build-msvc
BRIDGE_DIR_linux := audio/build-linux
BRIDGE_DIR_macos := audio/build-macos

# Optional: point at a local JUCE checkout to build the bridge fully offline,
#   make linux JUCE_DIR=/path/to/JUCE
JUCE_CMAKE_FLAGS :=
ifdef JUCE_DIR
  JUCE_CMAKE_FLAGS := -DFETCHCONTENT_SOURCE_DIR_JUCE=$(JUCE_DIR)
endif

.DEFAULT_GOAL := help
.PHONY: help \
        linux windows macos android \
        bridge-linux bridge-windows bridge-macos \
        app-linux app-windows app-macos \
        package-linux package-windows package-macos \
        android-assets android-debug android-release \
        venv run test test-engine clean distclean dist

# ─────────────────────────────────────────────────────────────────────────────
# Help
# ─────────────────────────────────────────────────────────────────────────────

help:
	@echo ""
	@echo "  $(TERM_BOLD)RagbaarHCI — build system$(TERM_RESET)"
	@echo "  ────────────────────────────────────────────────────────────"
	@echo "  $(TERM_BOLD)Platform builds$(TERM_RESET) (produce dist/ archives)"
	@echo ""
	@echo "    linux            Full Linux portable build (bridge + app + zip + tar.gz)"
	@echo "    windows          Full Windows portable build (bridge + app + zip)"
	@echo "    macos            Full macOS build (bridge + .app + zip + dmg)"
	@echo "    android          Android debug APK (installable); any host with the SDK"
	@echo ""
	@echo "  $(TERM_BOLD)Stages$(TERM_RESET)"
	@echo ""
	@echo "    bridge-linux     Build the native JUCE audio bridge (libRagbaarAudioBridge.so)"
	@echo "    bridge-windows   Build the native bridge (RagbaarAudioBridge.dll, MSVC)"
	@echo "    bridge-macos     Build the native bridge (libRagbaarAudioBridge.dylib)"
	@echo "    app-linux        PyInstaller onedir build into dist/RagbaarHCI"
	@echo "    app-windows      PyInstaller onedir build into dist/RagbaarHCI"
	@echo "    app-macos        PyInstaller .app bundle into dist/RagbaarHCI.app"
	@echo "    package-linux    Portable zip + tar.gz archives into dist/"
	@echo "    package-windows  Portable zip archive into dist/"
	@echo "    package-macos    Portable zip + dmg archives into dist/"
	@echo "    android-assets   Export model/seed/soundfont assets into the Android project"
	@echo "    android-debug    Android debug APK (signed with the debug key)"
	@echo "    android-release  Android release APK (unsigned)"
	@echo ""
	@echo "  $(TERM_BOLD)Development$(TERM_RESET)"
	@echo ""
	@echo "    venv             Create .venv and install Python dependencies"
	@echo "    run              Run the app from source"
	@echo "    test             Python module checks + native engine tests"
	@echo "    dist             Package for the current host OS"
	@echo "    clean            Remove build outputs (dist/, build/, caches)"
	@echo "    distclean        clean + bridges + virtualenv + Android build outputs"
	@echo ""
	@echo "  $(TERM_BOLD)Variables$(TERM_RESET)"
	@echo ""
	@echo "    VERSION=$(VERSION)  JOBS=$(JOBS)  JUCE_DIR=<local JUCE checkout>"
	@echo ""
	@echo "  First bridge configure downloads JUCE 8.0.8 via CMake FetchContent;"
	@echo "  use JUCE_DIR=... to build it offline instead."
	@echo ""

ifeq ($(HOST_OS),linux)
  TERM_BOLD := \033[1m
  TERM_RESET := \033[0m
else
  TERM_BOLD :=
  TERM_RESET :=
endif

# ─────────────────────────────────────────────────────────────────────────────
# Python environment
# ─────────────────────────────────────────────────────────────────────────────

$(PY):
	$(SYSTEM_PYTHON) -m venv $(VENV)

venv: $(PY)
	$(PY) -m pip install --upgrade pip
	$(PY) -m pip install -r requirements.txt
	$(PY) -m pip install PyInstaller==6.22.3 pyinstaller-hooks-contrib
	@echo "venv ready: $(PY)"

# ─────────────────────────────────────────────────────────────────────────────
# Native JUCE audio bridges
# ─────────────────────────────────────────────────────────────────────────────

bridge-linux:
	cmake -S audio -B $(BRIDGE_DIR_linux) -G Ninja -DCMAKE_BUILD_TYPE=Release $(JUCE_CMAKE_FLAGS)
	cmake --build $(BRIDGE_DIR_linux) --target ragbaar_audio_bridge --parallel $(JOBS)
	@echo "bridge ready: $(BRIDGE_DIR_linux)/libRagbaarAudioBridge.so"

bridge-windows:
	cmake -S audio -B $(BRIDGE_DIR_windows) -G "Visual Studio 17 2022" -A x64 $(JUCE_CMAKE_FLAGS)
	cmake --build $(BRIDGE_DIR_windows) --target ragbaar_audio_bridge --config Release --parallel $(JOBS)
	@echo "bridge ready: $(BRIDGE_DIR_windows)/Release/RagbaarAudioBridge.dll"

bridge-macos:
	cmake -S audio -B $(BRIDGE_DIR_macos) -G Ninja -DCMAKE_BUILD_TYPE=Release $(JUCE_CMAKE_FLAGS)
	cmake --build $(BRIDGE_DIR_macos) --target ragbaar_audio_bridge --parallel $(JOBS)
	@echo "bridge ready: $(BRIDGE_DIR_macos)/libRagbaarAudioBridge.dylib"

# ─────────────────────────────────────────────────────────────────────────────
# Desktop applications (PyInstaller)
# ─────────────────────────────────────────────────────────────────────────────

app-linux: bridge-linux venv
	$(PY) -m PyInstaller --noconfirm --clean RagbaarHCI.spec
	@echo "app ready: $(DIST_DIR)/RagbaarHCI"

app-windows: bridge-windows venv
	$(PY) -m PyInstaller --noconfirm --clean RagbaarHCI.spec
	@echo "app ready: $(DIST_DIR)/RagbaarHCI/RagbaarHCI.exe"

app-macos: bridge-macos venv
	$(PY) scripts/make_icns.py
	$(PY) -m PyInstaller --noconfirm --clean RagbaarHCI.spec
	@echo "app ready: $(DIST_DIR)/RagbaarHCI.app"

package-linux: app-linux
	$(PY) scripts/package_portable.py $(DIST_DIR)/RagbaarHCI $(DIST_DIR)/RagbaarHCI-v$(VERSION)-linux-portable.zip
	$(PY) scripts/package_portable.py $(DIST_DIR)/RagbaarHCI $(DIST_DIR)/RagbaarHCI-v$(VERSION)-linux-portable.tar.gz --format tar.gz
	@echo "packages ready: $(DIST_DIR)/RagbaarHCI-v$(VERSION)-linux-portable.{zip,tar.gz}"

package-windows: app-windows
	$(PY) scripts/package_portable.py $(DIST_DIR)/RagbaarHCI $(DIST_DIR)/RagbaarHCI-v$(VERSION)-windows-portable.zip
	@echo "package ready: $(DIST_DIR)/RagbaarHCI-v$(VERSION)-windows-portable.zip"

package-macos: app-macos
	$(PY) scripts/package_portable.py $(DIST_DIR)/RagbaarHCI.app $(DIST_DIR)/RagbaarHCI-v$(VERSION)-macos-portable.zip
	hdiutil create -volname RagbaarHCI -srcfolder $(DIST_DIR)/RagbaarHCI.app -ov -format UDZO $(DIST_DIR)/RagbaarHCI-v$(VERSION)-macos.dmg
	@echo "packages ready: $(DIST_DIR)/RagbaarHCI-v$(VERSION)-macos-portable.{zip,dmg}"

# Platform guards: portable desktop builds are native-only.
linux:
ifeq ($(HOST_OS),linux)
	$(MAKE) package-linux
else
	$(error The 'linux' target must run on Linux (current host: $(HOST_OS)))
endif

windows:
ifeq ($(HOST_OS),windows)
	$(MAKE) package-windows
else
	$(error The 'windows' target must run on Windows with Visual Studio 2022 (current host: $(HOST_OS)))
endif

macos:
ifeq ($(HOST_OS),macos)
	$(MAKE) package-macos
else
	$(error The 'macos' target must run on macOS with Xcode command line tools (current host: $(HOST_OS)))
endif

# ─────────────────────────────────────────────────────────────────────────────
# Android (works from any host with the Android SDK + NDK installed)
# ─────────────────────────────────────────────────────────────────────────────

android-assets: $(PY)
	$(PY) scripts/export_android_assets.py
	@echo "android assets ready: android/app/src/main/assets"

android-debug: android-assets
	cd android && ./gradlew assembleDebug
	@echo "debug APK ready: android/app/build/outputs/apk/debug/"

android-release: android-assets
	cd android && ./gradlew assembleRelease
	@echo "release APK ready (unsigned): android/app/build/outputs/apk/release/"

android: android-debug

# ─────────────────────────────────────────────────────────────────────────────
# Development
# ─────────────────────────────────────────────────────────────────────────────

run: venv
	$(PY) main.py

test: venv
	$(PY) -m compileall -q ragbaarhci scripts main.py
	cmake --build $(BRIDGE_DIR_$(HOST_OS)) --parallel $(JOBS) || true
	ctest --test-dir $(BRIDGE_DIR_$(HOST_OS)) --output-on-failure || true

test-engine: bridge-$(HOST_OS)
	ctest --test-dir $(BRIDGE_DIR_$(HOST_OS)) --output-on-failure

dist:
ifeq ($(HOST_OS),unknown)
	$(error Unsupported host OS; run one of: make linux, make windows, make macos, make android)
else
	$(MAKE) package-$(HOST_OS)
endif

clean:
	rm -rf $(DIST_DIR) $(BUILD_DIR) .pytest_cache
	find . -type d -name "__pycache__" -not -path "./.venv/*" -not -path "*/JUCE/*" -exec rm -rf {} + 2>/dev/null || true

distclean: clean
	rm -rf audio/build-linux audio/build-windows audio/build-msvc audio/build-macos
	rm -rf $(VENV) android/.gradle android/app/build android/.cxx android/local.properties
