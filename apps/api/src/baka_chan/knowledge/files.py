"""Bounded text extraction. Parse untrusted PDFs in a resource-limited child."""

import asyncio
import sys
from contextlib import suppress
from pathlib import Path

from baka_chan.knowledge.library import Document, Library

MAX_FILE_BYTES = 2 * 1024 * 1024


async def extract(name: str, raw: bytes) -> Library:
    if not raw or len(raw) > MAX_FILE_BYTES:
        raise ValueError("Empty or oversized upload")
    ext = Path(name).suffix.lower()
    if ext == ".pdf":
        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "baka_chan.knowledge.pdf_worker",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            env={},
        )
        try:
            async with asyncio.timeout(6):
                output, _ = await proc.communicate(raw)
            if proc.returncode:
                raise ValueError("Unreadable, scanned, encrypted or oversized PDF")
            text = output.decode()
        except TimeoutError:
            raise ValueError("PDF extraction timed out") from None
        finally:
            if proc.returncode is None:
                with suppress(ProcessLookupError):
                    proc.kill()
                await proc.wait()
    elif ext in {".md", ".markdown", ".txt"}:
        text = raw.decode("utf-8-sig")
    else:
        raise ValueError("Use a PDF, Markdown or TXT file")
    return Library(documents=[Document(source=name, text=text)])
