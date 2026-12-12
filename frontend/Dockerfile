FROM node:22-alpine AS builder

WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci

COPY evals /app/evals
COPY frontend/ ./

ARG VITE_TASK1_URL=http://127.0.0.1:8001
ARG VITE_TASK2_URL=http://127.0.0.1:8002
ARG VITE_TASK3_URL=http://127.0.0.1:8003
ENV VITE_TASK1_URL=$VITE_TASK1_URL
ENV VITE_TASK2_URL=$VITE_TASK2_URL
ENV VITE_TASK3_URL=$VITE_TASK3_URL

RUN npm run build

FROM nginx:alpine
COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /app/frontend/dist /usr/share/nginx/html
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
