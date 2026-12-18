#!/usr/bin/env bash
# Publishes the current commit as a Hugging Face Space (Docker). Create an empty Docker Space first, then:
#   scripts/deploy_space.sh https://huggingface.co/spaces/YOUR_NAME/warden
# Git asks for your Hugging Face user name and an access token with write permission.
set -euo pipefail
url="${1:?Give the Space address, such as https://huggingface.co/spaces/YOUR_NAME/warden}"
cd "$(dirname "$0")/.."
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
git archive HEAD | tar -x -C "$tmp"
cd "$tmp"
# Spaces refuse binary files in plain git, and none of these are needed to run the app.
rm -rf docs/demo.mp4 docs/img docs/SPEC.pdf .shots frontend/app/favicon.ico
{ printf -- '---\ntitle: Warden\nemoji: 🛡️\ncolorFrom: blue\ncolorTo: gray\nsdk: docker\napp_port: 7860\npinned: false\n---\n\n'; cat README.md; } > README.new && mv README.new README.md
git init -q -b main
git add -A
git -c user.name="${GIT_AUTHOR_NAME:-warden}" -c user.email="${GIT_AUTHOR_EMAIL:-warden@users.noreply.huggingface.co}" commit -q -m "Warden hosted demo"
git push --force "$url" main
echo "Pushed. The Space builds for a few minutes, then opens at the address shown on its page."
