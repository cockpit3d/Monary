#!/bin/bash
cd "$(dirname "$0")"
if [ -f run/launcher.pid ]; then
 p=$(cat run/launcher.pid)
 if [ -r "/proc/$p/cmdline" ] && tr '\0' ' ' <"/proc/$p/cmdline" | grep -q 'src/launch.py' && [ "$(readlink -f "/proc/$p/cwd")" = "$PWD" ]; then kill -TERM "$p"; else echo "Lanceur non trouve"; fi
fi
