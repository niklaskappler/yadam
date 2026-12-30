FROM node:26-bookworm-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
# npm skips the compiler without an error if its download fails, so check that it is there.
RUN npm ci --no-audit --no-fund && npx --no-install tsc --version
COPY . .
ENV NEXT_TELEMETRY_DISABLED=1
RUN npx next build && npm prune --omit=dev --no-audit --no-fund && rm -rf .next/cache node_modules/@next/swc-*

FROM node:26-bookworm-slim
RUN apt-get update \
  && apt-get install -y --no-install-recommends python3 libarchive-tools \
  && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY --from=build /app/package.json /app/next.config.mjs ./
COPY --from=build /app/node_modules ./node_modules
COPY --from=build /app/.next ./.next
COPY --from=build /app/public ./public
COPY --from=build /app/scripts ./scripts
COPY --from=build /app/server ./server
RUN mkdir -p /data && chown node:node /data
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
  YADAM_BIND=0.0.0.0 YADAM_PORT=8765 YADAM_ARCHIVE=/data/library YADAM_INPUT=/data/input
USER node
VOLUME /data
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=6s --start-period=30s \
  CMD ["node", "-e", "fetch('http://127.0.0.1:8765/api/health').then((r) => process.exit(r.ok ? 0 : 1), () => process.exit(1))"]
CMD ["node", "scripts/run-local.mjs", "start"]
