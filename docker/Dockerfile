# Image with Python + LibreOffice + fonts, ready to generate reports in CI.
FROM python:3.12-slim

# LibreOffice (writer is enough for DOCX->PDF) + fonts for clean chart/text render.
RUN apt-get update && apt-get install -y --no-install-recommends \
        libreoffice-writer \
        fonts-dejavu-core \
        fontconfig \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Default: show help. In CI, override the command with your input/output paths.
ENTRYPOINT ["python", "-m", "jmeter_report"]
CMD ["--help"]
