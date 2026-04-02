import argparse
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path


ROOT = Path(__file__).resolve().parent
TRAINER_PATH = ROOT / "train_chchminer_model.py"
APP_MODULE = "app:app"
VENV_PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
FRONTEND_DIR = ROOT / "frontend"


def _python_executable() -> str:
    if VENV_PYTHON.exists():
        return str(VENV_PYTHON)
    return sys.executable


def _npm_executable() -> str:
    return "npm.cmd" if os.name == "nt" else "npm"


def _port_is_open(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.25)
        return sock.connect_ex((host, port)) == 0


def _find_free_port(host: str, preferred_port: int, search_window: int = 20) -> int:
    if not _port_is_open(host, preferred_port):
        return preferred_port

    for candidate in range(preferred_port + 1, preferred_port + search_window + 1):
        if not _port_is_open(host, candidate):
            return candidate

    raise RuntimeError(
        f"No free port found between {preferred_port + 1} and {preferred_port + search_window}."
    )


def _wait_for_health(url: str, timeout_sec: int) -> bool:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as response:
                if response.status == 200:
                    return True
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            time.sleep(0.5)
    return False


def _run_command(command, cwd: Path, env=None) -> int:
    print("Running:", " ".join(command))
    completed = subprocess.run(command, cwd=str(cwd), env=env)
    return int(completed.returncode)


def _add_training_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--tsv", default="data/raw/ChCh-Miner_durgbank-chem-chem.tsv")
    parser.add_argument("--oracle", default="data/knowledge/clinical_knowledge_base.pkl")
    parser.add_argument("--embeddings", default="artifacts/embeddings/medbay_cache_embeddings.pt")
    parser.add_argument("--drugbank-xml", dest="drugbank_xml", default="data/raw/full database.xml")
    parser.add_argument("--output", default="artifacts/models/chchminer_pair_model.pth")
    parser.add_argument("--epochs", type=int, default=14)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--seeds", default="")
    parser.add_argument("--embedding-dim", dest="embedding_dim", type=int, default=64)
    parser.add_argument("--hidden-dim", dest="hidden_dim", type=int, default=128)
    parser.add_argument("--decoder-hidden", dest="decoder_hidden", type=int, default=192)
    parser.add_argument("--dropout", type=float, default=0.2)
    parser.add_argument("--fingerprint-dim", dest="fingerprint_dim", type=int, default=1024)
    parser.add_argument("--batch-size", dest="batch_size", type=int, default=4096)
    parser.add_argument("--weight-decay", dest="weight_decay", type=float, default=1e-5)
    parser.add_argument("--grad-clip", dest="grad_clip", type=float, default=1.0)
    parser.add_argument("--bridge-out", dest="bridge_out", default="artifacts/bridges/chchminer_name_bridge.csv")
    parser.add_argument("--target-loss", dest="target_loss", type=float, default=-1.0)
    parser.add_argument("--patience", type=int, default=8)
    parser.add_argument("--min-delta", dest="min_delta", type=float, default=1e-4)
    parser.add_argument("--hard-negative-ratio", dest="hard_negative_ratio", type=float, default=0.5)
    parser.add_argument("--val-hard-negative-ratio", dest="val_hard_negative_ratio", type=float, default=0.0)
    parser.add_argument("--resume-checkpoint", dest="resume_checkpoint", default="")
    parser.add_argument("--sample-s1", dest="sample_s1", type=int, default=25)
    parser.add_argument("--sample-s2", dest="sample_s2", type=int, default=10)
    parser.add_argument("--graph-traversal", dest="graph_traversal", choices=["bfs", "dfs"], default="bfs")


def _build_train_command(args) -> list[str]:
    python_exe = _python_executable()
    command = [
        python_exe,
        str(TRAINER_PATH),
        "--tsv",
        args.tsv,
        "--oracle",
        args.oracle,
        "--embeddings",
        args.embeddings,
        "--drugbank-xml",
        args.drugbank_xml,
        "--output",
        args.output,
        "--epochs",
        str(args.epochs),
        "--lr",
        str(args.lr),
        "--seed",
        str(args.seed),
        "--seeds",
        args.seeds,
        "--embedding-dim",
        str(args.embedding_dim),
        "--hidden-dim",
        str(args.hidden_dim),
        "--decoder-hidden",
        str(args.decoder_hidden),
        "--dropout",
        str(args.dropout),
        "--fingerprint-dim",
        str(args.fingerprint_dim),
        "--batch-size",
        str(args.batch_size),
        "--weight-decay",
        str(args.weight_decay),
        "--grad-clip",
        str(args.grad_clip),
        "--bridge-out",
        args.bridge_out,
        "--target-loss",
        str(args.target_loss),
        "--patience",
        str(args.patience),
        "--min-delta",
        str(args.min_delta),
        "--hard-negative-ratio",
        str(args.hard_negative_ratio),
        "--val-hard-negative-ratio",
        str(args.val_hard_negative_ratio),
        "--resume-checkpoint",
        args.resume_checkpoint,
        "--sample-s1",
        str(args.sample_s1),
        "--sample-s2",
        str(args.sample_s2),
        "--graph-traversal",
        args.graph_traversal,
    ]
    return command


def _run_train(args) -> int:
    if not TRAINER_PATH.exists():
        print(f"Trainer not found: {TRAINER_PATH}")
        return 2

    command = _build_train_command(args)
    return _run_command(command, cwd=ROOT)


def _run_serve(host: str, port: int, open_browser: bool) -> int:
    python_exe = _python_executable()
    actual_port = _find_free_port(host, port)
    if actual_port != port:
        print(f"Port {port} is busy. Using {actual_port} instead.")

    docs_url = f"http://{host}:{actual_port}/docs"
    if open_browser:
        webbrowser.open(docs_url)

    command = [
        python_exe,
        "-m",
        "uvicorn",
        APP_MODULE,
        "--host",
        host,
        "--port",
        str(actual_port),
    ]
    return _run_command(command, cwd=ROOT)


def _launch_backend_process(host: str, port: int) -> tuple[subprocess.Popen, int]:
    python_exe = _python_executable()
    actual_port = _find_free_port(host, port)
    command = [
        python_exe,
        "-m",
        "uvicorn",
        APP_MODULE,
        "--host",
        host,
        "--port",
        str(actual_port),
    ]
    proc = subprocess.Popen(command, cwd=str(ROOT))
    return proc, actual_port


def _launch_frontend_process(api_base_url: str) -> subprocess.Popen:
    env = os.environ.copy()
    env["REACT_APP_API_BASE_URL"] = api_base_url
    command = [_npm_executable(), "start"]
    return subprocess.Popen(command, cwd=str(FRONTEND_DIR), env=env)


def _run_launch(args) -> int:
    backend_proc = None
    frontend_proc = None

    try:
        backend_proc, backend_port = _launch_backend_process(args.host, args.port)
        api_base_url = f"http://{args.host}:{backend_port}"
        health_url = f"{api_base_url}/health"

        if not _wait_for_health(health_url, args.backend_timeout):
            print(f"Backend failed to start within {args.backend_timeout}s at {health_url}")
            return 1

        print(f"Backend ready at {api_base_url}")

        if args.frontend:
            if not FRONTEND_DIR.exists():
                print(f"Frontend folder not found: {FRONTEND_DIR}")
                return 2

            frontend_proc = _launch_frontend_process(api_base_url)
            print("Frontend starting at http://localhost:3000")

        if args.open_browser:
            if args.frontend:
                webbrowser.open("http://localhost:3000")
            else:
                webbrowser.open(f"{api_base_url}/docs")

        print("Press Ctrl+C to stop the application.")

        while True:
            time.sleep(1.0)

            if backend_proc.poll() is not None:
                print("Backend process exited.")
                return int(backend_proc.returncode or 0)

            if frontend_proc is not None and frontend_proc.poll() is not None:
                print("Frontend process exited.")
                return int(frontend_proc.returncode or 0)

    except KeyboardInterrupt:
        print("Stopping application...")
        return 0
    finally:
        for proc in (frontend_proc, backend_proc):
            if proc is not None and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()


def _run_scan(args) -> int:
    drugs = [token.strip() for token in args.drugs.split(",") if token.strip()]
    if len(drugs) < 2:
        print("Please provide at least two drugs, comma-separated.")
        return 2

    payload = json.dumps({"drugs": drugs}).encode("utf-8")
    url = f"http://{args.host}:{args.port}/scan"
    request = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            body = response.read().decode("utf-8")
            parsed = json.loads(body)
            print(json.dumps(parsed, indent=2))
            return 0
    except urllib.error.URLError as exc:
        print(f"Failed to call {url}: {exc}")
        print("Start backend with: python medbay_onefile_app.py serve")
        return 1


def _run_apk(args) -> int:
    if not FRONTEND_DIR.exists():
        print(f"Frontend folder not found: {FRONTEND_DIR}")
        return 2

    npm_exe = _npm_executable()
    script_name = f"apk:{args.variant}"
    build_rc = _run_command([npm_exe, "run", script_name], cwd=FRONTEND_DIR)
    if build_rc != 0:
        return build_rc

    if args.variant == "release":
        apk_path = FRONTEND_DIR / "android" / "app" / "build" / "outputs" / "apk" / "release" / "app-release.apk"
    else:
        apk_path = FRONTEND_DIR / "android" / "app" / "build" / "outputs" / "apk" / "debug" / "app-debug.apk"

    if apk_path.exists():
        print(f"APK built successfully: {apk_path}")
        if args.open_folder and os.name == "nt":
            os.startfile(str(apk_path.parent))
    else:
        print("Build completed but APK file was not found at expected path.")
        print(f"Checked: {apk_path}")
        return 1

    return 0


def _run_desktop(args) -> int:
    if not FRONTEND_DIR.exists():
        print(f"Frontend folder not found: {FRONTEND_DIR}")
        return 2

    npm_exe = _npm_executable()
    if args.mode == "dev":
        return _run_command([npm_exe, "run", "desktop:dev"], cwd=FRONTEND_DIR)

    build_rc = _run_command([npm_exe, "run", "desktop:build"], cwd=FRONTEND_DIR)
    if build_rc != 0:
        return build_rc

    installer_name = "Medbay-Desktop-0.1.0.exe"
    output_dirs = [ROOT / "dist-desktop", FRONTEND_DIR / "dist-desktop"]
    installer_path = None
    for output_dir in output_dirs:
        candidate = output_dir / installer_name
        if candidate.exists():
            installer_path = candidate
            break

    if installer_path is not None:
        print(f"Desktop installer built: {installer_path}")
        if args.open_folder and os.name == "nt":
            os.startfile(str(installer_path.parent))
        return 0

    print("Desktop build completed, but installer path did not match expected filename.")
    print("Check folders:")
    for output_dir in output_dirs:
        print(" -", output_dir)
    return 1


def parse_args():
    parser = argparse.ArgumentParser(
        description="Medbay single-file application entrypoint (train, serve, launch, apk, desktop, scan)."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    train_parser = subparsers.add_parser("train", help="Train GraphSAGE DDI model artifacts.")
    _add_training_args(train_parser)

    serve_parser = subparsers.add_parser("serve", help="Start backend API only.")
    serve_parser.add_argument("--host", default="127.0.0.1")
    serve_parser.add_argument("--port", type=int, default=8000)
    serve_parser.add_argument("--open-browser", action="store_true")

    launch_parser = subparsers.add_parser(
        "launch",
        help="Start backend and optionally frontend together.",
    )
    launch_parser.add_argument("--host", default="127.0.0.1")
    launch_parser.add_argument("--port", type=int, default=8000)
    launch_parser.add_argument("--backend-timeout", type=int, default=60)
    launch_parser.set_defaults(frontend=True)
    launch_parser.add_argument(
        "--no-frontend",
        dest="frontend",
        action="store_false",
        help="Do not start frontend (backend only).",
    )
    launch_parser.add_argument("--open-browser", action="store_true")

    all_parser = subparsers.add_parser(
        "all",
        help="Train model then launch backend and optionally frontend.",
    )
    _add_training_args(all_parser)
    all_parser.add_argument("--host", default="127.0.0.1")
    all_parser.add_argument("--port", type=int, default=8000)
    all_parser.add_argument("--backend-timeout", type=int, default=60)
    all_parser.set_defaults(frontend=True)
    all_parser.add_argument(
        "--no-frontend",
        dest="frontend",
        action="store_false",
        help="Do not start frontend after training.",
    )
    all_parser.add_argument("--open-browser", action="store_true")

    scan_parser = subparsers.add_parser("scan", help="Call running backend /scan quickly.")
    scan_parser.add_argument("--host", default="127.0.0.1")
    scan_parser.add_argument("--port", type=int, default=8000)
    scan_parser.add_argument(
        "--drugs",
        required=True,
        help="Comma-separated drug names, e.g. 'aspirin,warfarin,ibuprofen'",
    )

    apk_parser = subparsers.add_parser("apk", help="Build Android APK via Capacitor.")
    apk_parser.add_argument("--variant", choices=["debug", "release"], default="debug")
    apk_parser.add_argument("--open-folder", action="store_true")

    desktop_parser = subparsers.add_parser("desktop", help="Run or build Windows desktop app.")
    desktop_parser.add_argument("--mode", choices=["dev", "build"], default="build")
    desktop_parser.add_argument("--open-folder", action="store_true")

    return parser.parse_args()


def main() -> int:
    args = parse_args()

    if args.command == "train":
        return _run_train(args)

    if args.command == "serve":
        return _run_serve(host=args.host, port=args.port, open_browser=args.open_browser)

    if args.command == "launch":
        return _run_launch(args)

    if args.command == "all":
        train_rc = _run_train(args)
        if train_rc != 0:
            return train_rc
        return _run_launch(args)

    if args.command == "scan":
        return _run_scan(args)

    if args.command == "apk":
        return _run_apk(args)

    if args.command == "desktop":
        return _run_desktop(args)

    print(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
