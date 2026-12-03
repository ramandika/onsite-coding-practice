# Local harness images for qwello-exam (this machine uses Docker for everything).
# Exam-day plan still uses uv + venv directly — these images are only the local harness.
#
# Targets: test-runner (default, pytest + http event sim)
#          ocpp-sim     (adds ocpp + websockets for the OCPP charge-point variant)
# syntax=docker/dockerfile:1
FROM python:3.12-slim AS base
WORKDIR /app

FROM base AS test-runner
# deps pinned to match pyproject.toml (rebuild when pyproject changes)
RUN pip install --no-cache-dir --no-compile \
    fastapi uvicorn pytest httpx pytest-asyncio freezegun
CMD ["python", "-m", "pytest", "-q"]

FROM test-runner AS ocpp-sim
RUN pip install --no-cache-dir --no-compile \
    ocpp==2.2.0 websockets==17.4
CMD ["python"]
