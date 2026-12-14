#!/bin/zsh
set -eu
cd "$(dirname "$0")"
godot="/Applications/Godot.app/Contents/MacOS/Godot"
if [[ ! -x "$godot" ]]; then godot="$PWD/Godot.app/Contents/MacOS/Godot"; fi
if [[ ! -x "$godot" ]]; then echo "Godot 4.8 bulunamadı."; exit 1; fi
exec "$godot" --path "$PWD/godot" --rendering-method mobile --audio-driver Dummy res://Preview.tscn
