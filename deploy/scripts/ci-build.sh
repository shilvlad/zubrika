#!/usr/bin/env bash
set -euo pipefail
cache="$RUNNER_TEMP/zubrika-build-cache"
mkdir -p "$cache"
# Git tree hashes cover all tracked component files, including Dockerfile and dependency versions.
# Bump the namespace to force refresh of base images or cache policy.
namespace=v2
builder_ready=false
for part in backend frontend; do
  tree=$(git rev-parse "HEAD:$part")
  source="src-$namespace-$tree"
  registry="ghcr.io/shilvlad/zubrika-$part"
  local_image="zubrika-$part:ci"
  reused=false
  if [[ "$PUBLISH" == true ]] && docker pull "$registry:$source"; then
    docker tag "$registry:$source" "$local_image"
    reused=true
    echo "Reused $part: $source"
  else
    if [[ "$builder_ready" == false ]]; then
      docker buildx create --name zubrika-ci --driver docker-container --use
      builder_ready=true
    fi
    opts=(--builder zubrika-ci --pull --load --tag "$local_image" --cache-to "type=local,dest=$cache/$part-new,mode=max")
    if [[ -f "$cache/$part/index.json" ]]; then opts+=(--cache-from "type=local,src=$cache/$part"); fi
    if [[ "$part" == backend ]]; then opts+=(--target runtime); fi
    docker buildx build "${opts[@]}" "$part"
    rm -rf "$cache/$part"
    mv "$cache/$part-new" "$cache/$part"
    echo "Built $part: $source"
  fi
  printf '%s_source=%s\n%s_reused=%s\n' "$part" "$source" "$part" "$reused" >> "$GITHUB_OUTPUT"
done
schema=$(docker run --rm "$BACKEND_IMAGE" python -c 'from alembic.config import Config; from alembic.script import ScriptDirectory; print(ScriptDirectory.from_config(Config("alembic.ini")).get_current_head())')
[[ "$schema" =~ ^[A-Za-z0-9_]+$ ]]
echo "schema=$schema" >> "$GITHUB_OUTPUT"
