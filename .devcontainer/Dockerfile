FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive WINEPREFIX=/home/user/.wine DISPLAY=:99 HOME=/home/user
RUN dpkg --add-architecture i386 && apt-get update && apt-get install -y --no-install-recommends wine64 wine32:i386 xvfb x11vnc novnc websockify wget ca-certificates fluxbox procps && rm -rf /var/lib/apt/lists/*
RUN useradd -m -u 1000 user
COPY start.sh /start.sh
RUN chmod +x /start.sh && chown -R user:user /home/user
USER user
WORKDIR /home/user
EXPOSE 7860
CMD ["/start.sh"]
