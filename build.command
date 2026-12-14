#!/bin/zsh
set -eu
cd "$(dirname "$0")"
engine="/Applications/Godot.app"
test -x "$engine/Contents/MacOS/Godot"
version=$("$engine/Contents/MacOS/Godot" --version)
[[ "$version" == 4.8.* ]] || { echo "Godot 4.8 gerekli"; exit 1; }
./native.command
export PYINSTALLER_CONFIG_DIR="$PWD/build/pyinstaller-cache"
release="dist/1.5.2"
app="$release/AquaSim Studio.app"
.venv/bin/pyinstaller --noconfirm --distpath "$release" --workpath build/package "AquaSim Studio.spec"
mkdir -p "$app/Contents/Helpers"
cp -cR "$engine" "$app/Contents/Helpers/Godot.app"
codesign --force --sign - --timestamp=none "$app"
codesign --verify --strict --deep "$app"
