FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive WINEPREFIX=/home/user/.wine DISPLAY=:99 HOME=/home/user
RUN dpkg --add-architecture i386 && apt-get update && apt-get install -y wget git curl gnupg2 ca-certificates xvfb x11vnc novnc websockify fluxbox fonts-liberation && mkdir -pm755 /etc/apt/keyrings && wget -O /etc/apt/keyrings/winehq-archive.key https://dl.winehq.org/wine-builds/winehq.key && wget -NP /etc/apt/sources.list.d/ https://dl.winehq.org/wine-builds/ubuntu/dists/noble/winehq-noble.sources && apt-get update && apt-get install -y --install-recommends winehq-stable && rm -rf /var/lib/apt/lists/*
RUN useradd -m user
COPY start.sh /start.sh
RUN chmod +x /start.sh && chown -R user:user /home/user
USER user
WORKDIR /home/user
EXPOSE 7860
CMD ["/start.sh"]
