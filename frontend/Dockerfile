FROM node:22-alpine AS builder

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

# Build mode is selected explicitly; map settings come from the backend at runtime.
COPY . .

ARG VITE_DEMO_MODE="false"
ENV VITE_DEMO_MODE=$VITE_DEMO_MODE \
    VITE_API_BASE_URL=/api
RUN npm run build


FROM nginx:1.27-alpine

# The official image renders /etc/nginx/templates/*.template with envsubst on
# start. Secret routing keys are managed by the backend.
COPY nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY --from=builder /app/dist /usr/share/nginx/html

ENV BACKEND_URL=http://backend:8000

EXPOSE 80
