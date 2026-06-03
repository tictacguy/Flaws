FROM python:3.12-slim

# System deps: ffmpeg, Node.js 20, Chromium for Playwright
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg curl gnupg ca-certificates \
    && curl -fsSL https://deb.nodesource.com/setup_20.x | bash - \
    && apt-get install -y nodejs \
    && apt-get clean && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Python deps
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Install Playwright Chromium
RUN python -m playwright install chromium --with-deps

# Node deps for Remotion — use package.json only (no lock file) to ensure exact versions
COPY flaws-remotion/package.json ./flaws-remotion/
RUN cd flaws-remotion && npm install --legacy-peer-deps --no-package-lock

# Copy source
COPY . .

# Volumes for output
VOLUME ["/app/videos"]

CMD ["python", "bot.py"]
