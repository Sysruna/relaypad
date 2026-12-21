FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN useradd --create-home --uid 1000 relaypad
WORKDIR /app
COPY pyproject.toml requirements.txt ./
COPY relaypad ./relaypad
RUN pip install --no-cache-dir --no-deps .
USER relaypad
EXPOSE 8794
CMD ["relaypad", "serve", "--host", "0.0.0.0", "--port", "8794"]
