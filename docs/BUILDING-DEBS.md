# Building Cockpit Mountain Debian packages

This guide builds Cockpit core and every active Cockpit module in the
`plugins/` project index, plus the packaged starter-kit example. It targets
Ubuntu 26.04 amd64. `vendor/houston-common` is a build dependency used by the
workspace packages; it is not a separately installable Cockpit module.

## 1. Clone and install the build tools

Clone the parent repository and its recursive submodules:

```sh
git clone --recurse-submodules https://github.com/averyfreeman/cockpit-mountain.git
cd cockpit-mountain
git submodule update --init --recursive
```

The parent uses `vendor/houston-common`. Cockpit core also needs its pinned
`cockpit/vendor/{beipack,ferny,systemd_ctypes}` sources and the separate
`cockpit/node-cache` npm dependency cache. They are registered as nested
submodules so the recursive clone fetches the versions that match the checked
in Cockpit source. `cockpit/test/reference` is used for browser screenshot
tests and is not required for package builds.

Install the native build and Debian packaging dependencies:

```sh
sudo apt-get update
sudo apt-get install \
  build-essential git autoconf automake autopoint gettext libtool pkgconf \
  dpkg-dev debhelper devscripts fakeroot lintian asciidoctor dh-python \
  glib-networking libcrypt-dev libglib2.0-dev libgnutls28-dev \
  libjson-glib-dev libkrb5-dev libpam0g-dev libpolkit-agent-1-dev \
  libsystemd-dev systemd-dev zlib1g-dev esbuild nodejs python3 python3-pip \
  python3-setuptools python3-wheel jq file
```

The repository requires Node.js 24 or newer and pins pnpm 12.9.1. Use a Node
distribution that provides both `node` and the Debian `nodejs` package at 24 or
newer, then activate the pinned pnpm release:

```sh
node --version
corepack enable
corepack prepare pnpm@12.9.1 --activate
pnpm --version
```

`node --version` must report at least `v24`, and `pnpm --version` must report
`12.9.1`. If the distribution's `nodejs` package is older, install a newer
Node.js package source before continuing so that `dpkg-buildpackage` can also
satisfy Cockpit's `nodejs` build dependency.

## 2. Build the workspace and Cockpit core

Install the locked workspace dependencies and build the Node packages:

```sh
pnpm install --frozen-lockfile
pnpm run build
```

The root `pnpm check` command runs the workspace suites and the Cockpit core
Oxlint and Stylelint commands documented in `cockpit/HACKING.md`.

The root build compiles the Houston Common CSS, library, and UI packages before
building workspace projects. Static modules without a build script are shipped
from their checked-in runtime files.

Cockpit core is the only Autotools project. Its Autotools input is
`cockpit/configure.ac`; its build rules are in `Makefile.am` files, including
fragments under `cockpit/src/`, `cockpit/pkg/`, and other core directories.
`cockpit/Makefile.am` includes those fragments into one top-level Makefile, so
do not run `autogen.sh` in each subdirectory. From the repository root:

```sh
cd cockpit
PKG_CONFIG=/usr/bin/pkg-config ./autogen.sh --prefix=/usr
make -j"$(nproc)"
cd ..
```

`PKG_CONFIG` should point to the system `pkg-config`/`pkgconf` binary for a
native Ubuntu build. The parent helper exports `/usr/bin/pkg-config` by
default for both Cockpit configure and its Debian build, while honoring an
explicit `PKG_CONFIG` value.

`autogen.sh` runs `autoreconf`, producing `configure`, `Makefile.in`, and
Autotools helper files. The subsequent configure step writes the core
`Makefile` and generated helper scripts. Plugin projects use pnpm scripts or
their own checked-in Makefiles; they do not share Cockpit core's Autotools
generation step.

## 3. Build the `.deb` files

The root command performs the recursive submodule update, frozen pnpm install,
workspace build, Cockpit core configure/build, and package builds in sequence:

```sh
./tools/build-debs-all --quick
```

Omit `--quick` to let Debian package rules run their check phases. `--quick`
sets `DEB_BUILD_OPTIONS=nocheck` for the existing `make-debs` wrappers. It does
not skip the workspace production builds.

Cockpit core uses its upstream `tools/make-debs` and `dpkg-buildpackage`
workflow. The Machines, Podman, starter-kit, Sensors, and Docker Compose
`tools/make-debs` entrypoints use `tools/deb-packages.json` to package the
bundles produced by the pnpm workspace. The remaining active modules use the
same metadata-driven builder through `tools/build-debs-all`.

For Cockpit core packaging, the root helper temporarily replaces the pnpm
workspace's `cockpit/node_modules` with a symlink to the pinned
`cockpit/node-cache` submodule. This lets the upstream `make-dist` script
create the runtime Node archive and Debian copyright data. It restores the
workspace's pnpm-managed `node_modules` and any existing `package-lock.json`
after the core packages finish.

To build individual packages directly:

```sh
./cockpit/tools/make-debs --quick
./plugins/cockpit-machines/tools/make-debs --quick
./plugins/cockpit-podman/tools/make-debs --quick
./examples/cockpit-starter-lessons/tools/make-debs --quick
./plugins/cockpit-sensors/tools/make-debs --quick
./plugins/cockpit-podman-docker-compose/tools/make-debs --quick
python3 tools/make-module-deb.py --all \
  --exclude-project plugins/cockpit-machines \
  --exclude-project plugins/cockpit-podman \
  --exclude-project examples/cockpit-starter-lessons \
  --exclude-project plugins/cockpit-sensors \
  --exclude-project plugins/cockpit-podman-docker-compose --quick
```

The last command builds the modules handled by the shared package metadata. It
excludes the five projects already built by the dedicated wrappers above.

The upstream wrappers leave artifacts in their project directories. The shared
builder does the same. `tools/build-debs-all` writes a tab-separated inventory
to `build/debs/manifest.tsv` with package name, version, architecture, and
relative artifact path. Cockpit core creates several binary packages from one
source build; most module builds create one package.

## 4. Versioning and build environment

Tagged projects keep their existing tag-derived versions, and projects with an
explicit package or module version keep that value. This parent repository has
no release tags, so an untagged package without an explicit version uses
`0+git<shortsha>`; a dirty tracked checkout adds `.dirty`. This keeps core's
`make-dist` tarball name parseable by `cockpit/tools/make-debs` and gives the
plugin Makefiles a Debian-valid version instead of the old placeholder `1`.

Normal Ubuntu builds use the system compiler and libraries discovered through
pkg-config. No custom library path is required:

- `PKG_CONFIG` selects the pkg-config-compatible executable. Use the system
  `pkgconf` default unless cross-compiling or using a custom toolchain.
- `PKG_CONFIG_PATH` adds directories containing custom `.pc` files. Cockpit's
  `make-dist` sets its own mock path for its temporary source-tree configure.
- `PKG_CONFIG_LIBDIR` and `PKG_CONFIG_SYSROOT_DIR` are for isolated
  cross-compilation sysroots; do not set them for a native Ubuntu build.
- `LD_LIBRARY_PATH` is only needed to run binaries against libraries in a
  private prefix. Cockpit's core Debian package step clears it so
  `dpkg-shlibdeps` resolves the host's packaged libraries.
- `NODE_PATH` is left alone when set. Otherwise the root helper adds Debian's
  multiarch Node module directory when present, so a newer Node binary outside
  `/usr/bin` can still load the system `esbuild` package used by Cockpit's
  Debian build.
- `CPPFLAGS`, `CFLAGS`, and `LDFLAGS` can pass custom include or linker flags;
  they are not needed with the listed Ubuntu development packages.
- `PREFIX=/usr` selects the system installation layout. Packaging scripts
  stage files under temporary roots; they do not install packages on the host.
- `DEB_BUILD_OPTIONS=nocheck` skips Debian check phases. The `--quick` flag
  sets this for the upstream wrappers. `-j$(nproc)` is supplied by those
  wrappers for parallel package builds.
- The workspace build uses `NODE_ENV=production` where its module build
  scripts require it. Set `NODE_OPTIONS=--max-old-space-size=8192` only if a
  local JavaScript build runs out of memory.

## 5. Inspect the results

Review the generated package list and check every package's control fields and
payload:

```sh
column -ts $'\t' build/debs/manifest.tsv
while IFS=$'\t' read -r package version architecture path; do
  [ "$package" = Package ] && continue
  dpkg-deb --info "$path"
  dpkg-deb --contents "$path"
done < build/debs/manifest.tsv
```

Run `lintian` on all packages when reviewing their Debian metadata:

```sh
tail -n +2 build/debs/manifest.tsv |
  while IFS=$'\t' read -r package version architecture path; do
    lintian "$path"
  done
```

The core build also emits a `cockpit-ws-dbgsym` `.ddeb` and dpkg build metadata
under the root `tmp/` directory; the `.ddeb` is a debug-symbol package and is
not included in the 33-package `.deb` manifest.

Generated `.deb` files and the manifest are ignored build artifacts. This
workflow builds packages locally; it does not install them or publish an apt
repository.
