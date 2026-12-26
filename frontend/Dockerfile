# Build stage
# node:22 — Node 20 ist seit 2026-04-30 EOL (keine Security-Patches mehr);
# 22 ist LTS. Nur Build-Stage (Runtime-Image ist nginx).
# Audit 2026-12 (R1-A-02/A-08): Patch-Version UND Manifest-Digest gepinnt wie
# backend/Dockerfile — ein unter demselben Tag neu veroeffentlichtes Image
# kommt nie unbemerkt in den Bau. Bump bewusst (Version + Digest, danach
# `docker compose build frontend` + Login-Smoke):
#   docker buildx imagetools inspect node:22.<x.y>-alpine | sed -n 's/^Digest: *//p'
# Stand 2026-12-24: node 22.24.0 (Security-Release 2026-12-07).
FROM node:22.24.0-alpine@sha256:83d923b3c7447fd998cbada9d918d67f64efc7375a104f4ce681f0e8cd496400 AS build

WORKDIR /app

# Copy package files
COPY package*.json ./

# Install dependencies — npm ci (deterministisch, lock-treu): scheitert hart bei
# package.json/lock-Drift statt still eine abweichende Auflösung zu bauen.
RUN npm ci

# Copy source code
COPY . .

# Build application
RUN npm run build

# Production stage
# Pinned to patch version AND manifest-list digest (Projektregel, Paritaet zu
# backend/Dockerfile). Alpine-Sicherheitsupdates erscheinen unter demselben
# Tag — sie kommen damit nur noch mit einer PraxisZeit-Version, die Version
# und Digest hier bewusst anhebt (nicht automatisch via Renovate/Dependabot
# ohne Review). Bump:
#   docker buildx imagetools inspect nginx:<version>-alpine | sed -n 's/^Digest: *//p'
# danach `docker compose build frontend`, `nginx -t` im Image und Login-Smoke,
# dazu ein API-Pfad mit Dateiendung (CLAUDE.md #443).
# 2026-12-24 (Audit R1-A-02): 1.31.9 -> 1.31.11 (u. a. CVE-2026-141128,
# TLS 1.3 + Keepalive; Alpine-Pakete OpenSSL 3.5.10, expat, libxml2, zlib).
FROM nginx:1.31.11-alpine@sha256:25a0ee122bb000ec1286aa01f6dd34c8e01fb1a2c730e723398c513093cdc2c8

# Copy built files
COPY --from=build /app/dist /usr/share/nginx/html

# Copy nginx configuration
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Expose port
EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
