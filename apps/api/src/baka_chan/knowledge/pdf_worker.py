"""Linux worker for text PDFs; stdin and stdout are bounded by the parent contract."""

import io
import resource
import sys


def main():
    resource.setrlimit(resource.RLIMIT_AS, (384 << 20, 384 << 20))
    resource.setrlimit(resource.RLIMIT_CPU, (4, 4))
    from pypdf import PdfReader

    reader = PdfReader(
        io.BytesIO(sys.stdin.buffer.read(2 * 1024 * 1024 + 1)), strict=True
    )
    if reader.is_encrypted or len(reader.pages) > 64:
        raise ValueError("Unsupported PDF")
    pages = []
    size = 0
    for page in reader.pages:
        text = page.extract_text()
        size += len(text) + 1
        if size > 32000:
            raise ValueError("PDF too long")
        pages.append(text)
    sys.stdout.buffer.write("\n".join(pages).encode())


if __name__ == "__main__":
    main()
