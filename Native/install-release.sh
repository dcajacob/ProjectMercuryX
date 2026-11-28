#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail
if [[ $# != 1 ]]; then echo "Usage: $0 NEW_INSTALL_DIRECTORY" >&2; exit 2; fi
bundle=$(cd -- "$(dirname -- "$0")" && pwd)
mkdir -p -- "$(dirname -- "$1")"
target=$(realpath -ms -- "$1")
if [[ -e "$target" || -L "$target" ]]; then echo "Destination already exists: $target" >&2; exit 1; fi
work=$(mktemp -d -- "$(dirname -- "$target")/.mercury-install.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/runtime"
bash "$bundle/Native/ci/stage-data.sh" "$work"
cp -a -- "$bundle/payload/." "$work/runtime/"
python3 -B "$bundle/Native/verify-install.py" "$work/runtime"
mv -nT -- "$work/runtime" "$target"
if [[ -d "$work/runtime" ]]; then echo "Destination already exists: $target" >&2; exit 1; fi
printf 'Installed Project Mercury X. Open the launcher with %q\n' "$target/launch-orbiter"
