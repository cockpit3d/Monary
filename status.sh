#!/bin/bash
cd "$(dirname "$0")"
if [ -f run/launcher.pid ]; then ps -p "$(cat run/launcher.pid)" -o pid,stat,etime,comm; else echo "Lanceur inactif"; fi
test ! -f run/miner.log || tail -15 run/miner.log
