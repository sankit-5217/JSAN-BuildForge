"""Celery tasks for build execution and management."""
import asyncio
import json
import os
import shutil
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from celery import Celery, shared_task
from celery.utils.log import get_task_logger

from app.core.celery_app import celery_app
from app.core.config import settings
from app.core.database import get_db_context
from app.models import Build, BuildStatus, BuildLog, Artifact, ArtifactType
from app.services.storage import storage_service
from app.websocket.manager import ws_manager

logger = get_task_logger(__name__)


def run_async(coro):
    """Run an async function in a sync context."""
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(coro)


def send_log(build_id: str, sequence: int, level: str, message: str, is_sensitive: bool = False):
    """Send a log message via WebSocket and save to DB."""
    log = BuildLog(
        build_id=build_id,
        sequence=sequence,
        level=level,
        message=message,
        is_sensitive=is_sensitive,
    )

    # Save to DB
    async def save_log():
        async with get_db_context() as db:
            db.add(log)
            await db.commit()

    run_async(save_log())

    # Send via WebSocket
    log_msg = {
        "sequence": sequence,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "level": level,
        "message": message,
        "is_sensitive": is_sensitive,
    }
    run_async(ws_manager.send_log(build_id, log_msg))


def update_build_status(build_id: str, status: BuildStatus, **kwargs):
    """Update build status in database."""
    async def update():
        async with get_db_context() as db:
            build = await db.get(Build, build_id)
            if build:
                build.status = status
                for key, value in kwargs.items():
                    setattr(build, key, value)
                await db.commit()

    run_async(update())


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def execute_build(self, build_id: str):
    """Execute a build on a worker."""
    logger.info(f"Starting build execution for {build_id}")

    # Get build details
    async def get_build():
        async with get_db_context() as db:
            return await db.get(Build, build_id)

    build = run_async(get_build())
    if not build:
        logger.error(f"Build {build_id} not found")
        return

    try:
        update_build_status(build_id, BuildStatus.RUNNING, started_at=datetime.now(timezone.utc))
        send_log(build_id, 1, "INFO", f"Build #{build.number} started on worker")

        # Create temporary workspace
        with tempfile.TemporaryDirectory() as workspace:
            send_log(build_id, 2, "INFO", f"Workspace: {workspace}")

            # Clone repository
            send_log(build_id, 3, "INFO", "Cloning repository...")
            repo_url = build.project.repository_url
            if repo_url:
                # Use credentials if available
                clone_url = _inject_credentials(repo_url, build.project)
                result = _run_command(
                    ["git", "clone", "--branch", build.branch, "--depth", "1", clone_url, workspace],
                    build_id,
                    start_seq=4,
                )
                if result.returncode != 0:
                    raise Exception(f"Git clone failed: {result.stderr}")

            # Checkout specific commit if provided
            if build.commit_sha:
                send_log(build_id, 10, "INFO", f"Checking out commit {build.commit_sha[:8]}...")
                result = _run_command(
                    ["git", "checkout", build.commit_sha],
                    build_id,
                    start_seq=11,
                    cwd=workspace,
                )
                if result.returncode != 0:
                    raise Exception(f"Git checkout failed: {result.stderr}")

            # Detect framework and run build
            framework = build.project.framework or _detect_framework(workspace)
            send_log(build_id, 20, "INFO", f"Detected framework: {framework}")

            artifacts = _run_framework_build(framework, build, workspace, build_id)

            # Upload artifacts
            send_log(build_id, 90, "INFO", "Uploading artifacts...")
            artifact_records = _upload_artifacts(build, artifacts, build_id)

            # Update build with version info
            if artifact_records:
                first_artifact = artifact_records[0]
                update_build_status(
                    build_id,
                    BuildStatus.SUCCESS,
                    finished_at=datetime.now(timezone.utc),
                    version_name=first_artifact.version_name,
                    version_code=first_artifact.version_code,
                )
            else:
                update_build_status(
                    build_id,
                    BuildStatus.SUCCESS,
                    finished_at=datetime.now(timezone.utc),
                )

            send_log(build_id, 100, "INFO", "Build completed successfully!")

    except Exception as e:
        logger.exception(f"Build {build_id} failed: {e}")
        send_log(build_id, 999, "ERROR", f"Build failed: {str(e)}")
        update_build_status(
            build_id,
            BuildStatus.FAILED,
            finished_at=datetime.now(timezone.utc),
            error_message=str(e),
        )
        raise


def _inject_credentials(repo_url: str, project) -> str:
    """Inject credentials into repository URL."""
    # TODO: Fetch from OpenBao
    return repo_url


def _detect_framework(workspace: str) -> str:
    """Detect the project framework."""
    path = Path(workspace)
    if (path / "build.gradle").exists() or (path / "build.gradle.kts").exists():
        return "gradle"
    elif (path / "pubspec.yaml").exists():
        return "flutter"
    elif (path / "package.json").exists():
        # Check for react-native or expo
        try:
            pkg = json.loads((path / "package.json").read_text())
            deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
            if "expo" in deps:
                return "expo"
            if "react-native" in deps:
                return "react-native"
        except Exception:
            pass
        return "node"
    elif (path / "Podfile").exists() or list(path.glob("*.xcodeproj")) or list(path.glob("*.xcworkspace")):
        return "xcode"
    return "unknown"


def _run_framework_build(framework: str, build, workspace: str, build_id: str) -> List[Dict]:
    """Run the appropriate build command for the framework."""
    seq = 30
    artifacts = []

    if framework in ("gradle", "android"):
        artifacts = _build_android(build, workspace, build_id, seq)
    elif framework in ("xcode", "ios"):
        artifacts = _build_ios(build, workspace, build_id, seq)
    elif framework == "flutter":
        artifacts = _build_flutter(build, workspace, build_id, seq)
    elif framework in ("react-native", "expo"):
        artifacts = _build_react_native(build, workspace, build_id, seq)
    elif framework == "node":
        artifacts = _build_node(build, workspace, build_id, seq)
    else:
        # Custom build command
        artifacts = _build_custom(build, workspace, build_id, seq)

    return artifacts


def _build_android(build, workspace: str, build_id: str, start_seq: int) -> List[Dict]:
    """Build Android project (APK/AAB)."""
    seq = start_seq
    gradlew = Path(workspace) / "gradlew"
    if not gradlew.exists():
        gradlew = Path(workspace) / "android" / "gradlew"

    # Make gradlew executable
    os.chmod(gradlew, 0o755)

    # Determine build type
    build_type = "assembleRelease"
    if build.environment.value == "production":
        build_type = "bundleRelease"  # AAB for Play Store
    elif build.environment.value == "testing":
        build_type = "assembleDebug"

    # Run build
    cmd = [str(gradlew), build_type, "--no-daemon"]
    result = _run_command(cmd, build_id, start_seq=seq, cwd=workspace)
    seq += 20

    if result.returncode != 0:
        raise Exception(f"Gradle build failed: {result.stderr}")

    # Find artifacts
    artifacts = []
    output_dirs = [
        Path(workspace) / "app" / "build" / "outputs",
        Path(workspace) / "android" / "app" / "build" / "outputs",
    ]

    for out_dir in output_dirs:
        for apk in out_dir.rglob("*.apk"):
            artifacts.append({
                "path": str(apk),
                "type": ArtifactType.APK,
                "name": apk.name,
            })
        for aab in out_dir.rglob("*.aab"):
            artifacts.append({
                "path": str(aab),
                "type": ArtifactType.AAB,
                "name": aab.name,
            })

    return artifacts


def _build_ios(build, workspace: str, build_id: str, start_seq: int) -> List[Dict]:
    """Build iOS project (IPA)."""
    seq = start_seq
    send_log(build_id, seq, "INFO", "Building iOS project...")
    seq += 5

    # Find Xcode project/workspace
    xcodeproj = list(Path(workspace).glob("*.xcodeproj"))
    xcworkspace = list(Path(workspace).glob("*.xcworkspace"))

    project_path = xcworkspace[0] if xcworkspace else (xcodeproj[0] if xcodeproj else None)
    if not project_path:
        raise Exception("No Xcode project or workspace found")

    # Use xcodebuild
    scheme = _detect_xcode_scheme(project_path)
    configuration = "Release" if build.environment.value == "production" else "Debug"

    # Archive
    archive_path = Path(workspace) / "build" / f"{scheme}.xcarchive"
    cmd = [
        "xcodebuild",
        "-workspace" if xcworkspace else "-project",
        str(project_path),
        "-scheme", scheme,
        "-configuration", configuration,
        "-archivePath", str(archive_path),
        "archive",
        "CODE_SIGNING_ALLOWED=YES",
    ]
    result = _run_command(cmd, build_id, start_seq=seq, cwd=workspace)
    seq += 20

    if result.returncode != 0:
        raise Exception(f"xcodebuild archive failed: {result.stderr}")

    # Export IPA
    export_path = Path(workspace) / "build" / "export"
    export_options = _generate_export_options(build, workspace)

    cmd = [
        "xcodebuild",
        "-exportArchive",
        "-archivePath", str(archive_path),
        "-exportPath", str(export_path),
        "-exportOptionsPlist", str(export_options),
    ]
    result = _run_command(cmd, build_id, start_seq=seq, cwd=workspace)

    if result.returncode != 0:
        raise Exception(f"xcodebuild export failed: {result.stderr}")

    # Find IPA
    artifacts = []
    for ipa in export_path.rglob("*.ipa"):
        artifacts.append({
            "path": str(ipa),
            "type": ArtifactType.IPA,
            "name": ipa.name,
        })

    return artifacts


def _detect_xcode_scheme(project_path: Path) -> str:
    """Detect Xcode scheme."""
    # Simplified - would need proper parsing
    return project_path.stem.replace(".xcodeproj", "").replace(".xcworkspace", "")


def _generate_export_options(build, workspace: str) -> Path:
    """Generate export options plist."""
    # TODO: Fetch signing credentials from OpenBao
    plist_content = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>method</key>
    <string>app-store</string>
    <key>teamID</key>
    <string>YOUR_TEAM_ID</string>
</dict>
</plist>"""
    export_options = Path(workspace) / "export_options.plist"
    export_options.write_text(plist_content)
    return export_options


def _build_flutter(build, workspace: str, build_id: str, start_seq: int) -> List[Dict]:
    """Build Flutter project."""
    seq = start_seq
    send_log(build_id, seq, "INFO", "Building Flutter project...")
    seq += 5

    # Get dependencies
    result = _run_command(["flutter", "pub", "get"], build_id, start_seq=seq, cwd=workspace)
    seq += 10

    if result.returncode != 0:
        raise Exception(f"flutter pub get failed: {result.stderr}")

    # Build for platform
    if build.environment.value == "production":
        # Build both APK and AAB for Android
        result = _run_command(
            ["flutter", "build", "apk", "--release"],
            build_id, start_seq=seq, cwd=workspace
        )
        seq += 10
        result = _run_command(
            ["flutter", "build", "appbundle", "--release"],
            build_id, start_seq=seq, cwd=workspace
        )
        seq += 10

        # iOS if on macOS
        if os.uname().sysname == "Darwin":
            result = _run_command(
                ["flutter", "build", "ios", "--release"],
                build_id, start_seq=seq, cwd=workspace
            )
    else:
        result = _run_command(
            ["flutter", "build", "apk", "--debug"],
            build_id, start_seq=seq, cwd=workspace
        )

    # Find artifacts
    artifacts = []
    build_dir = Path(workspace) / "build" / "app" / "outputs" / "flutter-apk"
    for apk in build_dir.rglob("*.apk"):
        artifacts.append({"path": str(apk), "type": ArtifactType.APK, "name": apk.name})

    bundle_dir = Path(workspace) / "build" / "app" / "outputs" / "bundle"
    for aab in bundle_dir.rglob("*.aab"):
        artifacts.append({"path": str(aab), "type": ArtifactType.AAB, "name": aab.name})

    return artifacts


def _build_react_native(build, workspace: str, build_id: str, start_seq: int) -> List[Dict]:
    """Build React Native project."""
    seq = start_seq
    send_log(build_id, seq, "INFO", "Building React Native project...")
    seq += 5

    # Install dependencies
    result = _run_command(["npm", "ci"], build_id, start_seq=seq, cwd=workspace)
    seq += 10

    if result.returncode != 0:
        result = _run_command(["yarn", "install"], build_id, start_seq=seq, cwd=workspace)

    # Android build
    android_dir = Path(workspace) / "android"
    if android_dir.exists():
        gradlew = android_dir / "gradlew"
        os.chmod(gradlew, 0o755)
        build_type = "assembleRelease" if build.environment.value == "production" else "assembleDebug"
        result = _run_command(
            [str(gradlew), build_type],
            build_id, start_seq=seq, cwd=str(android_dir)
        )

    # Find artifacts
    artifacts = []
    if android_dir.exists():
        for apk in (android_dir / "app" / "build" / "outputs").rglob("*.apk"):
            artifacts.append({"path": str(apk), "type": ArtifactType.APK, "name": apk.name})
        for aab in (android_dir / "app" / "build" / "outputs").rglob("*.aab"):
            artifacts.append({"path": str(aab), "type": ArtifactType.AAB, "name": aab.name})

    return artifacts


def _build_node(build, workspace: str, build_id: str, start_seq: int) -> List[Dict]:
    """Build generic Node.js project."""
    seq = start_seq
    send_log(build_id, seq, "INFO", "Running npm build...")
    seq += 5

    # Use custom build command or default
    cmd = build.project.build_command or "npm run build"
    result = _run_command(cmd.split(), build_id, start_seq=seq, cwd=workspace, shell=True)

    artifacts = []
    # Look for common output directories
    for out_dir in ["dist", "build", "out"]:
        out_path = Path(workspace) / out_dir
        if out_path.exists():
            zip_path = _create_zip(out_path, f"{build.project.slug}-{out_dir}.zip")
            artifacts.append({"path": zip_path, "type": ArtifactType.ZIP, "name": f"{out_dir}.zip"})

    return artifacts


def _build_custom(build, workspace: str, build_id: str, start_seq: int) -> List[Dict]:
    """Run custom build command."""
    seq = start_seq
    cmd = build.project.build_command or "./build.sh"
    send_log(build_id, seq, "INFO", f"Running custom build: {cmd}")

    result = _run_command(cmd.split(), build_id, start_seq=seq + 1, cwd=workspace, shell=True)

    if result.returncode != 0:
        raise Exception(f"Custom build failed: {result.stderr}")

    return []


def _run_command(
    cmd: List[str],
    build_id: str,
    start_seq: int,
    cwd: Optional[str] = None,
    shell: bool = False,
) -> subprocess.CompletedProcess:
    """Run a command and stream output to logs."""
    send_log(build_id, start_seq, "INFO", f"Running: {' '.join(cmd)}")

    process = subprocess.Popen(
        cmd,
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        shell=shell,
    )

    seq = start_seq + 1
    output_lines = []

    for line in iter(process.stdout.readline, ""):
        line = line.rstrip()
        if line:
            output_lines.append(line)
            # Detect log level
            level = "INFO"
            if any(kw in line.lower() for kw in ["error", "failed", "exception"]):
                level = "ERROR"
            elif any(kw in line.lower() for kw in ["warn", "warning"]):
                level = "WARN"
            send_log(build_id, seq, level, line)
            seq += 1

    process.wait()
    return subprocess.CompletedProcess(cmd, process.returncode, "\n".join(output_lines), "")


def _create_zip(source_dir: Path, zip_name: str) -> str:
    """Create a zip archive of a directory."""
    import zipfile
    zip_path = source_dir.parent / zip_name
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for file_path in source_dir.rglob("*"):
            if file_path.is_file():
                zf.write(file_path, file_path.relative_to(source_dir))
    return str(zip_path)


def _upload_artifacts(build, artifacts: List[Dict], build_id: str) -> List[Artifact]:
    """Upload artifacts to S3 and create database records."""
    uploaded = []

    for i, artifact_info in enumerate(artifacts):
        seq = 95 + i
        send_log(build_id, seq, "INFO", f"Uploading {artifact_info['name']}...")

        file_path = Path(artifact_info["path"])
        if not file_path.exists():
            send_log(build_id, seq, "WARN", f"Artifact not found: {file_path}")
            continue

        # Calculate checksum
        with open(file_path, "rb") as f:
            checksum = storage_service.calculate_checksum(f)

        # Generate storage key
        storage_key = storage_service.generate_storage_key(
            str(build.project_id),
            str(build.id),
            artifact_info["name"],
        )

        # Upload
        with open(file_path, "rb") as f:
            storage_service.upload_file(f, storage_key)

        # Create DB record
        async def create_artifact():
            async with get_db_context() as db:
                artifact = Artifact(
                    project_id=build.project_id,
                    build_id=build.id,
                    name=artifact_info["name"],
                    type=artifact_info["type"],
                    file_path=storage_key,
                    file_size=file_path.stat().st_size,
                    checksum_sha256=checksum,
                    storage_provider="s3",
                    storage_bucket=settings.S3_BUCKET,
                    storage_key=storage_key,
                    storage_region=settings.S3_REGION,
                    uploaded_by_id=build.triggered_by_id,
                )
                db.add(artifact)
                await db.commit()
                await db.refresh(artifact)
                return artifact

        artifact_record = run_async(create_artifact())
        uploaded.append(artifact_record)
        send_log(build_id, seq, "INFO", f"Uploaded {artifact_info['name']} ({artifact_record.file_size} bytes)")

    return uploaded


@shared_task
def detect_stuck_builds():
    """Detect and handle stuck builds."""
    from app.models import Worker, WorkerStatus
    from sqlalchemy import select, and_
    from datetime import timedelta

    async def check():
        async with get_db_context() as db:
            # Find RUNNING builds with no recent worker heartbeat
            cutoff = datetime.now(timezone.utc) - timedelta(minutes=10)

            # Get stuck builds
            from app.models.build import Build
            result = await db.execute(
                select(Build).where(
                    and_(
                        Build.status == BuildStatus.RUNNING,
                        Build.worker_id.isnot(None),
                    )
                ).join(Worker).where(
                    Worker.last_heartbeat_at < cutoff
                )
            )
            stuck_builds = result.scalars().all()

            for build in stuck_builds:
                logger.warning(f"Detected stuck build {build.id}, requeuing")
                build.status = BuildStatus.PENDING
                build.worker_id = None
                build.queued_at = None
                build.error_message = "Worker lost connection - build requeued"

                # Decrement worker load
                if build.worker:
                    worker = await db.get(Worker, build.worker_id)
                    if worker and worker.current_load > 0:
                        worker.current_load -= 1

            await db.commit()
            return len(stuck_builds)

    return run_async(check())