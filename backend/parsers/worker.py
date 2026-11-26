"""One bounded-lifetime parser process per document. Standard input carries source bytes."""

from pathlib import Path
from contextlib import redirect_stdout
import sys
from backend.connectors.policy import InputError
from backend.parsers.registry import extract


def main():
    try:
        if sys.platform == "linux":
            import resource

            # Scientific Python reserves address space for native libraries; cap additional growth.
            pages = int(Path("/proc/self/statm").read_text().split()[0])
            import os

            cap = pages * os.sysconf("SC_PAGE_SIZE") + 768 * 1024**2
            resource.setrlimit(resource.RLIMIT_AS, (cap, cap))
        if sys.argv[1] == "pdf-preview":
            from backend.parsers.preview import pdf_page

            with redirect_stdout(sys.stderr):
                png = pdf_page(sys.stdin.buffer.read(), int(sys.argv[2]))
            sys.stdout.buffer.write(png)
            return
        with redirect_stdout(sys.stderr):
            result = extract(sys.stdin.buffer.read(), sys.argv[1]).model_dump_json()
        if len(result) > 12_000_000:
            raise InputError("Extracted content is too large.")
        sys.stdout.buffer.write(result.encode())
    except InputError as exc:
        sys.stderr.write("\nONTO_ERROR " + str(exc))
        sys.exit(2)
    except Exception:
        sys.stderr.write(
            "\nONTO_ERROR Could not parse file. Check its format and contents."
        )
        sys.exit(2)


if __name__ == "__main__":
    main()
