FROM golang:1.22-alpine AS build
WORKDIR /src
COPY go.mod main.go ./
RUN CGO_ENABLED=0 go build -o /aetherops-ingest .
FROM alpine:3.20
COPY --from=build /aetherops-ingest /usr/local/bin/aetherops-ingest
EXPOSE 8090
ENTRYPOINT ["aetherops-ingest"]
