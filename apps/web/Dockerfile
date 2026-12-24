# Multi-stage CSR SPA build + unprivileged Nginx runtime (ADR 0016, ADR 0020, ADR 0024).
# Production builds default to PUBLIC_TURNSTILE_MODE=live and fail closed if PUBLIC_TURNSTILE_SITE_KEY is absent.
FROM node:22.24.0-alpine@sha256:83d923b3c7447fd998cbada9d918d67f64efc7375a104f4ce681f0e8cd496400 AS build
WORKDIR /build

RUN corepack enable && corepack prepare pnpm@10.28.0 --activate

COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

COPY index.html rsbuild.config.ts tsconfig.json ./
COPY public ./public
COPY scripts ./scripts
COPY src ./src

ARG PUBLIC_TURNSTILE_MODE=live
ARG PUBLIC_TURNSTILE_SITE_KEY=
ENV PUBLIC_API_MOCK=false \
    PUBLIC_TURNSTILE_MODE=${PUBLIC_TURNSTILE_MODE} \
    PUBLIC_TURNSTILE_SITE_KEY=${PUBLIC_TURNSTILE_SITE_KEY}

RUN pnpm build && pnpm check:dist

FROM nginxinc/nginx-unprivileged:1.30.6-alpine@sha256:f5116ed4606f3eb015dd4a8e28cb9b351476dc0ad4bc6e9f93b19cec130cdf03 AS runtime

COPY --from=build --chown=101:101 /build/dist /usr/share/nginx/html
COPY --chown=101:101 deploy/security-headers.conf /etc/nginx/snippets/llm-security-headers.conf

EXPOSE 8080

HEALTHCHECK --interval=5s --timeout=3s --start-period=5s --retries=6 \
    CMD wget -qO- http://127.0.0.1:8080/healthz >/dev/null || exit 1
