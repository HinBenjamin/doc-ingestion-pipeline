#!/usr/bin/env bash
# Proves the image builds a corpus with no network at all.
# Usage: deploy/check-offline.sh <public.pdf> <interne.pdf> [image]
set -euo pipefail
public_pdf=$1 interne_pdf=$2 image=${3:-doc-ingestion-pipeline:1.1.0}
docker run --rm --network none --entrypoint sha256sum "$image" -c --quiet /models.sha256 \
  || { echo "ÉCHEC : modèles abîmés dans l'image, la recharger (docker load)"; exit 1; }
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/inbox/public" "$work/inbox/interne" "$work/published"
cp "$public_pdf" "$work/inbox/public/"
cp "$interne_pdf" "$work/inbox/interne/"
chmod 777 "$work/published"  # temporary folder: the container user (uid 10001) must write in it
docker run --rm --network none -v "$work/inbox:/inbox:ro" -v "$work/published:/published" "$image"
test -s "$work/published/current/corpus.jsonl" || { echo "ÉCHEC : pas de corpus"; exit 1; }
grep -q '"published": true' "$work/published/status.json" || { echo "ÉCHEC : status.json sans published: true"; exit 1; }
echo "OK : corpus produit sans réseau ($(wc -l < "$work/published/current/corpus.jsonl") passages)"
