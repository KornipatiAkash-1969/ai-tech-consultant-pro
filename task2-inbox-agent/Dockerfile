FROM node:22-alpine

WORKDIR /app/task2-inbox-agent
COPY task2-inbox-agent/package*.json ./
RUN npm ci

COPY task2-inbox-agent/ ./
RUN npm run build

ENV HOST=0.0.0.0
ENV TASK2_PORT=8002
EXPOSE 8002
CMD ["node", "dist/server.js"]
