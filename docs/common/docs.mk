# Build rules shared by the CTP and CRD Makefiles, derived from the riscv-isa-manual Makefile.
#
# This work is licensed under the Creative Commons Attribution-ShareAlike 4.0
# International License. To view a copy of this license, visit
# http://creativecommons.org/licenses/by-sa/4.0/ or send a letter to
# Creative Commons, PO Box 1866, Mountain View, CA 94042, USA.
#
# SPDX-License-Identifier: CC-BY-SA-4.0
#
# Building with the docs container is recommended. Install it with:
#   make docker-pull-latest
# Set SKIP_DOCKER=true to use local asciidoctor tools.
# Set RELEASE_TYPE=draft (default), intermediate or official.
#
# Set before you include this file:
#   DOCS               document names; src/<doc>.adoc builds build/<doc>.pdf and build/<doc>.html
#   WORKDIR_LINKS      shell command that links the sources into $@.workdir
# Optional:
#   DOC_DEPS           more prerequisites of each document
#   DOC_OPTIONS        more asciidoctor options
#   DOCKER_EXTRA_VOLS  more container volumes

RELEASE_TYPE ?= draft
DATE ?= $(shell date +%Y-%m-%d)
YEAR := $(firstword $(subst -, ,$(DATE)))

ifeq ($(RELEASE_TYPE), draft)
  WATERMARK_OPT := -a draft-watermark
  RELEASE_DESCRIPTION := DRAFT—NOT AN OFFICIAL RELEASE
else ifeq ($(RELEASE_TYPE), intermediate)
  WATERMARK_OPT :=
  RELEASE_DESCRIPTION := Intermediate Release
else ifeq ($(RELEASE_TYPE), official)
  WATERMARK_OPT :=
  RELEASE_DESCRIPTION := Official Release
else
  $(error Unknown build type; use RELEASE_TYPE={draft, intermediate, official})
endif

RELEASE_DESCRIPTION_HTML := $(RELEASE_DESCRIPTION).  © RISC-V International, $(YEAR).

DOCKER_BIN ?= docker
DOCKER_INTERACTIVE := --init $(shell [ -t 0 ] && echo "-t")
SKIP_DOCKER ?= $(shell if command -v ${DOCKER_BIN}  >/dev/null 2>&1 ; then echo false; else echo true; fi)
DOCKER_IMG := ghcr.io/riscv/riscv-docs-base-container-image:latest
ifneq ($(SKIP_DOCKER),true)
    DOCKER_IS_PODMAN = \
        $(shell ! ${DOCKER_BIN}  -v | grep podman >/dev/null ; echo $$?)
    ifeq "$(DOCKER_IS_PODMAN)" "1"
        # Modify the SELinux label for the host directory to indicate
        # that it can be shared with multiple containers. This is apparently
        # only required for Podman, though it is also supported by Docker.
        DOCKER_VOL_SUFFIX = :z
        DOCKER_EXTRA_VOL_SUFFIX = ,z
    else
        DOCKER_IS_ROOTLESS = \
            $(shell ! ${DOCKER_BIN} info -f '{{println .SecurityOptions}}' | grep rootless >/dev/null ; echo $$?)
        ifneq "$(DOCKER_IS_ROOTLESS)" "1"
            # Rooted Docker requires this flag so that the files it creates are
            # owned by the current user instead of root. Rootless docker does not
            # require it, and Podman doesn't either since it is always rootless.
            DOCKER_USER_ARG := --user $(shell id -u)
        endif
    endif

    DOCKER_CMD = \
        ${DOCKER_BIN} run --rm \
            ${DOCKER_INTERACTIVE} \
            -v $(CURDIR)/$@.workdir:/build${DOCKER_VOL_SUFFIX} \
            -v $(CURDIR)/src:/src:ro${DOCKER_EXTRA_VOL_SUFFIX} \
            $(DOCKER_EXTRA_VOLS) \
            -v $(CURDIR)/../common:/common:ro${DOCKER_EXTRA_VOL_SUFFIX} \
            -v $(CURDIR)/../docs-resources:/docs-resources:ro${DOCKER_EXTRA_VOL_SUFFIX} \
            -w /build \
            $(DOCKER_USER_ARG) \
            ${DOCKER_IMG} \
            /bin/sh -c
    DOCKER_QUOTE := "
else
    DOCKER_CMD = \
        cd $@.workdir &&
endif

ifdef UNRELIABLE_BUT_FASTER_INCREMENTAL_BUILDS
WORKDIR_SETUP = mkdir -p $@.workdir && $(WORKDIR_LINKS)
WORKDIR_TEARDOWN = mv $@.workdir/$@ $@
else
WORKDIR_SETUP = \
    rm -rf $@.workdir && \
    mkdir -p $@.workdir && \
    $(WORKDIR_LINKS)

WORKDIR_TEARDOWN = \
    mv $@.workdir/$@ $@ && \
    rm -rf $@.workdir
endif

BUILT_MSG = @printf '\n  Built \033]8;;file://%s\033\\%s\033]8;;\033\\\n\n' "$(abspath $@)" "$@"

SRC_DIR := src
BUILD_DIR := build

DOCS_PDF := $(addprefix $(BUILD_DIR)/, $(addsuffix .pdf, $(DOCS)))
DOCS_HTML := $(addprefix $(BUILD_DIR)/, $(addsuffix .html, $(DOCS)))

ENV := LANG=C.utf8
XTRA_ADOC_OPTS :=

ASCIIDOCTOR_PDF := $(ENV) asciidoctor-pdf
ASCIIDOCTOR_HTML := $(ENV) asciidoctor

OPTIONS := --trace \
           -a compress \
           -a pdf-fontsdir=docs-resources/fonts \
           -a pdf-theme=common/pdf-theme.yml \
           -a docinfo=shared \
           -a docinfodir=../common \
           $(WATERMARK_OPT) \
           -a revdate=$(DATE) \
           -a revremark='$(RELEASE_DESCRIPTION)' \
           $(DOC_OPTIONS) \
           $(XTRA_ADOC_OPTS) \
           -D build \
           --failure-level=WARN

.PHONY: all build clean build-pdf build-html docker-pull-latest

all: build

# Check if the docs-resources/global-config.adoc file exists. If not, the user forgot to check out submodules.
ifeq ("$(wildcard ../docs-resources/global-config.adoc)","")
  $(warning You must clone with --recurse-submodules to automatically populate the submodule 'docs-resources'.")
  $(warning Checking out submodules for you via 'git submodule update --init --recursive'...)
  $(shell git submodule update --init --recursive)
endif

build-pdf: $(DOCS_PDF)
build-html: $(DOCS_HTML)
build: build-pdf build-html

ALL_SRCS := $(shell git ls-files $(SRC_DIR) ../common)

$(BUILD_DIR)/%.pdf: $(SRC_DIR)/%.adoc $(ALL_SRCS) $(DOC_DEPS)
	$(WORKDIR_SETUP)
	$(DOCKER_CMD) $(DOCKER_QUOTE) $(ASCIIDOCTOR_PDF) $(OPTIONS) $< $(DOCKER_QUOTE)
	$(WORKDIR_TEARDOWN)
	$(BUILT_MSG)

$(BUILD_DIR)/%.html: $(SRC_DIR)/%.adoc $(ALL_SRCS) $(DOC_DEPS)
	$(WORKDIR_SETUP)
	$(DOCKER_CMD) $(DOCKER_QUOTE) $(ASCIIDOCTOR_HTML) $(OPTIONS) -a revremark='$(RELEASE_DESCRIPTION_HTML)' $< $(DOCKER_QUOTE)
	$(WORKDIR_TEARDOWN)
	$(BUILT_MSG)

# Update docker image to latest
docker-pull-latest:
	${DOCKER_BIN} pull ${DOCKER_IMG}

clean:
	@echo "Cleaning up generated files..."
	rm -rf $(BUILD_DIR)
	@echo "Cleanup completed."
