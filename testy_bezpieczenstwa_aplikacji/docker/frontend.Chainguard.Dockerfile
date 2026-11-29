# ==============================================================================
# Production Runtime: Chainguard Distroless Nginx (Wolfi OS, non-root UID 65532)
# Brak powłoki (/bin/sh), brak menedżera pakietów apk/apt — 0 znanych luk CVE
# ==============================================================================
FROM cgr.dev/chainguard/nginx:latest AS runtime

USER 65532:65532

COPY --chown=65532:65532 ./frontend /usr/share/nginx/html
COPY --chown=65532:65532 ./docker/nginx.conf /etc/nginx/conf.d/nginx.default.conf

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD ["/usr/sbin/nginx", "-t", "-q"]
