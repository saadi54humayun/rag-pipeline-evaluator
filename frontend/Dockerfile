# Frontend Dockerfile for RAG Pipeline Evaluator
# React/Vite Application with Nginx

# ============ Build Stage ============
FROM node:20-alpine AS builder

# Set working directory
WORKDIR /app

# Copy package files
COPY package*.json ./

# Install dependencies
RUN npm ci

# Copy source code
COPY . .

# Build argument for API URL (empty lets app use host-aware runtime fallback)
ARG VITE_API_BASE=
ENV VITE_API_BASE=$VITE_API_BASE

# Build the application
RUN npm run build

# ============ Production Stage ============
FROM nginx:alpine AS production

# Copy custom nginx configuration
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Copy built assets from builder stage
COPY --from=builder /app/dist /usr/share/nginx/html

# Expose port
EXPOSE 80

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD wget --no-verbose --tries=1 --spider http://localhost/ || exit 1

# Start Nginx
CMD ["nginx", "-g", "daemon off;"]
