#!/usr/bin/env bash
# Copy only the SDK packages used by this mod into a fresh Blood workspace.
set -euo pipefail
: "${MARROW_SDK:?Set MARROW_SDK to the Marrow 0.3.26 SDK}"
root="$(cd "$(dirname "$0")/.." && pwd)"
scratch="$(mktemp -d)"
trap 'rm -rf -- "$scratch"' EXIT
mkdir -p "$scratch/mod"
cp -R "$root"/mod/{*.blood,src,tests} "$scratch/mod/"
sed -i 's|"marrow.blood"|"mod/marrow.blood"|' "$scratch/mod/package.blood"
{
    echo 'Workspace { members: ['
    for dep in core/{abi_vtable,bcfg,math,pack,prim,wire} engine/theme game/{ai,combat,content,resource} sdk; do
        mkdir -p "$scratch/deps/$(dirname "$dep")"
        cp -R "$MARROW_SDK/packages/$dep" "$scratch/deps/$dep"
        printf '    "deps/%s",\n' "$dep"
    done
    echo '    "mod"'
    echo '] }'
} > "$scratch/workspace.blood"
cd "$scratch"
blood check weather_changer --db "$scratch/db"
blood lint weather_changer --db "$scratch/db"
blood test weather_changer --db "$scratch/db" "$@"
