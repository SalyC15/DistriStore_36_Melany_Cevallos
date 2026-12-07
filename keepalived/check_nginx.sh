#!/bin/sh
# Devuelve 0 si NGINX responde, 1 si no. Keepalived lo ejecuta cada 2 segundos.
if /usr/bin/curl -fsS --max-time 2 http://127.0.0.1/health -o /dev/null
then
    exit 0
else
    exit 1
fi
