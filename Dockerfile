# Packs the Linux release binaries, see .github/workflows/release.yml:
#   dist/amd64/bloodhound, dist/arm64/bloodhound and an empty dist/data
# The binary needs only glibc 2.38 or newer (libc and libm), so the base has no shell and no OpenSSL.
FROM gcr.io/distroless/base-nossl-debian13:nonroot@sha256:a6d287ece9070d33e24682f426e24c95f3ee30ca5a5ffc0826d6be87aba0441b
ARG TARGETARCH
LABEL org.opencontainers.image.title="bloodhound" \
      org.opencontainers.image.description="Single-binary OpenTelemetry trace, metric and log viewer (modified fork)" \
      org.opencontainers.image.licenses="MIT"
COPY LICENSE /LICENSE
COPY --chmod=755 dist/${TARGETARCH}/bloodhound /bloodhound
COPY --chown=65532:65532 dist/data /data
USER 65532:65532
VOLUME /data
# 4317 OTLP/gRPC, 4318 OTLP/HTTP and the web UI
EXPOSE 4317 4318
HEALTHCHECK --interval=10s --timeout=3s --start-period=60s --start-interval=1s CMD ["/bloodhound", "query", "health"]
# Options given to `docker run` or as the compose `command` are added to these.
ENTRYPOINT ["/bloodhound", "server", "--listen", "0.0.0.0:4318", "--grpc-listen", "0.0.0.0:4317", "--data", "/data"]
