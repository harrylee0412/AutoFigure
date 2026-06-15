"""
Codex CLI adapter for AutoFigure.

This lets AutoFigure use a locally installed `codex` executable as a text /
vision LLM backend. It is intentionally a thin process wrapper, not an
OpenAI-compatible API server.
"""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, List, Optional

from PIL import Image


def call_codex_cli(contents: List[Any], model: Optional[str] = None) -> Optional[str]:
    """
    Call `codex exec` with text plus optional image attachments.

    Args:
        contents: List of strings and PIL Images.
        model: Optional Codex model override. If empty, Codex uses its config.

    Returns:
        The final Codex message, or None on failure.
    """
    codex_bin = os.environ.get("AUTOFIGURE_CODEX_BIN") or shutil.which("codex")
    if not codex_bin:
        print("[CodexClient] ERROR: codex executable not found")
        return None

    text_parts = []
    temp_dir_obj = tempfile.TemporaryDirectory(prefix="autofigure_codex_")
    temp_dir = Path(temp_dir_obj.name)
    image_paths = []

    try:
        for index, part in enumerate(contents):
            if isinstance(part, str):
                text_parts.append(part)
            elif isinstance(part, Image.Image):
                image_path = temp_dir / f"image_{index}.png"
                part.save(image_path, format="PNG")
                image_paths.append(str(image_path))
            else:
                print(f"[CodexClient] Skipping unsupported content type: {type(part)}")

        prompt = "\n\n".join(text_parts).strip()
        if not prompt:
            print("[CodexClient] ERROR: empty prompt")
            return None

        output_path = temp_dir / "last_message.txt"
        cmd = [
            codex_bin,
            "--ask-for-approval",
            "never",
            "exec",
            "--ephemeral",
            "--skip-git-repo-check",
            "--sandbox",
            "read-only",
            "--output-last-message",
            str(output_path),
        ]

        if model:
            cmd.extend(["--model", model])

        for image_path in image_paths:
            cmd.extend(["--image", image_path])

        cmd.append(prompt)

        timeout = int(os.environ.get("AUTOFIGURE_CODEX_TIMEOUT", "600"))
        print(f"[CodexClient] Calling Codex CLI with {len(image_paths)} image(s)")
        completed = subprocess.run(
            cmd,
            cwd=os.getcwd(),
            capture_output=True,
            text=True,
            timeout=timeout,
        )

        if completed.returncode != 0:
            print(f"[CodexClient] codex exec failed: {completed.stderr or completed.stdout}")
            return None

        if output_path.exists():
            result = output_path.read_text(encoding="utf-8").strip()
            if result:
                return result

        return completed.stdout.strip() or None
    except subprocess.TimeoutExpired:
        print("[CodexClient] codex exec timed out")
        return None
    except Exception as exc:
        print(f"[CodexClient] Codex call failed: {exc}")
        return None
    finally:
        temp_dir_obj.cleanup()
