"""Lightroom transport and recovery for the HDRpush-managed bridge process."""

import asyncio
import json
import logging
import os
import secrets
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from threading import Event
from time import monotonic
from typing import Literal

import httpx
from lightroom._bridge_state import bridge_state_file  # type: ignore[import-untyped]
from lightroom._core import ClientCore  # type: ignore[import-untyped]
from lightroom.exceptions import (  # type: ignore[import-untyped]
    BridgeNotRunningError,
    CommandFailedError,
    CommandTimeoutError,
)

from hdrpush.bridge.base import (
    BridgeError,
    BridgeNotConnectedError,
    BridgeTimeoutError,
    ConnectionStatus,
)
from hdrpush.bridge.lightroom_py import (
    CURRENT_MODULE_LUA,
    EVAL_TIMEOUT_S,
    PLUGIN_ENABLE_HINT,
    LightroomPyBridge,
    ensure_bridge_plugin,
)

logger = logging.getLogger(__name__)
connection_logger = logging.getLogger("hdrpush.bridge.connection")
SERVER_WORKER_FLAG = "--hdrpush-bridge-server"
_PROBE_TIMEOUT_S = 2.0
_START_TIMEOUT_S = 10.0
# The Lua loop retries a lost server with a doubling back-off capped at 30 s, then needs
# one 401 + 2 s pause to re-handshake. Waiting less than this declares failure while the
# plug-in is still on its way (it reconnected 11 s after the old 12 s window expired).
PLUGIN_RECONNECT_TIMEOUT_S = 40.0
CONNECTION_STOPPED = "Connection attempt stopped."
PLUGIN_NOT_RUNNING = (
    "Lightroom Classic is not running, or its lightroom-py plug-in has not started. "
    "Start Lightroom Classic, or restart it after installing the plug-in. "
    f"{PLUGIN_ENABLE_HINT} Then click 'Connect to Lightroom Classic' again."
)


class ConnectionAttempt:
    """Track phase durations for one Connect or Restart request."""

    def __init__(
        self, action: Literal["Connect", "Restart"], on_waiting: Callable[[], None],
    ) -> None:
        self.started = monotonic()
        self.action = action
        self._on_waiting = on_waiting
        self._phase = "starting_server"
        self._phase_started = self.started
        self._durations: dict[str, float] = {}

    def log_start(self) -> None:
        connection_logger.info("[start] %s() called", self.action.lower())

    def _record(self, event: str, now: float) -> None:
        connection_logger.info("[t+%dms] %s", round((now - self.started) * 1000), event)

    def _advance(self, event: str, phase: str) -> None:
        now = monotonic()
        self._record(event, now)
        self._durations[self._phase] = now - self._phase_started
        self._phase = phase
        self._phase_started = now

    def server_ready(self) -> None:
        self._advance("server_started", "waiting_for_plugin")
        self._on_waiting()

    def ping_received(self) -> None:
        self._advance("first_ping_ok", "reading_module")

    def finish(self, status: ConnectionStatus, module: str | None) -> None:
        now = monotonic()
        if module is not None:
            self._record("module_ok" if module == "library" else f"module_read ({module})", now)
        self._record(f"{self.action.lower()}() done", now)
        self._durations[self._phase] = now - self._phase_started
        dominant = max(self._durations, key=self._durations.__getitem__)
        connection_logger.info(
            "%s completed in %.1fs (dominant phase: %s, result: %s)",
            self.action, now - self.started, dominant, status.lightroom,
        )


@dataclass(frozen=True)
class _BridgeConfig:
    host: str
    port: int
    token: str

    @property
    def url(self) -> str:
        host = f"[{self.host}]" if ":" in self.host else self.host
        return f"http://{host}:{self.port}"


def _saved_config() -> _BridgeConfig:
    path = bridge_state_file()
    try:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            initial_port = int(os.environ.get("LIGHTROOM_BRIDGE_PORT", "8765"))
            if not 1 <= initial_port <= 65535:
                raise ValueError("Invalid port")
            data = {"host": "127.0.0.1", "port": initial_port, "token": secrets.token_hex(16)}
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                with path.open("x", encoding="utf-8") as file:
                    json.dump(data, file)
            except FileExistsError:
                data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise TypeError("Expected an object")
        host, port, token = data.get("host"), data.get("port"), data.get("token")
        if host not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError("Expected a loopback address")
        if type(port) is not int or not 1 <= port <= 65535 or not isinstance(token, str) or not token:
            raise ValueError("Invalid port or missing token")
        return _BridgeConfig(host, port, token)
    except (OSError, ValueError, TypeError) as error:
        raise BridgeNotConnectedError(
            f"Could not read or create the bridge configuration ({path}). "
            "Check permissions and make sure bridge.json contains a local address, "
            "a valid port, and a token. Then click Restart Bridge."
        ) from error


class BundledLightroomBridge(LightroomPyBridge):
    """Reuse an external server or run one in an HDRpush-owned process."""

    supports_long_eval = True  # talks to the server over HTTP: no 30 s CLI limit

    def __init__(self) -> None:
        super().__init__()
        self._owned_server: subprocess.Popen[bytes] | None = None
        self._closed = False
        self._cancel = Event()

    def cancel_connection(self) -> None:
        """Stop waiting for the plug-in; the attempt ends within about a second."""
        self._cancel.set()

    def prepare_connection(self, attempt: ConnectionAttempt | None = None) -> bool:
        """Install the plug-in if needed and make sure the local server is listening."""
        with self._lock:
            installed = ensure_bridge_plugin()
            asyncio.run(self._ensure_server(_saved_config(), attempt))
            return installed

    def connection_status(self) -> ConnectionStatus:
        """Check the local server and Lightroom poll state without starting either."""
        try:
            health = asyncio.run(self._health(_saved_config()))
        except BridgeNotConnectedError as error:
            return ConnectionStatus(False, "disconnected", str(error))
        if health is None:
            return ConnectionStatus(False, "disconnected", "The local bridge server is off.")
        if self._plugin_connected(health):
            return ConnectionStatus(True, "connected")
        if health.get("plugin_session_id"):
            return ConnectionStatus(True, "disconnected", PLUGIN_NOT_RUNNING)
        return ConnectionStatus(True, "waiting", PLUGIN_NOT_RUNNING)

    def check_connection(self) -> ConnectionStatus:
        """Check that the plug-in can still answer, even if health has a stale session."""
        try:
            config = _saved_config()
            status = self.connection_status()
            if status.lightroom == "connected" and not self._try_ping(config, "connection check"):
                return ConnectionStatus(True, "disconnected", PLUGIN_NOT_RUNNING)
            return status
        except BridgeNotConnectedError as error:
            return ConnectionStatus(False, "disconnected", str(error))

    def probe_current_module(self) -> str:
        """Check the active module with a short deadline on an existing session."""
        with self._lock:
            result = asyncio.run(self._call_handler(
                _saved_config(), "system.eval", {"code": CURRENT_MODULE_LUA}, _PROBE_TIMEOUT_S,
            ))
        if isinstance(result, dict) and "result" in result:
            result = result["result"]
        return self._module_name(result)

    def connect_with_recovery(self, attempt: ConnectionAttempt | None = None) -> bool:
        """Make sure the server runs, then wait for the plug-in's own next handshake.

        Every message to Lightroom (ping, ``system.eval``, ``system.reload_handlers``) is
        queued on this server and only delivered when the Lua loop polls, so nothing sent
        from here can wake a loop that is not running. Restarting a healthy server does not
        help either: it fails the plug-in's next attempt and doubles its back-off.
        """
        self._cancel.clear()
        with self._lock:
            logger.info("Connect: preparing Lightroom bridge")
            if self.prepare_connection(attempt):
                return True
            config = _saved_config()
            if not self._try_ping(config, "initial ping"):
                logger.info(
                    "Connect: waiting up to %.0f s for the plug-in to reconnect",
                    PLUGIN_RECONNECT_TIMEOUT_S,
                )
                if not self._wait_for_ping(config, "ping while waiting for plug-in"):
                    raise BridgeNotConnectedError(self._failure_text())
            if attempt is not None:
                attempt.ping_received()
            return False

    def restart_connection(self, attempt: ConnectionAttempt | None = None) -> bool:
        """Replace the owned server process and reload the reconnected plug-in."""
        self._cancel.clear()
        with self._lock:
            logger.info("Restart: requesting hard reset of Lightroom bridge")
            installed = ensure_bridge_plugin()
            config = _saved_config()
            self._hard_reset(config, attempt)
            if not installed:
                if not self._wait_for_ping(config):
                    raise BridgeNotConnectedError(self._failure_text())
                if attempt is not None:
                    attempt.ping_received()
                self._try_reload()
            return installed

    def _hard_reset(self, config: _BridgeConfig, attempt: ConnectionAttempt | None = None) -> None:
        owned = self._owned_server
        if (owned is None or owned.poll() is not None) and asyncio.run(self._health(config)) is not None:
            logger.warning("Hard reset skipped: bridge on port %d is externally managed", config.port)
            raise BridgeError(
                "This bridge is managed outside HDRpush. Restart that server, or close "
                f"it and click Restart bridge to Lightroom Classic. {PLUGIN_NOT_RUNNING}"
            )
        self._stop_local_server()
        logger.info("Hard reset: starting a new server on port %d", config.port)
        asyncio.run(self._ensure_server(config, attempt))

    def close(self) -> None:
        """Dispose of the private worker when the HDRpush window closes."""
        # A photo job may hold the bridge lock for up to a minute. Mark closed and
        # stop the worker directly so closing the window doesn't wait for the job.
        self._closed = True
        self._stop_local_server()

    def _stop_local_server(self) -> None:
        process = self._owned_server
        if process is None:
            return
        if process.poll() is None:
            logger.info("Killing HDRpush bridge process PID %d", process.pid)
            try:
                process.kill()
            except ProcessLookupError:
                pass
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired as error:
                raise BridgeError(f"The bridge process (PID {process.pid}) is still stopping.") from error
        if self._owned_server is process:
            self._owned_server = None

    def _try_ping(self, config: _BridgeConfig, stage: str) -> bool:
        level = logging.DEBUG if stage == "connection check" else logging.INFO
        logger.log(level, "Bridge %s: checking the Lightroom plug-in", stage)
        try:
            reply = asyncio.run(self._call_handler(config, "ping", {}, _PROBE_TIMEOUT_S))
            if isinstance(reply, dict) and reply.get("pong") is True:
                logger.log(level, "Bridge %s: pong", stage)
                return True
            logger.warning("Bridge %s: unexpected ping reply", stage)
        except BridgeError as error:
            logger.info("Bridge %s: %s", stage, error)
        return False

    def _failure_text(self) -> str:
        return CONNECTION_STOPPED if self._cancel.is_set() else PLUGIN_NOT_RUNNING

    def _wait_for_ping(self, config: _BridgeConfig, stage: str = "ping after hard reset") -> bool:
        deadline = monotonic() + PLUGIN_RECONNECT_TIMEOUT_S
        last_reason = ""
        while not self._closed and not self._cancel.is_set():
            # Cheap until the plug-in has a live session: _call_handler only enqueues a ping
            # once /health reports one, so the queue never fills while Lightroom is away.
            try:
                health = asyncio.run(self._health(config))
            except BridgeNotConnectedError as error:
                health, last_reason = None, str(error)
            if health is not None and self._plugin_connected(health):
                if self._try_ping(config, stage):
                    return True
            elif health is not None:
                reason = "no plug-in session yet"
                if reason != last_reason:
                    logger.info("Bridge %s: %s", stage, reason)
                    last_reason = reason
            if monotonic() >= deadline or self._cancel.wait(1):
                break
        if self._cancel.is_set():
            logger.info("Bridge %s: stopped by the user", stage)
            return False
        logger.warning(
            "Lightroom did not reconnect within %.0f s (%s)", PLUGIN_RECONNECT_TIMEOUT_S, last_reason
        )
        return False

    def _try_reload(self) -> None:
        logger.info("Bridge reload: requesting system.reload_handlers")
        try:
            self.reload_bridge(_PROBE_TIMEOUT_S)
        except BridgeError as error:
            logger.info("Bridge reload unavailable: %s", error)
        else:
            logger.info("Bridge reload accepted by Lightroom")

    def reload_bridge(self, timeout: float = EVAL_TIMEOUT_S) -> str:
        """Use the same handler as the CLI reload without requiring a CLI executable."""
        with self._lock:
            result = asyncio.run(self._call_handler(_saved_config(), "system.reload_handlers", {}, timeout))
        if not isinstance(result, dict) or result.get("reloaded") is not True:
            raise BridgeError("Lightroom did not confirm the handler reload.")
        return "Lightroom handlers reloaded."

    async def _call_handler(
        self, config: _BridgeConfig, method: str, params: dict[str, object], timeout: float
    ) -> object:
        health = await self._health(config)
        if health is None or not self._plugin_connected(health):
            raise BridgeNotConnectedError("No active Lightroom polling session.")
        client = ClientCore(bridge_url=config.url, token=config.token, timeout=timeout)
        try:
            await client.open()
            result: object = await client.call(method, params, timeout=timeout)
            return result
        except (CommandTimeoutError, httpx.TimeoutException, TimeoutError) as error:
            raise BridgeTimeoutError(f"Lightroom did not answer {method} in {timeout:g} seconds.") from error
        except (BridgeNotRunningError, httpx.HTTPError, OSError, ValueError, KeyError) as error:
            raise BridgeNotConnectedError(f"Could not complete Lightroom {method}: {error}") from error
        except CommandFailedError as error:
            raise BridgeError(f"Lightroom rejected {method}: {error}") from error
        finally:
            await client.close()

    def _eval(self, lua_code: str, timeout: float = EVAL_TIMEOUT_S) -> object:
        with self._lock:
            try:
                return asyncio.run(self._call(lua_code, timeout))
            except (CommandTimeoutError, httpx.TimeoutException, TimeoutError) as error:
                raise BridgeTimeoutError(
                    f"Lightroom did not respond within {timeout:g} seconds. {PLUGIN_NOT_RUNNING}"
                ) from error
            except (BridgeNotRunningError, httpx.ConnectError, OSError) as error:
                raise BridgeNotConnectedError(
                    "Could not reach the Lightroom bridge. Click Restart Bridge."
                ) from error
            except CommandFailedError as error:
                raise BridgeError(f"Lightroom could not complete the operation: {error}") from error
            except (httpx.HTTPError, ValueError, KeyError) as error:
                raise BridgeError(
                    "Unexpected Lightroom bridge response. Click Restart Bridge."
                ) from error

    async def _call(self, lua_code: str, timeout: float) -> object:
        installed = ensure_bridge_plugin()
        config = _saved_config()
        connected = await self._ensure_server(config)
        if installed or not connected:
            raise BridgeNotConnectedError(PLUGIN_NOT_RUNNING)
        client = ClientCore(bridge_url=config.url, token=config.token, timeout=timeout)
        await client.open()
        try:
            result: object = await client.call("system.eval", {"code": lua_code}, timeout=timeout)
            if isinstance(result, dict) and "result" in result:
                value: object = result["result"]
                return value
            return result
        finally:
            await client.close()

    async def _ensure_server(self, config: _BridgeConfig, attempt: ConnectionAttempt | None = None) -> bool:
        if self._closed:
            raise BridgeNotConnectedError("HDRpush is closing.")
        health = await self._health(config)
        if attempt is not None:
            if health is None:
                connection_logger.info("server not running, starting it now (port %d)", config.port)
            else:
                connection_logger.info("server already listening on port %d", config.port)
        if health is None:
            self._start_local_server(config)
            deadline = monotonic() + _START_TIMEOUT_S
            while not self._closed:
                health = await self._health(config)
                if health is not None:
                    break
                process = self._owned_server
                if process is None or process.poll() is not None or monotonic() >= deadline:
                    break
                await asyncio.sleep(.2)
        if health is None:
            raise BridgeNotConnectedError(
                "The Lightroom bridge did not start. Click Restart Bridge."
            )
        if attempt is not None:
            attempt.server_ready()
        return self._plugin_connected(health)

    @staticmethod
    def _plugin_connected(health: dict[str, object]) -> bool:
        last_seen = health.get("plugin_last_seen_seconds_ago")
        return bool(
            health.get("plugin_session_id") and isinstance(last_seen, (int, float))
            and last_seen <= 60
        )

    @staticmethod
    async def _health(config: _BridgeConfig) -> dict[str, object] | None:
        try:
            async with httpx.AsyncClient(timeout=2, trust_env=False) as client:
                response = await client.get(f"{config.url}/health")
                response.raise_for_status()
            payload = response.json()
            if isinstance(payload, dict) and payload.get("ok") is True and "plugin_session_id" in payload:
                return dict(payload)
        except (httpx.ConnectError, httpx.ConnectTimeout):
            # On Windows a refused loopback connection can outlast httpx's connect timeout.
            return None
        except (httpx.HTTPError, ValueError):
            pass
        raise BridgeNotConnectedError(
            f"No Lightroom bridge is responding on local port {config.port}. "
            "Check the server or the port in bridge.json, then click Restart Bridge."
        )

    def _start_local_server(self, config: _BridgeConfig) -> None:
        if self._closed:
            raise BridgeNotConnectedError("HDRpush is closing.")
        if self._owned_server is not None and self._owned_server.poll() is None:
            return
        command = [sys.executable]
        environment = os.environ.copy()
        if not getattr(sys, "frozen", False):
            command.extend(["-B", "-m", "hdrpush.community"])
            source_root = str(Path(__file__).resolve().parents[2])
            python_path = environment.get("PYTHONPATH")
            environment["PYTHONPATH"] = (
                os.pathsep.join((source_root, python_path)) if python_path else source_root
            )
        command.extend([SERVER_WORKER_FLAG, str(os.getpid())])
        try:
            self._owned_server = subprocess.Popen(
                command, env=environment, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
            )
            logger.info("Started HDRpush bridge process PID %d on port %d", self._owned_server.pid, config.port)
        except OSError as error:
            raise BridgeNotConnectedError(
                f"Could not start the Lightroom bridge on port {config.port}. "
                "Check that the port is free, then click Restart Bridge."
            ) from error
