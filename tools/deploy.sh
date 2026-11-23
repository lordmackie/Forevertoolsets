#!/bin/sh
# Link (or with --copy, copy) the addon into the WoW Forever AddOns folder.
#   tools/deploy.sh            symlink: edits show up after /reload
#   tools/deploy.sh --copy     plain copy, if the client ignores symlinked addons
# Override the game folder with WOW_FOREVER_DIR=/path/to/_forever_
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
SRC="$ROOT/addon/ForeverToolset"
GAME=${WOW_FOREVER_DIR:-"/Applications/World of Warcraft/_forever_"}
DEST="$GAME/Interface/AddOns/ForeverToolset"

[ -d "$GAME/Interface/AddOns" ] || { echo "AddOns folder not found: $GAME/Interface/AddOns" >&2; exit 1; }

if [ -L "$DEST" ]; then rm "$DEST"
elif [ -e "$DEST" ]; then rm -rf "$DEST"
fi

if [ "${1:-}" = "--copy" ]; then
  cp -R "$SRC" "$DEST"
  echo "Copied to $DEST"
else
  ln -s "$SRC" "$DEST"
  echo "Linked $DEST -> $SRC"
fi
echo "New or renamed .toc files need a full client restart; Lua edits only need /reload."
