"""Reproducible Phase 2 & Phase 5 AI Benchmark (Model/Runtime + Baseline vs Optimized)."""

from __future__ import annotations

import json
import os
import statistics
import time
from pathlib import Path

import cv2
import numpy as np
import psutil

from tcp_lock_ai.camera import VideoFileCamera
from tcp_lock_ai.config import ASSETS_DIR, MODELS_DIR, AIConfig
from tcp_lock_ai.detectors import (
    FacePipeline,
    MediaPipePersonDetector,
    YOLOXPersonDetector,
)
from tcp_lock_ai.pipeline import EdgeAIWorker


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, round((len(ordered) - 1) * pct)))
    return round(ordered[idx], 2)


def run_detector_comparison(frame_limit: int = 60) -> list[dict]:
    cap = cv2.VideoCapture(str(ASSETS_DIR / "videos" / "vtest.avi"))
    frames: list[np.ndarray] = []
    while len(frames) < frame_limit:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(f)
    cap.release()
    proc = psutil.Process(os.getpid())
    specs = [
        (
            "YOLOX-FP32 (onnxruntime, 4t)",
            MODELS_DIR / "object_detection_yolox_2022nov.onnx",
            lambda: YOLOXPersonDetector(
                MODELS_DIR / "object_detection_yolox_2022nov.onnx",
                runtime="onnxruntime",
                conf_threshold=0.45,
                cpu_threads=4,
            ),
        ),
        (
            "YOLOX-FP32 (opencv_dnn)",
            MODELS_DIR / "object_detection_yolox_2022nov.onnx",
            lambda: YOLOXPersonDetector(
                MODELS_DIR / "object_detection_yolox_2022nov.onnx",
                runtime="opencv_dnn",
                conf_threshold=0.45,
            ),
        ),
        (
            "YOLOX-INT8BQ (opencv_dnn)",
            MODELS_DIR / "object_detection_yolox_2022nov_int8bq.onnx",
            lambda: YOLOXPersonDetector(
                MODELS_DIR / "object_detection_yolox_2022nov_int8bq.onnx",
                runtime="opencv_dnn",
                conf_threshold=0.45,
            ),
        ),
        (
            "MPPersonDet-224 (opencv_dnn)",
            MODELS_DIR / "person_detection_mediapipe_2023mar.onnx",
            lambda: MediaPipePersonDetector(
                MODELS_DIR / "person_detection_mediapipe_2023mar.onnx",
                conf_threshold=0.50,
            ),
        ),
    ]
    rows: list[dict] = []
    for label, model_path, builder in specs:
        rss0 = proc.memory_info().rss / (1024 * 1024)
        t0 = time.perf_counter()
        det = builder()
        det.warmup()
        cold_ms = (time.perf_counter() - t0) * 1000.0
        lats: list[float] = []
        counts: list[int] = []
        peak_rss = rss0
        cpu0 = proc.cpu_times()
        wt0 = time.perf_counter()
        for f in frames:
            ds, ms = det.detect(f)
            lats.append(ms)
            counts.append(len(ds))
            peak_rss = max(peak_rss, proc.memory_info().rss / (1024 * 1024))
        wall_s = max(1e-6, time.perf_counter() - wt0)
        cpu1 = proc.cpu_times()
        cpu_pct = ((cpu1.user - cpu0.user + cpu1.system - cpu0.system) / wall_s) * 100.0
        rows.append(
            {
                "name": label,
                "model_mb": round(model_path.stat().st_size / (1024 * 1024), 2),
                "frames": len(frames),
                "cold_start_ms": round(cold_ms, 1),
                "avg_latency_ms": round(statistics.mean(lats), 2),
                "p50_latency_ms": round(statistics.median(lats), 2),
                "p95_latency_ms": _percentile(lats, 0.95),
                "effective_fps": round(len(frames) / wall_s, 2),
                "avg_detections": round(statistics.mean(counts), 2),
                "peak_ram_mb": round(peak_rss, 1),
                "ram_delta_mb": round(peak_rss - rss0, 1),
                "process_cpu_pct": round(cpu_pct, 1),
            }
        )
    return rows


def run_baseline_vs_optimized(video_frames: int = 80) -> dict:
    """Compares continuous Baseline inference vs event-driven Optimized pipeline over identical video."""
    proc = psutil.Process(os.getpid())
    video_path = ASSETS_DIR / "videos" / "vtest.avi"

    # 1) Baseline: YOLOX on every frame continuously, no motion gate, larger queue
    det = YOLOXPersonDetector(
        MODELS_DIR / "object_detection_yolox_2022nov.onnx",
        runtime="onnxruntime",
        conf_threshold=0.45,
        cpu_threads=4,
    )
    det.warmup()
    cam_base = VideoFileCamera(video_path, target_size=(640, 480), loop=False)
    cam_base.open()
    base_lats: list[float] = []
    base_counts: list[int] = []
    base_rss: list[float] = []
    cpu0 = proc.cpu_times()
    wt0 = time.perf_counter()
    processed = 0
    while processed < video_frames:
        fr = cam_base.read()
        if fr is None:
            break
        ds, ms = det.detect(fr.image)
        base_lats.append(ms)
        base_counts.append(len(ds))
        base_rss.append(proc.memory_info().rss / (1024 * 1024))
        processed += 1
    base_wall = max(1e-6, time.perf_counter() - wt0)
    cpu1 = proc.cpu_times()
    cam_base.close()
    del det
    import gc

    gc.collect()
    baseline = {
        "mode": "Baseline (continuous full-frame every frame)",
        "frames_total": processed,
        "frames_inferred": processed,
        "inference_skip_rate_pct": 0.0,
        "avg_inference_latency_ms": round(statistics.mean(base_lats), 2),
        "p50_latency_ms": round(statistics.median(base_lats), 2),
        "p95_latency_ms": _percentile(base_lats, 0.95),
        "effective_stream_fps": round(processed / base_wall, 2),
        "avg_person_count": round(statistics.mean(base_counts), 2),
        "peak_ram_mb": round(max(base_rss), 1),
        "avg_ram_mb": round(statistics.mean(base_rss), 1),
        "process_cpu_pct": round(((cpu1.user - cpu0.user + cpu1.system - cpu0.system) / base_wall) * 100.0, 1),
        "total_cpu_time_s": round((cpu1.user - cpu0.user) + (cpu1.system - cpu0.system), 3),
    }

    # 2) Optimized: Event-driven EdgeAIWorker (IDLE motion gate + ROI + adaptive FPS + active session segment)
    cfg = AIConfig(
        ai_enabled=True,
        person_detection_enabled=True,
        loitering_enabled=True,
        tailgating_enabled=True,
        idle_fps=2.0,
        active_fps=10.0,
        frame_queue_size=1,
    )
    cam_opt = VideoFileCamera(video_path, target_size=(640, 480), loop=False)
    cam_opt.open()
    worker = EdgeAIWorker(cfg, camera=cam_opt)
    worker._ensure_models()
    # Focus ROI on central pedestrian corridor so outer periphery isn't continuously woken
    worker.configure_geometry(roi=(0.20, 0.25, 0.80, 0.90), virtual_line=((0.20, 0.58), (0.80, 0.58)))
    # Simulate 10Hz incoming camera pace with event-driven skipping & active-session burst
    opt_lats: list[float] = []
    opt_rss: list[float] = []
    inferred_steps = 0
    cpu2 = proc.cpu_times()
    wt1 = time.perf_counter()
    for step in range(video_frames):
        if step == 40:
            worker.activate_access_session("bench-sess", expected_entries=1, window_seconds=4.0)
        fr = cam_opt.read()
        if fr is None:
            break
        worker.buffer.push(fr)
        prev_inf = len(worker._infer_times)
        m = worker.step_once(force_infer=False)
        if len(worker._infer_times) > prev_inf:
            inferred_steps += 1
            opt_lats.append(worker._latencies[-1])
        opt_rss.append(m.ram_mb)
        time.sleep(0.10)  # simulate real-time 10 FPS camera cadence
    opt_wall = max(1e-6, time.perf_counter() - wt1)
    cpu3 = proc.cpu_times()
    cam_opt.close()

    optimized = {
        "mode": "Optimized (ROI + motion gate + adaptive FPS 2->10Hz + latest buffer)",
        "frames_total": video_frames,
        "frames_inferred": inferred_steps,
        "inference_skip_rate_pct": round((1.0 - inferred_steps / max(1, video_frames)) * 100.0, 1),
        "avg_inference_latency_ms": round(statistics.mean(opt_lats), 2) if opt_lats else 0.0,
        "p50_latency_ms": round(statistics.median(opt_lats), 2) if opt_lats else 0.0,
        "p95_latency_ms": _percentile(opt_lats, 0.95) if opt_lats else 0.0,
        "effective_stream_fps": round(video_frames / opt_wall, 2),
        "dropped_frames": worker.buffer.dropped_frames,
        "peak_ram_mb": round(max(opt_rss), 1) if opt_rss else 0.0,
        "avg_ram_mb": round(statistics.mean(opt_rss), 1) if opt_rss else 0.0,
        "process_cpu_pct": round(((cpu3.user - cpu2.user + cpu3.system - cpu2.system) / opt_wall) * 100.0, 1),
        "total_cpu_time_s": round((cpu3.user - cpu2.user) + (cpu3.system - cpu2.system), 3),
    }

    # 3) Face 1:1 Verification benchmark across real open-source portraits
    fp = FacePipeline(
        MODELS_DIR / "face_detection_yunet_2023mar.onnx",
        MODELS_DIR / "face_recognition_sface_2021dec.onnx",
        min_face_px=30,
        min_blur_var=15.0,
    )
    fp.warmup()
    lena = cv2.imread(str(ASSETS_DIR / "images" / "lena.jpg"))
    messi = cv2.imread(str(ASSETS_DIR / "images" / "messi5.jpg"))
    sdemo = cv2.imread(str(ASSETS_DIR / "images" / "sface_demo.jpg"))
    sdemo_left = sdemo[:, : sdemo.shape[1] // 2]

    t_lena = fp.extract(lena)
    t_messi = fp.extract(messi)
    t_demo = fp.extract(sdemo_left)

    positive_pairs = [
        fp.verify(cv2.convertScaleAbs(lena, alpha=1.15, beta=10), [t_lena.embedding]),
        fp.verify(cv2.GaussianBlur(lena, (3, 3), 0.6), [t_lena.embedding]),
        fp.verify(cv2.convertScaleAbs(sdemo_left, alpha=0.85, beta=-12), [t_demo.embedding]),
        fp.verify(cv2.convertScaleAbs(messi, alpha=1.1, beta=5), [t_messi.embedding]),
    ]
    negative_pairs = [
        fp.verify(sdemo_left, [t_lena.embedding]),
        fp.verify(lena, [t_demo.embedding]),
        fp.verify(messi, [t_lena.embedding]),
        fp.verify(sdemo_left, [t_messi.embedding]),
    ]
    face_metrics = {
        "yuNet_mb": round((MODELS_DIR / "face_detection_yunet_2023mar.onnx").stat().st_size / (1024 * 1024), 2),
        "sFace_mb": round((MODELS_DIR / "face_recognition_sface_2021dec.onnx").stat().st_size / (1024 * 1024), 2),
        "positive_samples": len(positive_pairs),
        "positive_accepted": sum(1 for r in positive_pairs if r.matched),
        "frr": round(sum(1 for r in positive_pairs if not r.matched) / len(positive_pairs), 4),
        "negative_samples": len(negative_pairs),
        "false_accepted": sum(1 for r in negative_pairs if r.matched),
        "far": round(sum(1 for r in negative_pairs if r.matched) / len(negative_pairs), 4),
        "avg_verify_latency_ms": round(statistics.mean([r.latency_ms for r in positive_pairs + negative_pairs]), 2),
    }
    return {"baseline": baseline, "optimized": optimized, "face_verification": face_metrics}


def main() -> None:
    report = {
        "detectors": run_detector_comparison(50),
        "pipeline_comparison": run_baseline_vs_optimized(80),
    }
    out = Path(__file__).resolve().parents[2] / "benchmark_results.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
