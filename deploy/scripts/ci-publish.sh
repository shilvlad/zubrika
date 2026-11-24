#!/usr/bin/env bash
set -euo pipefail
for part in backend frontend; do
  case "$part" in
    backend) source=$BACKEND_SOURCE; reused=$BACKEND_REUSED ;;
    frontend) source=$FRONTEND_SOURCE; reused=$FRONTEND_REUSED ;;
  esac
  registry="ghcr.io/shilvlad/zubrika-$part"
  image="$registry:$GITHUB_SHA"
  docker tag "zubrika-$part:ci" "$image"
  docker push "$image"
  digest=$(docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$image" | grep -E "^$registry@sha256:[a-f0-9]{64}$" | head -1)
  [[ "$digest" =~ ^ghcr\.io/shilvlad/zubrika-$part@sha256:[a-f0-9]{64}$ ]]
  if [[ "$reused" != true ]]; then
    docker tag "$image" "$registry:$source"
    docker push "$registry:$source"
  fi
  echo "$part=$digest" >> "$GITHUB_OUTPUT"
  printf -- '- %s: %s (reused: %s)\n' "$part" "$digest" "$reused" >> "$GITHUB_STEP_SUMMARY"
done
