#! /usr/bin/env bash

set -e

chmod -R 0777 /opt /pipx

if [ ! -d "$OPENVERSE_PROJECT"/.git ]; then
  printf "Repository not mounted to container!\n"
  exit 1
fi

cd "$OPENVERSE_PROJECT" || exit 1

corepack install

if [ -z "$(n ls 2>/dev/null)" ]; then
  printf "Installing the specific Node JS version required by Openverse frontend\n"
  n install auto
fi

if [[ -n $PNPM_HOME && ! -L $PNPM_BIN ]]; then
  ln -s "$PNPM_HOME" "$PNPM_BIN"
fi
