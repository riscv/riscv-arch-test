# Makefile for RISC-V Certification Test Plan (CTP)
#
# This work is licensed under the Creative Commons Attribution-ShareAlike 4.0
# International License. To view a copy of this license, visit
# http://creativecommons.org/licenses/by-sa/4.0/ or send a letter to
# Creative Commons, PO Box 1866, Mountain View, CA 94042, USA.
#
# SPDX-License-Identifier: CC-BY-SA-4.0
#
# Description:
#
# Builds the RISC-V Certification Test Plan (CTP) PDF and HTML. ctpgen generates
# the tables that the CTP includes. The shared build rules are in ../common/docs.mk.

REPO_ROOT := $(shell git rev-parse --show-toplevel)

# Tool management — prefer mise, then uv, then an activated venv with the
# CLIs already installed. uv/mise always wins over VIRTUAL_ENV.
# Set MISE or UV (an empty value disables that tool) in the environment or on the command line to override detection.
ifeq ($(origin MISE),undefined)
  MISE := $(shell command -v mise 2> /dev/null)
endif
ifeq ($(origin UV),undefined)
  UV := $(shell command -v uv 2> /dev/null)
endif

ifneq ($(MISE),)
  UV_RUN := $(MISE) exec -- uv run
else ifneq ($(UV),)
  UV_RUN := $(UV) run
else ifneq ($(VIRTUAL_ENV),)
  # Activated venv without uv/mise: require the CLIs on PATH.
  MISSING_CLIS := $(strip $(foreach c,ctpgen,\
                    $(if $(shell command -v $(c) 2> /dev/null),,$(c))))
  ifneq ($(MISSING_CLIS),)
    $(error Activated venv ($(VIRTUAL_ENV)) is missing required CLIs: $(MISSING_CLIS). Install with: pip install -e ./framework -e ./generators/ctp or use mise/uv)
  endif
  UV_RUN :=
else
  $(error Neither uv nor mise found, and no venv is activated. See the README (Prerequisites) for install options.)
endif

# Ruby/Bundler is required for the UDB gem whenever we are not going through mise.
ifeq ($(MISE),)
  BUNDLE := $(shell command -v bundle 2> /dev/null)
  ifeq ($(BUNDLE),)
    $(error Bundle not found. Ruby and Bundler are required for UDB. See the README for more information.)
  endif
endif

DOCS := ctp

BUILD_DIR := build
GENERATED_DIR := $(BUILD_DIR)/generated
GENERATED_STAMP := $(GENERATED_DIR)/.stamp

# The ISA manual release whose normative rules the CTP uses. Renovate updates it.
NORM_RULES_RELEASE := riscv-isa-release-b14a73c-2026-12-11
NORM_RULES_JSON := $(BUILD_DIR)/norm-rules.json
# The inline macros of the ISA manual, for the rule text
MACROS_RB := $(BUILD_DIR)/macros.rb

# The directories are inputs too, so adding or removing a file regenerates the tables.
CTPGEN_INPUT_DIRS := $(addprefix $(REPO_ROOT)/,testplans testplans/priv coverpoints/norm coverpoints/param coverpoints/priv)
CTPGEN_INPUTS := $(CTPGEN_INPUT_DIRS) \
                 $(wildcard $(addsuffix /*.csv,$(CTPGEN_INPUT_DIRS)) $(addsuffix /*.yaml,$(CTPGEN_INPUT_DIRS))) \
                 $(wildcard $(REPO_ROOT)/coverpoints/priv/*_coverage.svh) \
                 $(wildcard $(REPO_ROOT)/generators/ctp/src/ctpgen/*.py) \
                 $(REPO_ROOT)/framework/src/act/data/Gemfile.lock

# The generated tables go into the workdir's src directory next to the links to the sources.
WORKDIR_LINKS = \
    mkdir -p $@.workdir/src && \
    ln -sfn $(patsubst %,../../../%,$(wildcard src/*.adoc)) $@.workdir/src/ && \
    ln -sfn ../../../$(GENERATED_DIR)/testplans ../../../$(GENERATED_DIR)/norm ../../../$(GENERATED_DIR)/param $@.workdir/src/ && \
    ln -sfn ../../../common ../../../docs-resources $@.workdir/ && \
    ln -sfn ../macros.rb $@.workdir/
DOCKER_EXTRA_VOLS = -v $(CURDIR)/$(GENERATED_DIR):/build/generated:ro$(DOCKER_EXTRA_VOL_SUFFIX) \
                    -v $(CURDIR)/$(MACROS_RB):/macros.rb:ro$(DOCKER_EXTRA_VOL_SUFFIX)
DOC_DEPS := $(GENERATED_STAMP) $(MACROS_RB)
# The rule text is AsciiDoc from the ISA manual. It uses the inline macros and diagrams of the
# manual, and its cross references link to the manual.
DOC_OPTIONS := -r ./macros.rb -r ./docs-resources/normative-rules/external_xrefs.rb -r asciidoctor-diagram \
               -a imagesoutdir=diagrams

include ../common/docs.mk

.PHONY: norm-rules

# The Makefile sets the release, so a new release downloads the files again.
$(NORM_RULES_JSON): Makefile
	mkdir -p $(@D)
	curl -fsSL --retry 3 -o $@ https://github.com/riscv/riscv-isa-manual/releases/download/$(NORM_RULES_RELEASE)/norm-rules.json

$(MACROS_RB): Makefile
	mkdir -p $(@D)
	curl -fsSL --retry 3 -o $@ https://raw.githubusercontent.com/riscv/riscv-isa-manual/$(NORM_RULES_RELEASE)/src/lib/macros.rb

norm-rules: $(NORM_RULES_JSON)

$(GENERATED_STAMP): $(NORM_RULES_JSON) $(CTPGEN_INPUTS)
	rm -rf $(GENERATED_DIR)
	$(UV_RUN) ctpgen docs --root $(REPO_ROOT) --norm-rules $(NORM_RULES_JSON) --output $(GENERATED_DIR)
	touch $@
