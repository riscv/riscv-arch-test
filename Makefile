# Jordan Carlin jcarlin@hmc.edu
# Created Sept 10, 2025
# Modified April 5, 2026
# SPDX-License-Identifier: Apache-2.0

########## Runtime Options ##########
# CONFIG_FILES is required when running `make` and will produce elfs in the `work/<config-name>/elfs` directory.
# `make coverage` uses CONFIG_FILES if set, otherwise it defaults to the Sail max configs.
CONFIG_FILES ?=

# EXTENSIONS is a comma-separated list of extensions to generate tests for. Leave blank to generate for all tests.
# EXCLUDE_EXTENSIONS overrides EXTENSIONS to exclude particular extensions from test generation. Applies as a negative filter after EXTENSIONS.
# CERTIFICATE limits the selected tests to those relevant to the specified certificate.
# ENABLE_EXPERIMENTAL_EXTENSIONS enables tests for extensions that are not ratified.
# Each simulator's config/<sim>/ci.yaml lists the extensions its CI skips, with the reasons.
EXTENSIONS  ?=
EXCLUDE_EXTENSIONS ?=
CERTIFICATE ?=
ENABLE_EXPERIMENTAL_EXTENSIONS ?=

# DEBUG, VERBOSE, and CLEAN_INTERMEDIATES are runtime options for controlling build output. DEBUG is mutually exclusive with CLEAN_INTERMEDIATES.
# Set to True to enable, or leave blank to disable.
# DEBUG enables debug output (ELF objdumps, trace files, and trap report). This will slow down ELF generation significantly.
# VERBOSE implies DEBUG, serializes all commands (JOBS=1), and prints each command as it is issued.
# CLEAN_INTERMEDIATES deletes each config's intermediate build/ dir after a successful build to save disk space (only final ELFs are kept).
DEBUG       ?=
VERBOSE     ?=
CLEAN_INTERMEDIATES ?=

# COVERAGE_SIMULATOR is only used when collecting coverage (make coverage)
COVERAGE_SIMULATOR ?= questa # Coverage simulator backend: questa, vcs, or verilator

# WORKDIR is where all of the generated files are created
WORKDIR     ?= work

# VERBOSE implies DEBUG and serializes the build
ifneq ($(VERBOSE),)
  DEBUG := True
	JOBS  := 1
endif

# Strip spaces from comma-separated lists so shell word-splitting doesn't break CLI arguments
empty :=
space := $(empty) $(empty)
override EXTENSIONS := $(subst $(space),$(empty),$(EXTENSIONS))
override EXCLUDE_EXTENSIONS := $(subst $(space),$(empty),$(EXCLUDE_EXTENSIONS))

# Number of parallel build jobs for test compilation.
# Automatically derived from make's -j or --jobs flag (e.g., make -j4). Can be overridden with JOBS=N.
# 0 (default) = auto-detect CPU count.
# Setting to 1 is helpful for debugging test hangs so that only a single test runs at a time.
JOBS ?= $(or $(patsubst -j%,%,$(filter -j%,$(MAKEFLAGS))),0)

# Suppress "make[1]: Entering/Leaving directory ..." from recursive sub-makes
MAKEFLAGS += --no-print-directory



########## Directories ##########
TESTDIR        := tests
SRCDIR64       := $(TESTDIR)/rv64i
SRCDIR64E      := $(TESTDIR)/rv64e
SRCDIR32       := $(TESTDIR)/rv32i
SRCDIR32E      := $(TESTDIR)/rv32e
PRIVDIR        := $(TESTDIR)/priv

COVERPOINT_DIR         := coverpoints
UNPRIV_COVERPOINTS_DIR := $(COVERPOINT_DIR)/unpriv
COVERAGE_HELPERS_DIR   := $(COVERPOINT_DIR)/coverage

TEMPLATEDIR := templates
TESTGEN_SRC_DIR := generators/testgen
COVERGROUPGEN_SRC_DIR := generators/coverage
TESTGEN_DEPS := $(shell find $(TESTGEN_SRC_DIR) -type f)
COVERGROUPGEN_DEPS := $(shell find $(COVERGROUPGEN_SRC_DIR) -type f)
TESTPLANS_DIR := testplans
TESTPLANS := $(wildcard $(TESTPLANS_DIR)/*.csv $(TESTPLANS_DIR)/**/*.csv)

STAMP_DIR := $(WORKDIR)/stamps
# Generator stamps are per extension filter, so a change to the filter reruns the generators.
# A digest keeps the name short for long filter lists.
FILTER_STAMP_SUFFIX := $(if $(EXTENSIONS)$(EXCLUDE_EXTENSIONS),-$(shell printf '$(EXTENSIONS)|$(EXCLUDE_EXTENSIONS)' | cksum | tr ' ' '-'))
$(STAMP_DIR):
	@mkdir -p $@



########## Installation Check ##########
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
  # Activated venv without uv/mise: require the three CLIs on PATH.
  MISSING_CLIS := $(strip $(foreach c,act testgen covergroupgen,\
                    $(if $(shell command -v $(c) 2> /dev/null),,$(c))))
  ifneq ($(MISSING_CLIS),)
    $(error Activated venv ($(VIRTUAL_ENV)) is missing required CLIs: $(MISSING_CLIS). Install with: pip install -e ./framework -e ./generators/testgen -e ./generators/coverage or use mise/uv)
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



########## Help ##########
.PHONY: help
help:
	@printf '\033[1mRISC-V Architectural Certification Tests — Make Targets\033[0m\n\n'
	@printf '\033[1mUsage:\033[0m\n'
	@printf '  make <target> [VAR=value ...]\n\n'
	@printf '\033[1mCommon targets:\033[0m\n'
	@printf '  \033[36m%-20s\033[0m %s\n' \
	  'elfs (default)'      'Generate tests and compile self-checking ELFs for $$(CONFIG_FILES)' \
	  'tests'               'Generate assembly test sources only (no toolchain needed)' \
	  'vector-tests'        'Generate vector test sources' \
	  'tests-ai'            'Generate the rule-derived tests in tests_ai/ (run with tests_ai/run_ai.sh)' \
	  'coverage'            'Build with coverage instrumentation for $$(CONFIG_FILES) (default: Sail max)' \
	  'regression'          'Clean, run coverage, then every config with a run_cmd.txt' \
	  'clean'               'Remove build artifacts (preserves extensions.txt and .validated)' \
	@printf '\n\033[1mGenerators:\033[0m\n'
	@printf '  \033[36m%-20s\033[0m %s\n' \
	  'testgen'             'Run testgen only' \
	  'covergroupgen'       'Run covergroup generator only' \
	  'vector-testgen'      'Run the standalone vector test generator'
	@printf '\n\033[1mLinting / formatting:\033[0m\n'
	@printf '  \033[36m%-20s\033[0m %s\n' \
	  'lint'                'ruff check + pyright' \
	  'lint-fix'            'ruff check --fix' \
	  'format'              'ruff format'
	@printf '\n\033[1mRun targets (auto-discovered from config/**/run_cmd.txt):\033[0m\n'
	@printf '  Each directory name in a config path becomes a target that builds ELFs and\n'
	@printf '  runs every config beneath it. Available targets:\n'
	@printf '    %s\n' $(ALL_RUN_TARGETS) | fold -s -w 76 | sed 's/^/  /'
	@printf '\n\033[1mCommon variables:\033[0m\n'
	@printf '  \033[36m%-20s\033[0m %s\n' \
	  'CONFIG_FILES'        'Configs to build (required; coverage defaults to Sail max)' \
	  'EXTENSIONS'          'Comma-separated extensions to generate (default: all)' \
	  'EXCLUDE_EXTENSIONS'  'Comma-separated extensions to skip' \
	  'CERTIFICATE'         'Only select tests for the specified certificate' \
	  'ENABLE_EXPERIMENTAL_EXTENSIONS' 'Enable tests for unratified extensions' \
	  'JOBS'                'Parallel build jobs (0 = auto, also honors -j)' \
	  'DEBUG'               'Emit objdump/trace/trap reports (slower)' \
	  'CLEAN_INTERMEDIATES' 'Delete intermediate build/ dirs after build (saves disk)' \
	  'VERBOSE'             'Implies DEBUG, JOBS=1, prints each command' \
	  'COVERAGE_SIMULATOR'  'questa, vcs, or verilator (used with make coverage)'
	@printf '\n\033[1mExamples:\033[0m\n'
	@printf '  make CONFIG_FILES=config/spike/spike-rv64-max/test_config.yaml  # build ELFs for one config\n'
	@printf '  make spike-rv64-max                  # build & run a single config\n'
	@printf '  make tests EXTENSIONS=I,M            # generate just I and M tests\n'
	@printf '  make EXCLUDE_EXTENSIONS=Exceptions_Sm # skip an extension\n'
	@printf '  make CERTIFICATE=RVA23               # build RVA23 tests only\n'
	@printf '  make coverage                        # coverage build\n'



########## Test compilation ##########
.DEFAULT_GOAL := elfs
.PHONY: check-config-files
check-config-files:
	@if [ -z "$(strip $(CONFIG_FILES))" ]; then \
		echo "error: CONFIG_FILES is not set. Example: CONFIG_FILES=config/spike/spike-rv64-max/test_config.yaml make" >&2; \
		exit 1; \
	fi

.PHONY: elfs
elfs: check-config-files tests
	@$(UV_RUN) act $(CONFIG_FILES) \
		--workdir $(WORKDIR) \
		--test-dir $(TESTDIR) \
		--jobs $(JOBS) \
		$(if $(EXTENSIONS),--extensions $(EXTENSIONS)) \
		$(if $(CERTIFICATE),--certificate $(CERTIFICATE)) \
		$(if $(EXCLUDE_EXTENSIONS),--exclude $(EXCLUDE_EXTENSIONS)) \
		$(if $(ENABLE_EXPERIMENTAL_EXTENSIONS),--enable-experimental-extensions) \
		$(if $(DEBUG),--debug) \
		$(if $(CLEAN_INTERMEDIATES),--clean-intermediates) \
		$(if $(VERBOSE),--verbose) \
		$(if $(COVERAGE),--coverage) \
		$(if $(COVERAGE),--coverage-simulator $(COVERAGE_SIMULATOR))

.PHONY: clean
clean:
	@if [ -d $(WORKDIR) ]; then \
		find $(WORKDIR) \( -type f -o -type l \) ! -name 'extensions.txt' ! -name '.validated' -delete; \
		find $(WORKDIR) -type d -empty -delete; \
	fi



########## Test generation ##########
.PHONY: covergroupgen
covergroupgen: $(STAMP_DIR)/covergroupgen$(FILTER_STAMP_SUFFIX).stamp
$(STAMP_DIR)/covergroupgen$(FILTER_STAMP_SUFFIX).stamp: $(COVERGROUPGEN_DEPS) $(TESTPLANS) Makefile | $(STAMP_DIR)
	@$(UV_RUN) covergroupgen testplans $(if $(EXTENSIONS),--extensions $(EXTENSIONS)) $(if $(EXCLUDE_EXTENSIONS),--exclude $(EXCLUDE_EXTENSIONS))
	@touch $@

.PHONY: testgen
testgen: $(STAMP_DIR)/testgen$(FILTER_STAMP_SUFFIX).stamp
$(STAMP_DIR)/testgen$(FILTER_STAMP_SUFFIX).stamp: $(TESTGEN_DEPS) $(TESTPLANS) Makefile | $(STAMP_DIR)
	@$(UV_RUN) testgen testplans -o tests --jobs $(JOBS) $(if $(EXTENSIONS),--extensions $(EXTENSIONS)) $(if $(EXCLUDE_EXTENSIONS),--exclude $(EXCLUDE_EXTENSIONS))
	@touch $@

.PHONY: vector-testgen
vector-testgen: $(STAMP_DIR)/vector-testgen-priv.stamp

# Note: EXTENSIONS / EXCLUDE_EXTENSIONS only filter unpriv generation and
# run-time test selection. The priv vector generator does not accept these
# flags; priv vector tests are always generated.
$(STAMP_DIR)/vector-testgen-priv.stamp: generators/testgen/scripts/vector-testgen-priv.py generators/testgen/scripts/vector_testgen_common.py Makefile | $(STAMP_DIR)
	@$(UV_RUN) generators/testgen/scripts/vector-testgen-priv.py
	@touch $@

.PHONY: tests
tests: covergroupgen testgen

.PHONY: vector-tests
vector-tests: covergroupgen vector-testgen

# Rule-derived tests: tests_ai/<Suite>/*.S are generated, not committed. Each tests_ai/gen/gen_*.py writes one or
# more suites, and they share helper modules, so a change to any generator or helper regenerates every suite (a few
# seconds). Stale tests are removed first; mutant directories (tests_ai/Mut*, from run_mutants.sh) are left alone.
TESTS_AI_DIR   := tests_ai
TESTS_AI_GENS  := $(sort $(wildcard $(TESTS_AI_DIR)/gen/gen_*.py))
TESTS_AI_DEPS  := $(wildcard $(TESTS_AI_DIR)/gen/*.py)
TESTS_AI_STAMP := $(TESTS_AI_DIR)/.generated
TESTS_AI_FIND  := find $(TESTS_AI_DIR) -mindepth 2 -maxdepth 2 -name '*.S' ! -path '$(TESTS_AI_DIR)/Mut*'

.PHONY: tests-ai
tests-ai: $(TESTS_AI_STAMP)
$(TESTS_AI_STAMP): $(TESTS_AI_DEPS) Makefile
	@$(TESTS_AI_FIND) -delete
	@AI_MUTANT= $(UV_RUN) sh -c 'set -e; for g in $(TESTS_AI_GENS); do python "$$g" > /dev/null; done'
	@echo "tests-ai: generated $$($(TESTS_AI_FIND) | wc -l) tests in $(TESTS_AI_DIR)/"
	@touch $@



########### Coverage ###########
# Just sets some variables and then runs the standard elfs target
.PHONY: coverage
coverage: COVERAGE := True
coverage: CONFIG_FILES := $(or $(CONFIG_FILES),config/sail/sail-rv64-max/test_config.yaml config/sail/sail-rv32-max/test_config.yaml)
coverage: elfs



########### Regression ###########
# Clean, run coverage, then run all configs that have a run_cmd.txt, continuing through failures.
.PHONY: regression
regression: clean
	@exit_code=0; \
	$(MAKE) coverage || exit_code=1; \
	CONFIG_FILES="$(patsubst %/run_cmd.txt,%/test_config.yaml,$(RUN_CMD_FILES))" \
	$(MAKE) elfs || exit_code=1; \
	$(foreach f,$(RUN_CMD_FILES),\
	  $(UV_RUN) ./run_tests.py $(if $(DEBUG),--debug) $(if $(VERBOSE),--verbose) "$$(cat $(f))" $(WORKDIR)/$(notdir $(patsubst %/run_cmd.txt,%,$(f)))/elfs || exit_code=1; ) \
	exit $$exit_code



########### Simulators ###########
# Targets are auto-generated from discovered run_cmd.txt files. Every directory name
# in the config path becomes a Make target that runs all configs beneath it:
#   make spike-rv64-max   — single config
#   make spike            — all spike configs
#   make cvw              — all cvw configs
#   make cores            — all configs under cores/
#
# Note on escaping: $$ defers expansion past $(eval $(call ...)); $$$$ yields a literal $ in the shell.

# Find all configs that provide a run command
RUN_CMD_FILES := $(shell find config -name run_cmd.txt)

# Map each directory name in the path to its run_cmd.txt files.
# e.g., config/cores/cvw/cvw-rv64gc/run_cmd.txt populates _TARGETS_cores, _TARGETS_cvw, _TARGETS_cvw-rv64gc
$(foreach f,$(RUN_CMD_FILES),\
  $(foreach d,$(filter-out config,$(subst /, ,$(patsubst %/run_cmd.txt,%,$(f)))),\
    $(eval _TARGETS_$(d) += $(f))))

# Collect all unique target names
ALL_RUN_TARGETS := $(sort $(foreach f,$(RUN_CMD_FILES),\
  $(filter-out config,$(subst /, ,$(patsubst %/run_cmd.txt,%,$(f))))))

# Each target generates tests, builds ELFs, and runs each config (continuing through failures).
.PHONY: $(ALL_RUN_TARGETS)

define run-target
$(1): tests
	@CONFIG_FILES="$(patsubst %/run_cmd.txt,%/test_config.yaml,$(_TARGETS_$(1)))" \
	$$(MAKE) elfs
	@exit_code=0; \
	$(foreach f,$(_TARGETS_$(1)),\
	  $(UV_RUN) ./run_tests.py $(if $(DEBUG),--debug) $(if $(VERBOSE),--verbose) "$$$$(cat $(f))" $$(WORKDIR)/$(notdir $(patsubst %/run_cmd.txt,%,$(f)))/elfs || exit_code=1; ) \
	exit $$$$exit_code
endef

$(foreach t,$(ALL_RUN_TARGETS),$(eval $(call run-target,$(t))))



########## Linting/Formatting ##########
.PHONY: lint
lint:
	$(UV_RUN) ruff check
	$(UV_RUN) pyright

.PHONY: lint-fix
lint-fix:
	$(UV_RUN) ruff check --fix

.PHONY: format
format:
	$(UV_RUN) ruff format
