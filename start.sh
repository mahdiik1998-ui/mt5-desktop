#!/bin/bash
set -x
export DISPLAY=:99
export HOME=/home/user
export WINEPREFIX=/home/user/.wine
export WINEDEBUG=-all
mkdir -p "$HOME"
Xvfb :99 -screen 0 1600x900x24 &
sleep 2
fluxbox &
x11vnc -display :99 -forever -shared -nopw -listen 127.0.0.1 -rfbport 5900 &
websockify --web=/usr/share/novnc 7860 127.0.0.1:5900 &
TERM_EXE=$(find "$HOME/.wine" -iname terminal.exe 2>/dev/null | head -n 1)
if [ -z "$TERM_EXE" ]; then
  wget -O /tmp/mt4setup.exe https://download.mql5.com/cdn/web/metaquotes.ltd/mt4/mt4setup.exe
  wine /tmp/mt4setup.exe /auto || true
  sleep 20
  TERM_EXE=$(find "$HOME/.wine" -iname terminal.exe 2>/dev/null | head -n 1)
fi
if [ -n "$TERM_EXE" ]; then
  wine "$TERM_EXE" &
else
  wine /tmp/mt4setup.exe &
fi
wait
