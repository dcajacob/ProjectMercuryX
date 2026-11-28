#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Only include native build products, generated checkpoints and their evidence.
set -euo pipefail
package=$(realpath "$1")
output=$(realpath -m "$2")
repo=$(cd -- "$(dirname -- "$0")/../.." && pwd)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
name=project-mercury-x-3.1-linux-opengl.1-x86_64
bundle="$work/$name"
payload="$bundle/payload"
mkdir -p "$bundle/Native/ci" "$bundle/Native/verification" "$payload/resources/Scenarios" "$payload/qualification" "$payload/licenses"
cp "$repo/Native/install-release.sh" "$bundle/install.sh"
cp "$repo/Native/RELEASE.md" "$bundle/README.md"
cp "$repo/Native/"{stage-assets,verify-install}.py "$bundle/Native/"
cp "$repo/Native/ci/stage-data.sh" "$bundle/Native/ci/"
cp "$repo/Native/verification/runtime_provenance.py" "$bundle/Native/verification/"
cp -a "$package/engine" "$payload/"
cp -a "$package/resources/Modules" "$payload/resources/"
cp -a "$package/resources/Scenarios/Mercury - Native Linux Saves" "$payload/resources/Scenarios/"
cp "$package/qualification/"{results,carpenter-results,launcher-manifest}.json "$payload/qualification/"
cp "$package/licenses/"ProjectMercuryX* "$payload/licenses/"
cp "$bundle/README.md" "$payload/README-MERCURY.md"
mkdir -p "$output"
tar -C "$work" --zstd -cf "$output/$name.tar.zst" "$name"
(cd "$output" && sha256sum "$name.tar.zst" > "$name.tar.zst.sha256")
