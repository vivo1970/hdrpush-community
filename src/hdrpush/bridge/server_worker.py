"""Entrypoint for the separately restartable Lightroom bridge process."""

import asyncio
import ctypes
import logging
import os
import sys
from time import sleep
from typing import cast

from lightroom.bridge.protocol import CommandResponse  # type: ignore[import-untyped]
from lightroom.bridge.server import LocalBridgeServer  # type: ignore[import-untyped]

from hdrpush.bridge.bundled import _saved_config

logger = logging.getLogger(__name__)


class _ManagedBridgeServer(LocalBridgeServer):  # type: ignore[misc]
    async def await_result(self, cmd_id: str, timeout: float | None = None) -> CommandResponse:
        # A timed-out ping must not pile up in the vendor queue while Lightroom is shut down.
        try:
            response = await super().await_result(cmd_id, timeout=timeout)
            return cast(CommandResponse, response)
        except asyncio.TimeoutError:
            future = self._pending.pop(cmd_id, None)
            if future is not None:
                future.cancel()
            for command in self._queue:
                if command.id == cmd_id:
                    self._queue.remove(command)
                    break
            raise


def _wait_for_parent_exit(pid: int) -> None:
    if sys.platform == "win32":
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel.OpenProcess(0x00100000, 0, pid)  # SYNCHRONIZE
        if handle:
            try:
                kernel.WaitForSingleObject(handle, 0xFFFFFFFF)
            finally:
                kernel.CloseHandle(handle)
    else:
        while os.getppid() == pid:
            sleep(.5)


async def _serve(parent_pid: int) -> None:
    config = _saved_config()
    server = _ManagedBridgeServer(host=config.host, port=config.port, token=config.token)
    await server.start()
    logger.info("Bridge worker PID %d listening on %s:%d", os.getpid(), config.host, config.port)
    await asyncio.to_thread(_wait_for_parent_exit, parent_pid)
    logger.info("Bridge worker shutting down because its parent exited")
    try:
        await asyncio.wait_for(server.stop(), timeout=2)
    except asyncio.TimeoutError:
        logger.info("Bridge worker closed while Lightroom had a pending poll")


def run_worker(parent_pid: int) -> None:
    """Run the child server while its HDRpush parent is alive."""
    try:
        asyncio.run(_serve(parent_pid))
    except Exception:
        logger.exception("Bridge worker failed")
        raise
