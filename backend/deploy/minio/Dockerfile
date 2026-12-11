FROM golang:1.24-alpine AS builder

RUN apk add --no-cache git

ARG MINIO_RELEASE=RELEASE.2025-10-15T17-29-55Z
ARG MC_RELEASE=RELEASE.2025-08-13T08-35-41Z

ENV CGO_ENABLED=0

RUN git clone --depth 1 --branch "${MINIO_RELEASE}" https://github.com/minio/minio.git /src/minio
WORKDIR /src/minio
RUN --mount=type=cache,target=/go/pkg/mod \
    --mount=type=cache,target=/root/.cache/go-build \
    go build -trimpath -ldflags="-s -w" -o /out/minio .

RUN git clone --depth 1 --branch "${MC_RELEASE}" https://github.com/minio/mc.git /src/mc
WORKDIR /src/mc
RUN --mount=type=cache,target=/go/pkg/mod \
    --mount=type=cache,target=/root/.cache/go-build \
    go build -trimpath -ldflags="-s -w" -o /out/mc .

FROM alpine:3.22 AS runtime
RUN apk add --no-cache ca-certificates
COPY --from=builder /out/mc /usr/bin/mc
COPY --from=builder /src/mc/LICENSE /licenses/mc-LICENSE

FROM runtime AS server
COPY --from=builder /out/minio /usr/bin/minio
COPY --from=builder /src/minio/LICENSE /licenses/minio-LICENSE
EXPOSE 9000 9001
ENTRYPOINT ["minio"]

FROM runtime AS client
ENTRYPOINT ["mc"]
