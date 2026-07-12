# Dockerfile for the NestJS API.
FROM node:22-alpine
WORKDIR /app
COPY package.json ./
RUN npm install --omit=dev=false --include=dev
COPY tsconfig.json ./
COPY src ./src
RUN npx tsc -p tsconfig.json
ENV PORT=3000
EXPOSE 3000
CMD ["node", "dist/main.js"]
