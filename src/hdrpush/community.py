"""Entry point for HDRpush Community and its local bridge worker."""

import logging
import sys
from datetime import date

from hdrpush.bridge.bundled import SERVER_WORKER_FLAG
from hdrpush.config import Settings


def main() -> int:
    args = sys.argv[1:]
    is_worker = len(args) == 2 and args[0] == SERVER_WORKER_FLAG
    if args and not is_worker:
        logging.getLogger(__name__).error("Unsupported command-line arguments")
        return 2

    try:
        logs = Settings.default_path().parent / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(logs / f"hdrpush_{date.today():%Y-%m-%d}.log", encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s"))
        package_logger = logging.getLogger("hdrpush")
        package_logger.addHandler(handler)
        package_logger.setLevel(logging.INFO)
    except OSError:
        logging.getLogger(__name__).exception("Could not open the diagnostic log")

    if is_worker:
        from hdrpush.bridge.server_worker import run_worker

        run_worker(int(args[1]))
    else:
        from hdrpush.gui.app import HDRpushApp

        HDRpushApp().mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
