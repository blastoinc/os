# Keep the toolchain and host build directory out of the context.
FROM docker.io/library/debian:trixie-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979
ARG TARGETARCH
LABEL org.opencontainers.image.title="Blasto OS CLI" \
      org.opencontainers.image.source="https://github.com/blastoinc/os" \
      org.opencontainers.image.description="Debian 13 userspace and native Blasto OS tools"
COPY --chown=0:0 rootfs/${TARGETARCH}/ /
USER 65534:65534
WORKDIR /tmp
CMD ["/bin/bash"]
