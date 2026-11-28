# syntax=docker/dockerfile:1.7

FROM python:3.12-slim AS liboqs-build

RUN apt-get update \
    && apt-get install --no-install-recommends -y build-essential cmake ninja-build \
    && rm -rf /var/lib/apt/lists/*

# Open Quantum Safe 0.16.0 source archive, with the SHA-256 pinned by MSYS2.
ADD --checksum=sha256:162d5b510518ee5f285f82fa1f16402a885176e818bf1b1a4c3c91c9a2f01eae https://github.com/open-quantum-safe/liboqs/archive/0.16.0/liboqs-0.16.0.tar.gz /tmp/liboqs.tar.gz
RUN mkdir /tmp/liboqs \
    && tar -xzf /tmp/liboqs.tar.gz --strip-components=1 -C /tmp/liboqs \
    && cmake -S /tmp/liboqs -B /tmp/liboqs-build -G Ninja \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/opt/liboqs -DCMAKE_INSTALL_LIBDIR=lib \
        -DBUILD_SHARED_LIBS=ON -DOQS_BUILD_ONLY_LIB=ON -DOQS_DIST_BUILD=ON -DOQS_USE_OPENSSL=OFF \
        '-DOQS_MINIMAL_BUILD=KEM_ml_kem_768;SIG_ml_dsa_65' \
    && cmake --build /tmp/liboqs-build \
    && cmake --install /tmp/liboqs-build \
    && install -D -m 0644 /tmp/liboqs/LICENSE.txt /opt/liboqs/share/LICENSE.txt

FROM python:3.12-slim AS p1-base

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    ORBITALSHIELD_LAB_MODE=disabled \
    ORBITALSHIELD_DB=/var/lib/orbitalshield/backend.sqlite3
WORKDIR /app

COPY requirements.p1.txt ./
RUN python -m pip install --no-cache-dir -r requirements.p1.txt \
    && install -d -o 10001 -g 10001 /var/lib/orbitalshield

COPY main.py .
COPY api/ api/
COPY models/ models/
COPY orchestration/ orchestration/
COPY security/ security/
COPY security_evidence/ security_evidence/
COPY crypto_benchmark/ crypto_benchmark/
COPY data/topology_demo.json data/topology_demo.json

USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM p1-base AS p1-lab
USER root
ENV OQS_INSTALL_PATH=/opt/liboqs LD_LIBRARY_PATH=/opt/liboqs/lib \
    PYTHONPATH=/app/backend:/app ORBITALSHIELD_LAB_MODE=p6
COPY --from=liboqs-build /opt/liboqs/lib/liboqs.so* /opt/liboqs/lib/
COPY --from=liboqs-build /opt/liboqs/share/LICENSE.txt /opt/liboqs/share/LICENSE.txt
COPY requirements.txt requirements.integration.txt requirements.p3.txt ./
RUN python -m pip install --no-cache-dir -r requirements.integration.txt
COPY backend/app/ backend/app/
COPY optimizer/ optimizer/
COPY graph/ graph/
COPY space/ space/
COPY lab/ lab/
COPY validation/ validation/
COPY data/ data/
COPY reports/disclaimers.json reports/
USER 10001:10001
RUN --network=none python -c "import main, oqs; assert oqs.oqs_version() == '0.16.0'; assert 'ML-KEM-768' in oqs.get_enabled_kem_mechanisms(); assert 'ML-DSA-65' in oqs.get_enabled_sig_mechanisms()"

FROM p1-lab AS p1-tests
COPY backend/tests/ backend/tests/
COPY benchmarks/ benchmarks/
COPY tests/ tests/
COPY scripts/ scripts/
COPY fixtures/ fixtures/
COPY reports/examples/ reports/examples/
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]

FROM p1-lab AS backend
