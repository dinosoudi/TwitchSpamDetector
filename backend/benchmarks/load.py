"""Isolated loopback k6 run. No Twitch credentials, external actions or production schema."""

import argparse
import asyncio
import json
import os
import platform
import secrets
import socket
import subprocess
import sys
from contextlib import asynccontextmanager
from math import ceil
from pathlib import Path
from time import monotonic
from uuid import uuid4

import asyncpg
import httpx
import psutil
import uvicorn
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import Settings
from app.core.db import get_db_session
from app.main import make_app
from app.modules.auth.sessions import SESSION_COOKIE
from app.modules.detection.ml.models import MODELS

ROOT = Path(__file__).resolve().parents[2]
IN_COMPOSE = os.environ.get("BENCHMARK_COMPOSE") == "1"
PG_HOST = "postgres" if IN_COMPOSE else "127.0.0.1"
REDIS_HOST = "redis" if IN_COMPOSE else "127.0.0.1"
DB = f"postgresql://twitch:twitch@{PG_HOST}:5432/twitch_spam_detector_test"
PROFILES = {"deterministic": 12, "stub_ml": 13, "real_ml": 14}
SANCTION_COUNTS = text("""
    SELECT count(*), count(DISTINCT c.message_id)
    FROM sanctions s JOIN moderation_cases c ON c.id = s.case_id
""")


def percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    return round(1000 * sorted(values)[ceil(len(values) * fraction) - 1], 2)


@asynccontextmanager
async def storage(profile):
    schema = "bench_" + uuid4().hex
    admin = await asyncpg.connect(DB)
    await admin.execute(f"CREATE SCHEMA {schema}")
    engine = create_async_engine(
        DB.replace("postgresql:", "postgresql+asyncpg:"),
        connect_args={"server_settings": {"search_path": schema}},
    )
    redis = Redis.from_url(
        f"redis://{REDIS_HOST}:6379/{PROFILES[profile]}", decode_responses=True
    )
    try:
        await admin.execute(f"SET search_path TO {schema}")
        await admin.execute((ROOT / "docs/schema.sql").read_text(encoding="utf-8"))
        yield async_sessionmaker(engine, expire_on_commit=False), redis
    finally:
        await redis.aclose()
        await engine.dispose()
        await admin.execute(f"DROP SCHEMA {schema} CASCADE")
        await admin.close()


def run_k6(env: dict) -> dict:
    result = subprocess.run(
        [
            "k6",
            "run",
            "--quiet",
            "--no-usage-report",
            str(ROOT / "tests/load/messages.js"),
        ],
        capture_output=True,
        text=True,
        env={**os.environ, **env},
        check=False,
    )
    if result.returncode:
        raise RuntimeError(
            f"k6 exited with code {result.returncode}: {result.stderr[-500:]}"
        )
    return json.loads(result.stdout)


async def measure(client, state, profile, seconds, rate, origin, dev_key):
    response = await client.post(
        "/api/v1/dev/session", headers={"X-Dev-Key": dev_key}, json={"profile": profile}
    )
    response.raise_for_status()
    dev = response.json()
    client.headers.update(
        {"Origin": origin, "X-CSRF-Token": dev["account"]["csrf_token"]}
    )
    if profile == "real_ml":
        import torch

        for detector in state.monitoring.ml.detectors:
            await asyncio.to_thread(detector.predict_batch, ["Prueba de calentamiento"])
        if torch.cuda.is_available():
            torch.cuda.reset_peak_memory_stats()
    started = await client.post(
        "/api/v1/monitoring-sessions",
        json={
            "channel_id": dev["channel"]["id"],
            "source": "SIMULATED",
        },
    )
    started.raise_for_status()
    path = "/api/v1/monitoring-sessions/" + started.json()["id"]

    async def stats():
        response = await client.get(path + "/statistics")
        response.raise_for_status()
        return response.json()

    samples = []
    state.monitoring.on_decision = samples.append
    process = psutil.Process()
    process.cpu_percent()
    sampled = []
    start = monotonic()
    load = asyncio.create_task(
        asyncio.to_thread(
            run_k6,
            {
                "RATE": str(rate),
                "SECONDS": str(seconds),
                "TARGET": origin + path + "/messages",
                "ORIGIN_URL": origin,
                "SESSION_COOKIE": client.cookies[SESSION_COOKIE],
                "CSRF": dev["account"]["csrf_token"],
            },
        )
    )
    while not load.done():
        await asyncio.wait({load}, timeout=1)
        sampled.append(
            (
                process.cpu_percent(),
                process.memory_info().rss,
                state.monitoring.queue.qsize(),
            )
        )
    sent = await load
    stop = monotonic()
    before = await stats()
    try:
        await asyncio.wait_for(state.monitoring.queue.join(), 180)
    except TimeoutError:
        print("Drain exceeded 180 seconds", file=sys.stderr)
    end = monotonic()
    final = await stats()
    await client.post(path + "/stop")
    await client.post("/api/v1/auth/logout")
    device = {}
    if profile == "real_ml":
        import transformers

        ml = state.monitoring.ml
        calls = ml.batch_sizes.total()
        device = {
            "batch_size_limit": ml.batch_size,
            "batch_histogram": dict(sorted(ml.batch_sizes.items())),
            "inference_groups": calls,
            "batched_messages": sum(
                n * count for n, count in ml.batch_sizes.items() if n > 1
            ),
            "torch": torch.__version__,
            "transformers": transformers.__version__,
            "device": str(state.monitoring.ml.detectors[0].classifier.device),
            "models": [model.name + "@" + model.revision for model in MODELS],
        }
        if device["device"].startswith("cuda"):
            device.update(
                gpu=torch.cuda.get_device_name(),
                peak_allocated_mib=round(torch.cuda.max_memory_allocated() / 2**20, 1),
                peak_reserved_mib=round(torch.cuda.max_memory_reserved() / 2**20, 1),
            )
    cpu, rss, queue = zip(*sampled, strict=True)
    # Arrival order is preserved by the single worker. Expose transient backlog
    # separately from sustained latency over the whole profile.
    blocks = [
        {
            "first_decision": start_index + 1,
            "count": len(block),
            "p95_ms": percentile(block, 0.95),
        }
        for start_index in range(0, len(samples), rate)
        if (block := samples[start_index : start_index + rate])
    ]
    fields = (
        "messages_received",
        "unique_messages",
        "duplicate_messages",
        "messages_analyzed",
        "processing_errors",
        "ml_skipped_messages",
        "dropped_messages",
        "pending_messages",
        "cases_detected",
        "cases_pending_review",
        "sanctions_simulated",
        "sanctions_real_applied_total",
    )
    return {
        "profile": profile,
        "seconds": seconds,
        "rate_per_min": rate,
        "python": platform.python_version(),
        "os": platform.system(),
        **device,
        "k6": sent,
        "metrics": {key: final[key] for key in fields},
        "timed": len(samples),
        "p50_ms": percentile(samples, 0.50),
        "p95_ms": percentile(samples, 0.95),
        "p99_ms": percentile(samples, 0.99),
        "pending_at_stop": before["pending_messages"],
        "peak_queue_sampled": max(queue),
        "decision_blocks": blocks,
        "drain_seconds": round(end - stop, 3),
        "elapsed_seconds": round(end - start, 3),
        "processed_per_second": round(len(samples) / (end - start), 3),
        "cpu_percent_one_core": round(sum(cpu) / len(cpu), 1),
        "peak_rss_mib": round(max(rss) / 2**20, 1),
    }


async def main(args):
    async with storage(args.profile) as (database, redis):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
            key = secrets.token_urlsafe(32)
            settings = Settings(
                _env_file=None,
                APP_ENVIRONMENT="test",
                dev_key=key,
                app_origin=origin,
                twitch_client_id="",
                twitch_client_secret="",
                twitch_token_key="",
                ml_device=args.device,
                ml_batch_size=args.batch_size,
                ml_toxicity_threshold=0.5,
                ml_promotion_threshold=0.5,
                ml_promotion_variant="original",
            )
            app = make_app(
                settings,
                database,
                redis,
                httpx.MockTransport(lambda _: httpx.Response(403)),
            )

            async def db_dependency():
                async with database() as db:
                    yield db

            app.dependency_overrides[get_db_session] = db_dependency
            server = uvicorn.Server(
                uvicorn.Config(
                    app, log_level="error", access_log=False, proxy_headers=False
                )
            )
            task = asyncio.create_task(server.serve(sockets=[sock]))
            try:
                while not server.started:
                    if task.done():
                        await task
                        raise RuntimeError("Server failed to start")
                    await asyncio.sleep(0.05)
                async with httpx.AsyncClient(
                    base_url=origin, timeout=120, trust_env=False
                ) as client:
                    report = await measure(
                        client,
                        app.state,
                        args.profile,
                        args.seconds,
                        args.rate,
                        origin,
                        key,
                    )
                # Each run owns a fresh schema. Reconcile persisted rows after
                # the timed interval, before storage() drops the schema.
                async with database() as db:
                    rows, messages = (await db.execute(SANCTION_COUNTS)).one()
                report["backend_runtime"] = "compose" if IN_COMPOSE else "host"
                report["persisted_sanctions"] = rows
                report["duplicate_sanctions"] = rows - messages
                output = json.dumps(report, ensure_ascii=False, indent=2)
                if args.output:
                    args.output.write_text(output + "\n", encoding="utf-8")
                print(output)
                metrics = report["metrics"]
                if (
                    metrics["sanctions_real_applied_total"]
                    or report["duplicate_sanctions"]
                    or report["persisted_sanctions"] != metrics["sanctions_simulated"]
                    or metrics["pending_messages"]
                    or metrics["processing_errors"]
                    or metrics["dropped_messages"]
                    or report["k6"]["rejected"]
                    or report["k6"]["duplicates"]
                    or report["k6"]["iterations"] != report["k6"]["accepted"]
                    or report["timed"] != metrics["messages_analyzed"]
                    or metrics["unique_messages"] != metrics["messages_analyzed"]
                    or report["k6"]["dropped_iterations"]
                    or metrics["messages_analyzed"] != report["k6"]["accepted"]
                    or args.profile == "real_ml"
                    and metrics["ml_skipped_messages"]
                ):
                    raise RuntimeError("Incomplete run. Inspect the report.")
            finally:
                server.should_exit = True
                await task


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("profile", choices=PROFILES)
    parser.add_argument("--rate", type=int, default=1000)
    parser.add_argument("--seconds", type=int, default=600)
    parser.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    parser.add_argument("--batch-size", type=int, choices=range(1, 5), default=4)
    parser.add_argument("--output", type=Path)
    asyncio.run(main(parser.parse_args()))
