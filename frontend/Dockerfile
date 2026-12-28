# Development only: the production build is static and is deployed on Vercel.
FROM node:24.24.0-trixie-slim AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

FROM node:24.24.0-trixie-slim
WORKDIR /app
# Owned by the node user because Vite writes its cache inside node_modules.
COPY --from=deps --chown=node:node /app/node_modules ./node_modules
COPY . .
USER node
EXPOSE 5173
# Vite is started without npm, so that it receives the stop signal itself.
CMD ["node", "node_modules/vite/bin/vite.js", "--host", "--port", "5173", "--strictPort"]
