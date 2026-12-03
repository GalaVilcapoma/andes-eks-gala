FROM node:22-alpine AS builder
WORKDIR /src
COPY package.json build.js index.html styles.css app.js ./
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.27-alpine AS runtime
COPY --from=builder /src/dist/ /usr/share/nginx/html/
COPY nginx.conf /etc/nginx/nginx.conf
EXPOSE 8080
