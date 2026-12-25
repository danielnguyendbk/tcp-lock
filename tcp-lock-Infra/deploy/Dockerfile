FROM node:22-alpine AS web-build
WORKDIR /src/frontend
ARG VITE_TCP_LOCK_DOOR_ID=DOOR-HW-001
ENV VITE_TCP_LOCK_DOOR_ID=$VITE_TCP_LOCK_DOOR_ID
COPY tcp-lock-Frontend/package.json tcp-lock-Frontend/package-lock.json ./
RUN npm ci
COPY tcp-lock-Frontend/ ./
RUN npm run build:api

FROM caddy:2-alpine AS caddy-bin

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY --from=caddy-bin /usr/bin/caddy /usr/bin/caddy

WORKDIR /app/backend
COPY tcp-lock-Backend/requirements.lock ./requirements.lock
RUN pip install --no-cache-dir -r requirements.lock
COPY tcp-lock-Backend/ ./
COPY --from=web-build /src/frontend/dist-api /app/web
COPY tcp-lock-Infra/caddy/Caddyfile /etc/caddy/Caddyfile
COPY tcp-lock-Infra/deploy/entrypoint.sh /app/entrypoint.sh
RUN sed -i 's/\r$//' /app/entrypoint.sh /etc/caddy/Caddyfile \
    && chmod +x /app/entrypoint.sh

EXPOSE 8080
ENTRYPOINT ["/app/entrypoint.sh"]

