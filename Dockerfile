# riscv-arch-test ACT4 build environment
# https://github.com/riscv/riscv-arch-test (branch: act4)
#
# Includes:
#   - riscv-gnu-toolchain  (GCC 15 / Binutils 2.44, built from source, statically linked)
#   - mise                 (tool manager; installs uv/Python and Ruby automatically)
#   - sail-riscv           (RISC-V reference model)
#
# Usage:
#   docker build -t riscv-act4 .
#   # If the toolchain step fails with "cannot allocate memory" (common with Docker Desktop's default memory),
#   # limit parallel jobs:
#   docker build --build-arg BUILD_JOBS=2 -t riscv-act4 .
#   # Or skip the build and use the prebuilt image, mounting your clone:
#   docker run -it --rm -v .:/act4 ghcr.io/riscv/act4-build:latest
#   # Create work directory for outputs first, otherwise it will not be owned by the current user
#   mkdir work
#   # Start container if the user is typical 1000:1000
#   docker run -it --rm -v ./<vendor>:/act4/config/cores/<vendor>:ro -v ./work:/act4/work riscv-act4
#   # Or if your user does not have ID 1000
#   docker run -it --rm -u $(id -u):$(id -g) -v ./<vendor>:/act4/config/cores/<vendor>:ro -v ./work:/act4/work riscv-act4
#
#   Inside the container with the pre-cloned and ready to use repo root is at /act4; run:
#     CONFIG_FILES=config/cores/<vendor>/<dut>/test_config.yaml make

# Global ARGs - declared before any FROM so they are overridable across all stages.
# Each stage that uses them must redeclare them with a bare ARG (no default) to bring them into scope.
ARG RISCV_TOOLCHAIN_PREFIX=/opt/riscv
ARG SAIL_VERSION=0.17.1
ARG RISCV_TOOLCHAIN_VERSION=2026.10.29

# Stage 1: build riscv-gnu-toolchain
#
# LDFLAGS=-static ensures no shared-lib dependencies survive into the final image.
FROM ubuntu:26.04@sha256:d66b366dac61b575bee2aef07e9c26e8070096fbe84a3d4d3eb0da069b5d76db AS toolchain-builder

ARG DEBIAN_FRONTEND=noninteractive
ARG RISCV_TOOLCHAIN_PREFIX
ARG RISCV_TOOLCHAIN_VERSION
# Parallel jobs for the toolchain build. Defaults to every CPU, lower it if the build runs out of memory.
ARG BUILD_JOBS

RUN apt-get update && apt-get install -y --no-install-recommends \
  autoconf \
  automake \
  autotools-dev \
  bc \
  bison \
  build-essential \
  cmake \
  ca-certificates \
  curl \
  flex \
  gawk \
  gperf \
  git \
  libexpat-dev \
  libglib2.0-dev \
  libgmp-dev \
  libmpc-dev \
  libmpfr-dev \
  libncurses-dev \
  libslirp-dev \
  libtool \
  ninja-build \
  patchutils \
  python3 \
  python3-tomli \
  texinfo \
  zlib1g-dev

RUN git clone --depth 1 --branch "${RISCV_TOOLCHAIN_VERSION}" https://github.com/riscv/riscv-gnu-toolchain /tmp/riscv-gnu-toolchain \
  && cd /tmp/riscv-gnu-toolchain \
  && sed -i 's/c,c++/c/g' Makefile.in \
  && sed -i 's/c,c++,fortran/c/g' Makefile.in \
  && ./configure \
  --prefix="${RISCV_TOOLCHAIN_PREFIX}" \
  --disable-gdb \
  --disable-qemu \
  --disable-linux \
  --disable-nls \
  --enable-strip \
  && GCC_EXTRA_CONFIGURE_FLAGS="\
  --enable-languages=c \
  --disable-gcov \
  --disable-lto \
  --disable-libgomp \
  --disable-libssp \
  --disable-libquadmath \
  --disable-decimal-float \
  --disable-libsanitizer \
  --disable-libvtv \
  --enable-static \
  --disable-shared" \
  BINUTILS_TARGET_FLAGS_EXTRA="--disable-gprof --disable-gprofng" \
  LDFLAGS="-static -static-libgcc -static-libstdc++" \
  make -j"${BUILD_JOBS:-$(nproc)}" \
  && rm -rf /tmp/riscv-gnu-toolchain

# Stage 2: install mise, then use it to install uv (Python) and Ruby, and pre-install the riscv-unified-db Bundler gem,
# and pre-download all Python dependencies via uv sync.
#
# mise reads .mise.toml from the repo to pin exact tool versions.
# We pre-warm both the gem cache and the uv virtualenv here so the first `make` inside the container doesn't need
# network access for Ruby or Python deps.
#
# HOME=/home/shared is used so all caches (mise, uv, udb, etc.) land in a single directory that is copied to the final
# image.
FROM ubuntu:26.04@sha256:d66b366dac61b575bee2aef07e9c26e8070096fbe84a3d4d3eb0da069b5d76db AS mise-fetcher

ARG DEBIAN_FRONTEND=noninteractive

# mise needs curl + ca-certificates to download tools, build-essential is needed for installation of Ruby gems.
RUN apt-get update && apt-get install -y --no-install-recommends \
  ca-certificates \
  curl \
  build-essential \
  && rm -rf /var/lib/apt/lists/*

ENV MISE_YES=1 \
  HOME=/home/shared \
  PATH="/home/shared/.local/bin:${PATH}"

RUN mkdir -p /home/shared

# Install mise itself into ~/.local/bin
RUN curl -fsSL https://mise.jdx.dev/install.sh | sh

# mise and bundler need .mise.toml and the Gemfile(s); uv needs .python-version / pyproject.toml / uv.lock.
COPY \
  .mise.toml \
  .python-version pyproject.toml uv.lock README.md \
  /act4/
# Must be at `deps.bundler.dir` from .mise.toml, otherwise `mise deps` silently skips installing the gems
COPY framework/src/act/data/Gemfile framework/src/act/data/Gemfile.lock /act4/framework/src/act/data/
# Copy files of other workspace members
COPY framework/pyproject.toml /act4/framework/pyproject.toml
COPY framework/src/act/__init__.py /act4/framework/src/act/__init__.py
COPY generators/coverage/pyproject.toml /act4/generators/coverage/pyproject.toml
COPY generators/coverage/src/covergroupgen/__init__.py /act4/generators/coverage/src/covergroupgen/__init__.py
COPY generators/testgen/pyproject.toml /act4/generators/testgen/pyproject.toml
COPY generators/testgen/src/testgen/__init__.py /act4/generators/testgen/src/testgen/__init__.py

# Install uv and Ruby at the versions pinned in .mise.toml
# Pre-install the riscv-unified-db gem into the mise-managed Ruby's gem dir so `bundle install` is a no-op at runtime.
# Pre-download all Python dependencies so `uv sync` is a no-op at runtime.
RUN cd /act4 \
  && mise install \
  && mise deps --skip prek

# Fix permissions so that any user can use it
RUN chmod -R 777 /act4 /home/shared

# Stage 3: final runtime image
FROM ubuntu:26.04@sha256:d66b366dac61b575bee2aef07e9c26e8070096fbe84a3d4d3eb0da069b5d76db AS act4-build

LABEL description="RISC-V Architectural Certification Tests (ACT4) build env"
LABEL org.opencontainers.image.source="https://github.com/riscv/riscv-arch-test"

ARG DEBIAN_FRONTEND=noninteractive
ARG TZ=UTC
ARG RISCV_TOOLCHAIN_PREFIX
ARG SAIL_VERSION

ENV TZ="${TZ}" \
  SAIL_PREFIX=/opt/sail \
  MISE_YES=1 \
  HOME=/home/shared
ENV PATH="${RISCV_TOOLCHAIN_PREFIX}/bin:${SAIL_PREFIX}/bin:/home/shared/.local/bin:${PATH}"

# Runtime-only packages:
#   - make, ca-certificates: drive the ACT4 Makefile
#   - curl: required to fetch the sail-riscv release archive
RUN apt-get update && apt-get install -y --no-install-recommends \
  ca-certificates \
  curl \
  make \
  && rm -rf /var/lib/apt/lists/*

# Fetch and install sail-riscv directly into the final image
RUN SAIL_OS="$(uname -s)" \
  && SAIL_ARCH="$(uname -m)" \
  && mkdir -p "${SAIL_PREFIX}" \
  && curl --location --fail \
  "https://github.com/riscv/sail-riscv/releases/download/${SAIL_VERSION}/sail-riscv-${SAIL_OS}-${SAIL_ARCH}.tar.gz" \
  | tar xz --directory="${SAIL_PREFIX}" --strip-components=1

COPY --from=toolchain-builder "${RISCV_TOOLCHAIN_PREFIX}" "${RISCV_TOOLCHAIN_PREFIX}"
COPY --from=mise-fetcher      /home/shared                /home/shared

# Smoke-test: verify all the binaries landed correctly (runs as root during build, before USER switch)
RUN riscv64-unknown-elf-gcc --version \
  && sail_riscv_sim --version \
  && mise --version

# Default user with ID 1000 matching typical desktop installation
USER ubuntu

WORKDIR /act4

CMD ["/bin/bash"]

FROM act4-build AS act4

COPY --from=mise-fetcher /act4/.venv /act4/.venv
COPY --chmod=777 . /act4
