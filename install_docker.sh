#!/usr/bin/env bash
# Install Docker if it is missing, start it, and wait until it is ready.
# macOS uses Docker Desktop (via Homebrew); Linux uses Docker Engine.
set -euo pipefail

docker_ready() { docker info >/dev/null 2>&1; }

if command -v docker >/dev/null 2>&1 && docker_ready; then
  printf 'Docker is already installed and running (%s).\n' "$(docker --version)"
  exit 0
fi

case "$(uname -s)" in
  Darwin)
    if [ ! -d /Applications/Docker.app ] && ! command -v docker >/dev/null 2>&1; then
      if ! command -v brew >/dev/null 2>&1; then
        printf 'Homebrew was not found. Install it from https://brew.sh and run this script again,\n' >&2
        printf 'or install Docker Desktop from https://docs.docker.com/desktop/setup/install/mac-install/\n' >&2
        exit 1
      fi
      printf 'Installing Docker Desktop with Homebrew...\n'
      brew install --cask docker
    fi
    printf 'Starting Docker Desktop. On first start, accept its terms in the Docker window.\n'
    open -a Docker
    ;;
  Linux)
    if ! command -v docker >/dev/null 2>&1; then
      printf 'Installing Docker Engine with the official script from get.docker.com (needs sudo)...\n'
      installer="$(mktemp)"
      trap 'rm -f -- "$installer"' EXIT
      curl -fsSL https://get.docker.com -o "$installer"
      sudo sh "$installer"
    fi
    if command -v systemctl >/dev/null 2>&1; then
      sudo systemctl enable --now docker
    fi
    if ! id -nG "$USER" | tr ' ' '\n' | grep -qx docker; then
      sudo usermod -aG docker "$USER"
      printf '\nAdded %s to the docker group. Sign out and back in (or run: newgrp docker),\n' "$USER"
      printf 'then check with: docker run --rm hello-world\n'
      exit 0
    fi
    ;;
  *)
    printf 'Unsupported system. On Windows, run install_docker.ps1 in PowerShell.\n' >&2
    exit 1
    ;;
esac

printf 'Waiting for Docker to start'
for _ in $(seq 1 90); do
  if docker_ready; then
    printf '\nDocker is ready (%s).\n' "$(docker --version)"
    exit 0
  fi
  printf '.'
  sleep 2
done
printf '\nDocker did not become ready within 3 minutes. Open Docker Desktop, finish any\n' >&2
printf 'prompts it shows, and run this script again.\n' >&2
exit 1
