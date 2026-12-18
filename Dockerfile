# One container for a hosted demo (Hugging Face Spaces): Postgres, the API and the dashboard behind one port.
# To run the project on your own machine use ./start.sh or docker compose up; see the README.
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend .
# The browser calls /api on the same address, and the dashboard's server passes it on to the API.
ENV NEXT_PUBLIC_API_URL=same-origin API_PROXY=http://127.0.0.1:8000 NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM python:3.12-slim
COPY --from=web /usr/local/bin/node /usr/local/bin/node
RUN pip install --no-cache-dir uv==0.13.13 && useradd -m -u 1000 user
USER user
ENV HOME=/home/user NODE_ENV=production
WORKDIR /home/user/app
COPY --chown=user backend/pyproject.toml backend/uv.lock backend/
RUN cd backend && uv sync --frozen
COPY --chown=user . .
COPY --chown=user --from=web /web/.next/standalone web
COPY --chown=user --from=web /web/.next/static web/.next/static
EXPOSE 7860
CMD ["sh", "scripts/hosted.sh"]
