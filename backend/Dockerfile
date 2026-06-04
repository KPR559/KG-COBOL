FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    git \
    default-jre-headless \
    curl \
    maven \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .

RUN pip install --upgrade pip \
    && pip config set global.trusted-host pypi.org \
    && pip config set global.trusted-host files.pythonhosted.org \
    && pip config set global.trusted-host pypi.python.org \
    && pip install --no-cache-dir \
        --trusted-host pypi.org \
        --trusted-host files.pythonhosted.org \
        -r requirements.txt \
    && pip install --no-cache-dir \
        --trusted-host pypi.org \
        --trusted-host files.pythonhosted.org \
        antlr4-tools truststore

COPY grammars/ grammars/
COPY tools/antlr-4.13.1-complete.jar /opt/antlr/
ENV CLASSPATH="/opt/antlr/antlr-4.13.1-complete.jar:$CLASSPATH"

RUN mkdir -p grammars/generated && \
    java -jar /opt/antlr/antlr-4.13.1-complete.jar \
    -Dlanguage=Python3 \
    -Xexact-output-dir \
    -o grammars/generated \
    grammars/Cobol.g4

COPY tree-sitter-cobol /opt/tree-sitter-cobol

# OpenRewrite (Maven plugin + probe script)
COPY tools/openrewrite/probe-pom.xml /opt/openrewrite/probe-pom.xml
COPY tools/openrewrite/settings.xml /opt/openrewrite/settings.xml
COPY tools/openrewrite/run-rewrite.sh /usr/local/bin/run-rewrite.sh
COPY tools/openrewrite/m2-cache /opt/openrewrite/m2-cache
RUN chmod +x /usr/local/bin/run-rewrite.sh \
    && sed -i 's/\r$//' /usr/local/bin/run-rewrite.sh

COPY . .

ENV PYTHONPATH=/app
ENV HF_HOME=/app/.cache/huggingface
ENV SENTENCE_TRANSFORMERS_HOME=/app/.cache/huggingface
ENV TRANSFORMERS_CACHE=/app/.cache/huggingface
ENV OPENREWRITE_CLI=/usr/local/bin/run-rewrite.sh

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
