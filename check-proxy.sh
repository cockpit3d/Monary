#!/bin/bash
set -u
url="${1:-http://185.246.84.210:9491/}"
proxy="${http_proxy:-${HTTP_PROXY:-${all_proxy:-${ALL_PROXY:-}}}}"
if [ -z "$proxy" ]; then echo "Aucun proxy HTTP configure."; exit 2; fi
command -v curl >/dev/null || { echo "curl est requis."; exit 2; }
echo "Test 1 : HTTP normal via le proxy"
curl --proxy "$proxy" --noproxy '' --connect-timeout 5 --max-time 10 --silent --show-error --fail --write-out '\nHTTP=%{http_code}\n' "$url"
http_rc=$?
echo "Test 2 : HTTP CONNECT standard (aucun minage)"
curl --proxy "$proxy" --noproxy '' --proxytunnel --connect-timeout 5 --max-time 10 --silent --show-error --fail --write-out '\nCONNECT=%{http_connect} HTTP=%{http_code}\n' "$url"
connect_rc=$?
echo "HTTP exit=$http_rc ; CONNECT exit=$connect_rc"
if [ "$connect_rc" -ne 0 ]; then
 echo "Tunnel non confirme : ne pas contourner les restrictions du proxy."
 exit 1
fi
echo "CONNECT disponible sur ce service de test. Autorisation du minage a verifier separement."
