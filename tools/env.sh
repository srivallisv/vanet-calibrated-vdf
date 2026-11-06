#!/usr/bin/env bash
# tools/env.sh - Environment setup for MSYS2 bash session
export WORKSPACE="/d/VANET_Journal"
export OMNETPP_ROOT=""
export SUMO_HOME="$WORKSPACE/tools/sumo-1.20.0"
export VEINS_ROOT="$WORKSPACE/tools/veins-5.3.1"
export PATH="$SUMO_HOME/bin:$WORKSPACE/tools/omnetpp-6.0.3/bin:$WORKSPACE/.venv/Scripts:$PATH"

if [ -f "$WORKSPACE/tools/omnetpp-6.0.3/setenv" ]; then
    source "$WORKSPACE/tools/omnetpp-6.0.3/setenv" -q
fi

echo "=== VANET Environment Loaded (MSYS2 Bash) ==="
echo "WORKSPACE:    $WORKSPACE"
echo "SUMO_HOME:    $SUMO_HOME"
echo "OMNETPP_ROOT: $__omnetpp_root_dir"
echo "VEINS_ROOT:   $VEINS_ROOT"

