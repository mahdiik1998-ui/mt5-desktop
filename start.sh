#!/bin/bash
set -x
Xvfb :99 -screen 0 1600x900x24 &
sleep 2
fluxbox &
x11vnc -display :99 -forever -shared -nopw -listen 127.0.0.1 -rfbport 5900 &
websockify --web=/usr/share/novnc 7860 127.0.0.1:5900 &
if [ ! -f "$HOME/.wine/drive_c/Program Files/MetaTrader 5/terminal64.exe" ]; then
  wget -O /tmp/mt5setup.exe https://download.mql5.com/cdn/web/metaquotes.ltd/mt5/mt5setup.exe
  wine /tmp/mt5setup.exe /auto || true
  sleep 20
fi
wine "$HOME/.wine/drive_c/Program Files/MetaTrader 5/terminal64.exe" &
wait
