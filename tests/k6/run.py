"""Run isolated k6 profiles sequentially and preserve each run's evidence."""

import argparse
import json
import os
import platform
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from time import monotonic

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[1] / "backend"
PROFILES = {"deterministic": 100, "stub_ml": None, "real_ml": 2000}


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("Se requiere un entero positivo")
    return number


def describe(data):
    metrics = data["metrics"]
    sent = data["k6"]
    limit = PROFILES[data["profile"]]
    target = "Sin umbral (diagnóstico)"
    if limit:
        p95 = data["p95_ms"]
        result = (
            "Sin datos"
            if p95 is None
            else "Cumple"
            if p95 <= limit
            else "Supera el límite"
        )
        target = f"{result} (objetivo ≤ {limit} ms)"
    rows = [
        (
            "Iteraciones / aceptadas / analizadas",
            f"{sent['iterations']} / {sent['accepted']} / {metrics['messages_analyzed']}",
        ),
        (
            "Rechazadas / duplicadas / iteraciones perdidas",
            f"{sent['rejected']} / {sent['duplicates']} / {sent['dropped_iterations']}",
        ),
        (
            "Errores / descartados / pendientes finales",
            f"{metrics['processing_errors']} / {metrics['dropped_messages']} / {metrics['pending_messages']}",
        ),
        (
            "p50 / p95 / p99 (ms)",
            f"{data['p50_ms']} / {data['p95_ms']} / {data['p99_ms']}",
        ),
        ("Comparación de p95", target),
        ("Mensajes por segundo con drenaje", data["processed_per_second"]),
        (
            "Tiempo medido / drenaje (s)",
            f"{data['elapsed_seconds']} / {data['drain_seconds']}",
        ),
        (
            "Cola máxima muestreada / pendientes al terminar el envío",
            f"{data['peak_queue_sampled']} / {data['pending_at_stop']}",
        ),
        (
            "CPU media (% de un núcleo) / RAM máxima (MiB)",
            f"{data['cpu_percent_one_core']} / {data['peak_rss_mib']}",
        ),
        (
            "Casos / pendientes de revisión",
            f"{metrics['cases_detected']} / {metrics['cases_pending_review']}",
        ),
        (
            "Sanciones simuladas / reales",
            f"{metrics['sanctions_simulated']} / {metrics['sanctions_real_applied_total']}",
        ),
    ]
    if "duplicate_sanctions" in data:
        rows.append(
            (
                "Sanciones guardadas / duplicadas por mensaje",
                f"{data['persisted_sanctions']} / {data['duplicate_sanctions']}",
            )
        )
    if data["profile"] == "real_ml":
        rows.extend(
            [
                ("Límite de mensajes por lote", data["batch_size_limit"]),
                ("Grupos enviados a ambos modelos", data["inference_groups"]),
                ("Mensajes en lotes de dos o más", data["batched_messages"]),
                (
                    "Tamaño → grupos",
                    ", ".join(f"{k} → {v}" for k, v in data["batch_histogram"].items()),
                ),
                ("Dispositivo", data.get("gpu", data["device"])),
                ("VRAM máxima asignada (MiB)", data.get("peak_allocated_mib", "N/D")),
                ("Mensajes sin inferencia completa", metrics["ml_skipped_messages"]),
            ]
        )
    return "| Métrica | Resultado |\n|---|---|\n" + "".join(
        f"| {name} | {value} |\n" for name, value in rows
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES)
    parser.add_argument("--seconds", type=positive, default=600)
    parser.add_argument("--rate", type=positive, default=1000)
    parser.add_argument("--device", choices=["cuda", "cpu"], default="cuda")
    parser.add_argument("--batch-size", type=int, choices=range(1, 5), default=4)
    args = parser.parse_args()
    profiles = [args.profile] if args.profile else list(PROFILES)
    try:
        version = subprocess.check_output(["k6", "version"], text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        parser.error("Comprueba que k6 esté instalado y disponible en PATH")

    folder = HERE / "resultados" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    report = folder / "informe.md"
    print(f"Informe: {report}", flush=True)
    start = monotonic()
    full = not args.profile and args.seconds == 600 and args.rate == 1000
    backend_runtime = (
        "Docker Compose"
        if os.environ.get("BENCHMARK_COMPOSE") == "1"
        else "Equipo local"
    )
    title = "Tres perfiles de 10 minutos" if full else "Ejecución personalizada"
    report.write_text(
        f"# Carga sintética con k6 · {title}\n\nInicio {now()}\n\n"
        f"- {args.rate} mensajes/min durante {args.seconds} s por perfil\n"
        f"- Perfiles previstos: {', '.join(profiles)}\n"
        f"- Límite de mensajes por lote de ML: {args.batch_size}\n"
        f"- {platform.system()} · Python {platform.python_version()} · {version}\n"
        f"- Backend de pruebas: {backend_runtime}\n"
        f"- Dispositivo para ML real: {args.device if 'real_ml' in profiles else 'No aplica'}\n\n"
        "API local aislada, PostgreSQL de pruebas y Redis. Tráfico simulado sin Twitch. "
        "La latencia mide desde la entrada al manejador hasta la decisión, incluida la cola. "
        "La comparación de p95 cubre solo esta muestra. El código de salida indica "
        "si el lanzador completó la ejecución y concilió los contadores.\n",
        encoding="utf-8",
    )
    status = "Interrumpida"
    with report.open("a", encoding="utf-8") as evidence:
        try:
            for index, profile in enumerate(profiles, 1):
                output = folder / f"{profile}.json"
                print(
                    f"[{index}/{len(profiles)}] {profile} · {now()} · {args.seconds} s",
                    flush=True,
                )
                evidence.write(f"\n## {profile}\n\nInicio {now()}\n\n")
                evidence.flush()
                clock = monotonic()
                result = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "benchmarks.load",
                        profile,
                        "--rate",
                        str(args.rate),
                        "--seconds",
                        str(args.seconds),
                        "--device",
                        args.device,
                        "--batch-size",
                        str(args.batch_size),
                        "--output",
                        str(output),
                    ],
                    env={**os.environ, "HF_HUB_OFFLINE": "1", "ML_DEVICE": args.device},
                    cwd=BACKEND,
                    check=False,
                )
                elapsed = monotonic() - clock
                evidence.write(
                    f"Fin {now()} · {elapsed:.2f} s totales · Código {result.returncode}\n\n"
                )
                if output.exists():
                    data = json.loads(output.read_text(encoding="utf-8"))
                    evidence.write(
                        f"[Datos originales]({output.name})\n\n{describe(data)}"
                    )
                if result.returncode or not output.exists():
                    status = f"Falló {profile}. Revisa la salida de la terminal."
                    return result.returncode or 1
            status = "Ejecución finalizada"
            return 0
        finally:
            summary = (
                f"{status} · {now()} · {monotonic() - start:.2f} s de tiempo total"
            )
            evidence.write(f"\n## Cierre\n\n{summary}\n")
            print(f"{summary}\nInforme: {report}")


if __name__ == "__main__":
    sys.exit(main())
