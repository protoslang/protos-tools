# THE LICENSED WORK IS PROVIDED UNDER THE TERMS OF THE ADAPTIVE PUBLIC LICENSE
# ("LICENSE") AS FIRST COMPLETED BY: Guillermo Adrián Molina. ANY USE, PUBLIC
# DISPLAY, PUBLIC PERFORMANCE, REPRODUCTION OR DISTRIBUTION OF, OR PREPARATION
# OF DERIVATIVE WORKS BASED ON, THE LICENSED WORK CONSTITUTES RECIPIENT'S
# ACCEPTANCE OF THIS LICENSE AND ITS TERMS, WHETHER OR NOT SUCH RECIPIENT
# READS THE TERMS OF THE LICENSE. "LICENSED WORK" AND "RECIPIENT" ARE DEFINED
# IN THE LICENSE. A COPY OF THE LICENSE IS LOCATED IN THE TEXT FILE ENTITLED
# "LICENSE.TXT" ACCOMPANYING THE CONTENTS OF THIS FILE. IF A COPY OF THE
# LICENSE DOES NOT ACCOMPANY THIS FILE, A COPY OF THE LICENSE MAY ALSO BE
# OBTAINED AT THE FOLLOWING WEB SITE:
# https://github.com/protoslang/protos-tools
#
# Software distributed under the License is distributed on an "AS IS" basis,
# WITHOUT WARRANTY OF ANY KIND, either express or implied. See the License for
# the specific language governing rights and limitations under the License.

SHELL := /bin/bash
.DEFAULT_GOAL := help

PROTOS ?= $(HOME)/.local/bin/protos
UV ?= uv
RESULTS ?= $(CURDIR)/results/local/validation
JOBS ?= 1
WAYLAND_SOCKET ?=
WAYLAND_SEAT ?=
ONLY ?=

EDITOR := applications/editor
ACCEPTANCE := $(EDITOR)/acceptance
PYTHON := $(CURDIR)/$(ACCEPTANCE)/.venv/bin/python
PROTOS_BIN := $(abspath $(PROTOS))
RESULTS_DIR := $(abspath $(RESULTS))
RUN_PYTHON = $(UV) run --no-project --python "$(PYTHON)" python
WAYLAND_ARGS = $(if $(strip $(WAYLAND_SOCKET)),--wayland-socket "$(WAYLAND_SOCKET)") $(if $(strip $(WAYLAND_SEAT)),--wayland-seat "$(WAYLAND_SEAT)")

.PHONY: help setup test test-observer acceptance check-all

help:
	@printf '%s\n' \
	    'Protos Tools - Native validation' \
	    'make setup          Prepare the uv acceptance environment' \
	    'make test           Run Editor Protos tests' \
	    'make test-observer  Run observer regression tests' \
	    'make acceptance     Run Native PTY acceptance' \
	    'make check-all      Run complete integrated Native validation' \
	    'Overrides: PROTOS, UV, RESULTS, JOBS, WAYLAND_SOCKET, WAYLAND_SEAT' \
	    'Focal acceptance: ONLY=09-save-as'

setup:
	@test -x "$(PYTHON)" || $(UV) venv "$(ACCEPTANCE)/.venv"
	$(UV) pip sync --allow-empty-requirements --python "$(PYTHON)" "$(ACCEPTANCE)/requirements.txt"
	$(UV) pip check --python "$(PYTHON)"

test:
	@mkdir -p "$(RESULTS_DIR)"
	"$(PROTOS_BIN)" --version
	"$(PROTOS_BIN)" test --project "$(EDITOR)" --jobs "$(JOBS)" 2>&1 | tee "$(RESULTS_DIR)/tests.log"; statuses=("$${PIPESTATUS[@]}"); test "$${statuses[0]}" -eq 0 && test "$${statuses[1]}" -eq 0

test-observer:
	@mkdir -p "$(RESULTS_DIR)"
	cd "$(ACCEPTANCE)" && { $(RUN_PYTHON) -m unittest -v test_terminal_observation 2>&1 | tee "$(RESULTS_DIR)/observer.log"; statuses=("$${PIPESTATUS[@]}"); test "$${statuses[0]}" -eq 0 && test "$${statuses[1]}" -eq 0; }

acceptance:
	@mkdir -p "$(RESULTS_DIR)"
	cd "$(ACCEPTANCE)" && { $(RUN_PYTHON) editor_pty.py --protos "$(PROTOS_BIN)" --results "$(RESULTS_DIR)" $(WAYLAND_ARGS) $(foreach selector,$(ONLY),--only "$(selector)") 2>&1 | tee "$(RESULTS_DIR)/acceptance.log"; statuses=("$${PIPESTATUS[@]}"); test "$${statuses[0]}" -eq 0 && test "$${statuses[1]}" -eq 0; }

check-all: setup
	$(MAKE) test
	$(MAKE) test-observer
	$(MAKE) acceptance ONLY=
	@echo "PROTOS_TOOLS_CHECK_ALL=PASS"
