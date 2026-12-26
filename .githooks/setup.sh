#!/bin/sh
# Run once per clone, before the first commit. Turns on the push check and makes commits Ishaan's.
cd "$(git rev-parse --show-toplevel)" || exit 1
git config core.hooksPath .githooks
git config user.name "Isingla"
git config user.email "64155231+Isingla@users.noreply.github.com"
