# --- dev: Vite dev server with /api proxied to the backend (docker-compose) ---
FROM node:24-alpine AS dev
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
EXPOSE 5173
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]

# --- build ---
FROM dev AS build
RUN npm run build

# --- prod: static files behind nginx, /api proxied to the backend ---
FROM nginx:1.30-alpine AS prod
# Security updates the base image doesn't have yet (no new packages).
RUN apk upgrade --no-cache
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
