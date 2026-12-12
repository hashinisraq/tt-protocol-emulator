#!/bin/bash
# Regenerates the renamed Step 1 copies from the tag step1-approved and checks them.
set -eu
cd "$(dirname "$0")"
for f in pe_core pe_engine; do
  git show step1-approved:src/$f.v | sed -e 's/\bpe_engine\b/pe_engine_s1/g' -e 's/\bpe_core\b/pe_core_s1/g' > /tmp/${f}_s1.v
  cmp /tmp/${f}_s1.v ${f}_s1.v && echo "${f}_s1.v matches step1-approved"
done
