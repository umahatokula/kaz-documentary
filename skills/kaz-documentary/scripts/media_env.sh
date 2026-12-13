# One shared Python environment for every media project on this Mac:
# DocuFilm, Kaz Documentary and NaijaRecap (trending-recap). It lives in ~/.venvs/media.
# Python 3.13, because Blender's bpy module needs exactly 3.13.
# Need a new package? Add it to MEDIA_PKGS in EVERY copy of this file (same text everywhere), then run any launcher.
MEDIA_ENV="$HOME/.venvs/media"
MEDIA_PKGS=(bpy opencv-python-headless numpy pillow "rembg[cpu]" faster-whisper yt-dlp)
MEDIA_CHECK="import bpy, cv2, PIL, numpy, rembg, faster_whisper"

media_python() {   # prints the shared python's path, creating or completing the environment first if needed
  export PATH="$HOME/.local/bin:$HOME/.homebrew/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
  if ! "$MEDIA_ENV/bin/python" -c "$MEDIA_CHECK" >/dev/null 2>&1; then
    echo "Setting up the shared media Python in $MEDIA_ENV (one time for all projects)..." >&2
    command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh >&2
    export PATH="$HOME/.local/bin:$PATH"
    [ -x "$MEDIA_ENV/bin/python" ] || uv venv --python 3.13 "$MEDIA_ENV" >&2 || return 1
    uv pip install --python "$MEDIA_ENV/bin/python" "${MEDIA_PKGS[@]}" >&2 || return 1
  fi
  echo "$MEDIA_ENV/bin/python"
}
