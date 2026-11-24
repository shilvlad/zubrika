FROM node:22-bookworm-slim AS build
WORKDIR /app
COPY package.json tsconfig.json index.html ./
RUN npm install --no-audit --no-fund
COPY src/ src/
RUN npm run build
FROM nginx:stable-alpine
LABEL org.opencontainers.image.source="https://github.com/shilvlad/zubrika"
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist/ /usr/share/nginx/html/
EXPOSE 8080
