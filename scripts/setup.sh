#!/usr/bin/env sh
# Create .venv and install requirements.txt on POSIX systems.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"

recreate=0
index_url=""
skip_upgrade=0

usage() {
    echo "Usage: sh scripts/setup.sh [--recreate] [--index-url URL] [--skip-pip-upgrade]"
}

while [ "$#" -gt 0 ]; do
    case "$1" in
        --recreate) recreate=1 ;;
        --skip-pip-upgrade) skip_upgrade=1 ;;
        --index-url)
            [ "$#" -ge 2 ] || { usage >&2; exit 2; }
            index_url=$2
            shift
            ;;
        -h|--help) usage; exit 0 ;;
        *) usage >&2; exit 2 ;;
    esac
    shift
done

case "$index_url" in
    ""|http://*|https://*|file://*) ;;
    *) echo "[setup] ERROR: --index-url must start with https://, http://, or file://." >&2; exit 2 ;;
esac

if [ "$recreate" -eq 1 ] && [ -d .venv ]; then
    echo "[setup] Removing the existing .venv (requested by --recreate)..."
    rm -rf -- .venv
fi

runtime_probe="from PySide6 import QtCore, QtGui, QtWidgets; import paho.mqtt.client, numpy, pandas, matplotlib; print('RUNTIME_OK')"
compatible_probe='import sys; raise SystemExit(0 if sys.version_info >= (3, 10) and sys.maxsize > 2**32 else 1)'

if [ -x .venv/bin/python ]; then
    if ! .venv/bin/python -c "$compatible_probe" >/dev/null 2>&1; then
        echo "[setup] ERROR: existing .venv uses an incompatible Python. Rerun with --recreate." >&2
        exit 1
    fi
    if .venv/bin/python -c "$runtime_probe" >/dev/null 2>&1; then
        echo "[setup] Existing .venv is already runnable. No packages will be downloaded, installed, upgraded, or removed."
        command -v mosquitto >/dev/null 2>&1 || echo "[setup] Mosquitto was not found. Install Eclipse Mosquitto 2.x on the Broker host for MQTT."
        exit 0
    fi
    echo "[setup] Reusing .venv; it needs missing Python packages."
else
    runnable=""
    if [ -n "${PYTHON:-}" ]; then
        if "$PYTHON" -c "$runtime_probe" >/dev/null 2>&1; then runnable=$PYTHON; fi
    else
        for candidate in python3.11 python3.12 python3.13 python3.14 python3.10 python3; do
            if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c "$runtime_probe" >/dev/null 2>&1; then
                runnable=$candidate
                break
            fi
        done
    fi
    if [ -n "$runnable" ]; then
        echo "[setup] Existing $runnable is already runnable. Reusing its packages; nothing will be downloaded or installed."
        "$runnable" -m venv --system-site-packages --without-pip .venv
        if ! .venv/bin/python -c "$runtime_probe" >/dev/null 2>&1; then
            echo "[setup] ERROR: the lightweight .venv could not reuse existing packages." >&2
            exit 1
        fi
        echo "[setup] Environment ready. Existing runnable packages were reused without installing anything."
        exit 0
    fi

    python_cmd=""
    if [ -n "${PYTHON:-}" ]; then
        if command -v "$PYTHON" >/dev/null 2>&1 && "$PYTHON" -c "$compatible_probe" >/dev/null 2>&1; then python_cmd=$PYTHON; fi
    else
        for candidate in python3.11 python3.12 python3.13 python3.14 python3.10 python3; do
            if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c "$compatible_probe" >/dev/null 2>&1; then
                python_cmd=$candidate
                break
            fi
        done
    fi
    if [ -z "$python_cmd" ]; then
        echo "[setup] ERROR: no existing 64-bit Python 3.10 or newer was found. Setup never downloads or installs Python itself." >&2
        exit 1
    fi
    echo "[setup] No runnable environment found. Creating .venv with existing $python_cmd; only Python packages will be installed."
    "$python_cmd" -m venv .venv
fi

pip_install() {
    if [ -n "$index_url" ]; then
        .venv/bin/python -m pip install --disable-pip-version-check --no-input "$@" --index-url "$index_url"
    else
        .venv/bin/python -m pip install --disable-pip-version-check --no-input "$@"
    fi
}

if [ "$skip_upgrade" -eq 0 ]; then
    echo "[setup] Updating pip inside .venv..."
    pip_install --upgrade pip
fi

echo "[setup] Installing project dependencies from requirements.txt..."
pip_install --prefer-binary -r requirements.txt
echo "[setup] Checking installed package consistency..."
.venv/bin/python -m pip check
echo "[setup] Verifying imports..."
.venv/bin/python -c "from PySide6 import QtCore, QtGui, QtWidgets; import paho.mqtt.client, numpy, pandas, matplotlib, PyInstaller; print('IMPORTS_OK')"

if command -v mosquitto >/dev/null 2>&1; then
    echo "[setup] Mosquitto found: $(command -v mosquitto)"
else
    echo "[setup] Mosquitto was not found. Install Eclipse Mosquitto 2.x on the Broker host for MQTT."
fi
echo "[setup] OK. Activate with: . .venv/bin/activate"
