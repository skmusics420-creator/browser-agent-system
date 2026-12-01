#!/usr/bin/env bash
# One-time setup for the local AI brain: an open-source model that runs
# on THIS Mac. No account, no API key, no daily limits, works offline.
# Uses the conda (miniforge) already installed on this Mac + llama.cpp.
set -e
cd "$(dirname "$0")"

if ! command -v conda >/dev/null 2>&1; then
  echo "conda was not found in this Terminal."
  echo "Open a fresh Terminal window (you should see (base) at the prompt)"
  echo "and run ./setup-brain.sh again."
  exit 1
fi

echo "Installing llama.cpp into its own environment (one time)..."
conda create -y -n agent-brain -c conda-forge llama.cpp

echo "Checking the brain program actually runs on this Mac..."
if ! conda run -n agent-brain llama-server --version >/dev/null 2>&1; then
  echo
  echo "llama-server installed but would not start on this system."
  echo "Copy everything in this window and send it to Muse — there is a fallback."
  exit 1
fi

echo
echo "Brain installed OK."
echo "Start it with:  ./brain.sh"
echo "(The first start downloads the model itself, about 2 GB, one time.)"
