FROM python:3.12-slim
WORKDIR /app
COPY fjordtrace /app/fjordtrace
COPY README.md /app/README.md
RUN mkdir -p /app/out
ENTRYPOINT ["python", "-m", "fjordtrace"]
