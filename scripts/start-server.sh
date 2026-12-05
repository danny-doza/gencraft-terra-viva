#!/bin/bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
# Java 21 is required for Minecraft 1.21.1. Respect an explicitly chosen JAVA_HOME.
if [[ -z "${JAVA_HOME:-}" && "$(uname)" == Darwin ]]; then
  export JAVA_HOME="$(/usr/libexec/java_home -v 21)"
fi
if [[ -n "${JAVA_HOME:-}" ]]; then export PATH="$JAVA_HOME/bin:$PATH"; fi
java_version="$(java -version 2>&1 | head -n 1)"
if [[ ! "$java_version" =~ \"21[\"\.] ]]; then
  echo "Java 21 is required. Current Java: $java_version" >&2
  echo 'On macOS run: export JAVA_HOME=$(/usr/libexec/java_home -v 21)' >&2
  exit 1
fi
server_args=(libraries/net/neoforged/neoforge/*/unix_args.txt)
if [[ ! -f "${server_args[0]}" ]]; then
  java -jar neoforge-installer.jar --installServer
fi
exec bash run.sh nogui "$@"
