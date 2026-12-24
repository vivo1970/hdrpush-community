"""Bridge backed by the ``lightroom-py`` bridge, which runs Lua inside Lightroom."""

import importlib.util
import json
import logging
import os
import platform
import re
import shutil
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from threading import RLock
from uuid import uuid4

from hdrpush.bridge.base import (
    Bridge,
    BridgeError,
    BridgeNotConnectedError,
    BridgeTimeoutError,
    DevelopValues,
    SelectedPhoto,
)
from hdrpush.engine.export import EXPORT_MAX_PIXELS

logger = logging.getLogger(__name__)

EVAL_TIMEOUT_S = 30.0
CURRENT_MODULE_LUA = (
    "local LrApplicationView = import 'LrApplicationView'\n"
    "return LrApplicationView.getCurrentModuleName()"
)
PLUGIN_NAME = "lightroom-py-bridge.lrplugin"
PLUGIN_INSTALLED = (
    "The Lightroom plugin has been installed.\n\n"
    "Please restart Lightroom Classic.\n\n"
    "After restarting, in Lightroom Classic:\n"
    "1. Click 'File' -> 'Plug-in Manager'.\n"
    "2. In the list, select 'lightroom-py bridge'.\n"
    "3. Click 'Enable' and then 'Done'.\n\n"
    "The plugin will start automatically once enabled.\n\n"
    "Then, in HDRpush, click 'Connect to Lightroom Classic'."
)
PLUGIN_ENABLE_HINT = (
    "In Lightroom Classic, open File -> Plug-in Manager and make sure 'lightroom-py bridge' is enabled."
)


_FORCE_INIT = re.compile(r"^\s*LrForceInitPlugin\s*=\s*true\s*,", re.MULTILINE)
_INIT_LINE = re.compile(r"^(\s*)LrInitPlugin\s*=\s*\"LightroomBridge\.lua\"\s*,[^\n]*\n", re.MULTILINE)


def ensure_force_init(plugin: Path) -> bool:
    """Make Lightroom initialise the plug-in at launch; return True if Info.lua changed.

    Without ``LrForceInitPlugin`` Lightroom defers the plug-in's init script until the user
    first opens one of its menu items, so after every Lightroom start no poll loop runs and
    nothing sent from HDRpush (ping, eval, reload) can reach it. With the flag the init
    script runs at launch and its auto-start begins polling on its own.
    """
    info = plugin / "Info.lua"
    text = info.read_text(encoding="utf-8")
    if _FORCE_INIT.search(text):
        return False
    match = _INIT_LINE.search(text)
    if match is None:
        logger.warning("Could not enable LrForceInitPlugin: unexpected %s", info)
        return False
    patched = (
        text[:match.end()] + f"{match[1]}LrForceInitPlugin = true,  -- added by HDRpush\n"
        + text[match.end():]
    )
    temporary = info.with_name(f".Info.lua.{uuid4().hex}")
    try:
        temporary.write_text(patched, encoding="utf-8")
        temporary.replace(info)
    finally:
        temporary.unlink(missing_ok=True)
    logger.info("Enabled LrForceInitPlugin in %s (takes effect at the next Lightroom start)", info)
    return True


def ensure_bridge_plugin() -> bool:
    """Install the packaged plug-in if missing, preserving any existing installation.

    Returns True only for a fresh installation. Either way the installed copy is set to
    initialise at Lightroom launch (see ``ensure_force_init``).
    """
    system = platform.system()
    if system == "Windows":
        roaming = os.environ.get("APPDATA")
        adobe = Path(roaming) if roaming else Path.home() / "AppData" / "Roaming"
        modules = adobe / "Adobe" / "Lightroom" / "Modules"
    elif system == "Darwin":
        modules = Path.home() / "Library" / "Application Support" / "Adobe" / "Lightroom" / "Modules"
    else:
        raise BridgeNotConnectedError("Lightroom Classic is supported on Windows and macOS.")
    destination = modules / PLUGIN_NAME
    if (destination / "Info.lua").is_file():
        try:
            ensure_force_init(destination)
        except OSError as error:
            logger.warning("Could not update %s: %s", destination / "Info.lua", error)
        return False
    if destination.exists():
        raise BridgeNotConnectedError(
            "The Lightroom plug-in folder is incomplete. Check it in Plug-in Manager, "
            "then click Restart Bridge."
        )
    package = importlib.util.find_spec("lightroom")
    if package is None or package.origin is None:
        raise BridgeNotConnectedError("The Lightroom plug-in resources are missing. Reinstall HDRpush.")
    source = Path(package.origin).parent / "data" / PLUGIN_NAME
    if not (source / "Info.lua").is_file():
        raise BridgeNotConnectedError("The Lightroom plug-in resources are missing. Reinstall HDRpush.")

    staging = modules / f".hdrpush-plugin-{uuid4().hex}"
    try:
        modules.mkdir(parents=True, exist_ok=True)
        shutil.copytree(source, staging)
        ensure_force_init(staging)
        try:
            staging.rename(destination)
        except OSError:
            if (destination / "Info.lua").is_file():
                return False
            raise
    except OSError as error:
        raise BridgeNotConnectedError(
            "Could not install the Lightroom plug-in. Check access to Lightroom's Modules "
            "folder, then click Restart Bridge."
        ) from error
    finally:
        if staging.is_dir():
            shutil.rmtree(staging, ignore_errors=True)
    return True

# Develop slider names used by HDRpush -> Lightroom develop-settings keys.
_SETTING_KEYS = {
    name: f"{name}2012"
    for name in ("Exposure", "Contrast", "Highlights", "Shadows", "Whites", "Blacks")
}
_KEY_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")

_CONNECTION_HINTS = ("connect", "refused", "unreachable", "not running", "no route")

_CATALOG_PATH_LUA = "return import('LrApplication').activeCatalog():getPath()"

_SELECTED_LUA = """
local c = import('LrApplication').activeCatalog()
local photos = {}
-- Without an active photo getTargetPhotos() returns the whole filmstrip.
local active = c:getTargetPhoto()
if not active then return photos end
for _, photo in ipairs(c:getTargetPhotos()) do
  local id = tostring(photo.localIdentifier)
  local entry = id
  if includeNames then
    entry = { id = id, filename = photo:getFormattedMetadata('fileName') or id }
    entry.copyName = photo:getFormattedMetadata('copyName')
    local ok, settings = import('LrTasks').pcall(function()
      return photo:getDevelopSettings()
    end)
    if ok and settings then
      entry.Whites2012 = settings.Whites2012 or settings.Whites
      entry.Highlights2012 = settings.Highlights2012 or settings.Highlights
      entry.Blacks2012 = settings.Blacks2012 or settings.Blacks
      entry.HDRMaxValue = settings.HDRMaxValue
      entry.HDREditMode = settings.HDREditMode
      entry.Shadows2012 = settings.Shadows2012 or settings.Shadows
    end
  end
  if photo.localIdentifier == active.localIdentifier then
    table.insert(photos, 1, entry)
  else
    photos[#photos + 1] = entry
  end
end
return photos
"""

_CAPTURE_TIMES_LUA = """
local c = import('LrApplication').activeCatalog()
local out = {{}}
for _, id in ipairs({ids}) do
  local photo = c:getPhotoByLocalId(id)
  if photo then
    local t = photo:getRawMetadata('dateTimeOriginal')
    if type(t) == 'number' then out[tostring(id)] = t end
  end
end
return out
"""

_GET_SETTINGS_LUA = """
local c = import('LrApplication').activeCatalog()
local photo = c:getPhotoByLocalId({photo_id})
if not photo then return 'ERROR: photo {photo_id} not found' end
local out = {{}}
for k, v in pairs(photo:getDevelopSettings()) do
  local t = type(v)
  if t == 'number' or t == 'string' or t == 'boolean' then out[k] = v end
end
local ok, filename = import('LrTasks').pcall(function()
  return photo:getFormattedMetadata('fileName')
end)
if ok then out.filename = filename end
local named, copyName = import('LrTasks').pcall(function()
  return photo:getFormattedMetadata('copyName')
end)
if named and copyName then out.copyName = copyName end
return out
"""

_APPLY_LUA = """
local c = import('LrApplication').activeCatalog()
local function failure(message)
  return {{ id = '{photo_id}', success = false, error = message }}
end
-- Use the ID captured from the selection even if the user changes it mid-batch.
local photo = c:getPhotoByLocalId({photo_id})
if not photo then return failure('photo {photo_id} not found') end
local settings = {settings}
if settings.HDREditMode == 1 then
  if photo:getDevelopSettings().HDREditMode ~= 1 then
    local status = c:withWriteAccessDo('HDRpush enable HDR', function()
      photo:applyDevelopSettings({{ HDREditMode = 1 }})
    end, {{ timeout = 10 }})
    if status ~= 'executed' or photo:getDevelopSettings().HDREditMode ~= 1 then
      return failure('HDR editing could not be enabled (' .. tostring(status) .. ')')
    end
  end
  settings.HDREditMode = nil
end
if next(settings) then
  local status = c:withWriteAccessDo('HDRpush', function()
    photo:applyDevelopSettings(settings)
  end, {{ timeout = 15 }})
  if status ~= 'executed' then
    return failure('Lightroom did not apply the develop settings (' .. tostring(status) .. ')')
  end
  if settings.HDRMaxValue ~= nil then
    local applied = photo:getDevelopSettings().HDRMaxValue
    if type(applied) ~= 'number' or math.abs(applied - settings.HDRMaxValue) > 0.0001 then
      return failure('HDR Limit was set to ' .. tostring(applied) .. ' EV; requested '
        .. tostring(settings.HDRMaxValue) .. ' EV')
    end
  end
end
return {{ id = '{photo_id}', success = true }}
"""

_EXPORT_LUA = """
local c = import('LrApplication').activeCatalog()
local photo = c:getPhotoByLocalId({photo_id})
if not photo then return {{ ok = false, message = 'photo {photo_id} not found' }} end
local function render()
  local session = import('LrExportSession') {{
    photosToExport = {{ photo }},
    exportSettings = {{
      LR_format = 'TIFF',
      LR_export_colorSpace = 'Rec2020_hdr',
      LR_export_bitDepth = 32,
      LR_enableHDRDisplay = true,
      LR_maximumCompatibility = false,
      LR_compressionMethod = 'compressionMethod_None',
      LR_export_destinationType = 'specificFolder',
      LR_export_destinationPathPrefix = {directory},
      LR_export_useSubfolder = false,
      LR_collisionHandling = 'overwrite',
      LR_size_doConstrain = true,
      LR_size_doNotEnlarge = true,
      LR_size_maxHeight = {pixels},
      LR_size_maxWidth = {pixels},
    }},
  }}
  local result = {{ ok = false, message = 'no rendition produced' }}
  for _, rendition in session:renditions() do
    local ok, pathOrMessage = rendition:waitForRender()
    result = {{ ok = ok and true or false, path = ok and pathOrMessage or nil,
               message = (not ok) and tostring(pathOrMessage) or nil }}
  end
  return result
end
{render_command}
"""

_RENDER_AT_FULL_HEADROOM_LUA = """
local original = photo:getDevelopSettings().HDRMaxValue
if type(original) ~= 'number' then
  return { ok = false, message = 'Original HDR Limit unavailable; enable HDR editing to measure this photo' }
end
if original == 8.0 then return render() end

local function setLimit(value, action)
  local status = c:withWriteAccessDo(action, function()
    photo:applyDevelopSettings({ HDRMaxValue = value })
  end, { timeout = 15 })
  if status ~= 'executed' then error(action .. ' (' .. tostring(status) .. ')') end
  local current = photo:getDevelopSettings().HDRMaxValue
  if type(current) ~= 'number' or math.abs(current - value) > 0.0001 then
    error(action .. ': expected ' .. tostring(value) .. ' EV, got ' .. tostring(current))
  end
end

-- Keep restoration in Lightroom, including when rendering raises or the client times out.
local tasks = import('LrTasks')
local ok, result = tasks.pcall(function()
  setLimit(8.0, 'HDRpush measure: set HDR Limit')
  return render()
end)
local restored, restoreError = tasks.pcall(function()
  local current = photo:getDevelopSettings().HDRMaxValue
  if current == 8.0 then
    setLimit(original, 'HDRpush measure: restore HDR Limit')
  elseif current ~= original then
    error('HDR Limit changed during measurement')
  end
end)
if not restored then
  return { ok = false, message = 'Could not restore original HDR Limit (' .. tostring(original)
    .. ' EV): ' .. tostring(restoreError) }
end
if not ok then return { ok = false, message = tostring(result) } end
return result
"""

_MEASURE_STATES_LUA = """
local c = import('LrApplication').activeCatalog()
local fileUtils = import('LrFileUtils')
local pathUtils = import('LrPathUtils')
local tasks = import('LrTasks')
local photo = c:getPhotoByLocalId(@PHOTO@)
if not photo then return { ok = false, message = 'photo @PHOTO@ not found' } end
local dir = @DIRECTORY@
local states = @STATES@
local keys = @KEYS@

local current = photo:getDevelopSettings()
local original = {}
for _, key in ipairs(keys) do
  if type(current[key]) ~= 'number' then
    return { ok = false, message = 'cannot read ' .. key .. '; photo left untouched' }
  end
  original[key] = current[key]
end
local hdrWasOn = current.HDREditMode == 1

local function apply(values, label)
  local status = c:withWriteAccessDo(label, function() photo:applyDevelopSettings(values) end,
                                     { timeout = 15 })
  if status ~= 'executed' then error(label .. ' (' .. tostring(status) .. ')') end
  local now = photo:getDevelopSettings()
  for key, value in pairs(values) do
    if type(now[key]) ~= 'number' or math.abs(now[key] - value) > 0.01 then
      error('Lightroom did not apply ' .. key .. ': expected ' .. tostring(value)
        .. ', got ' .. tostring(now[key]))
    end
  end
end

local function render(target)
  local session = import('LrExportSession') {
    photosToExport = { photo },
    exportSettings = {
      LR_format = 'TIFF', LR_export_colorSpace = 'Rec2020_hdr', LR_export_bitDepth = 32,
      LR_enableHDRDisplay = true, LR_maximumCompatibility = false,
      LR_compressionMethod = 'compressionMethod_None',
      LR_export_destinationType = 'specificFolder', LR_export_destinationPathPrefix = dir,
      LR_export_useSubfolder = false, LR_collisionHandling = 'overwrite',
      LR_size_doConstrain = true, LR_size_doNotEnlarge = true,
      LR_size_maxHeight = @PIXELS@, LR_size_maxWidth = @PIXELS@,
    },
  }
  for _, rendition in session:renditions() do
    local ok, path = rendition:waitForRender()
    if not ok then error('render failed: ' .. tostring(path)) end
    if fileUtils.exists(target) then fileUtils.delete(target) end
    if not fileUtils.move(path, target) then error('could not move ' .. tostring(path)) end
    return target
  end
  error('no rendition produced')
end

local paths = {}
local ok, err = tasks.pcall(function()
  if not hdrWasOn then apply({ HDREditMode = 1 }, 'HDRpush measure: enable HDR') end
  for index, state in ipairs(states) do
    apply(state, 'HDRpush measure')
    paths[#paths + 1] = render(pathUtils.child(dir, 'hdrpush_state_@PHOTO@_' .. index .. '.tif'))
  end
end)
-- Restore inside Lightroom, even when a step or the client's wait failed.
local restored, restoreError = tasks.pcall(function()
  apply(original, 'HDRpush measure: restore')
  if not hdrWasOn then apply({ HDREditMode = 0 }, 'HDRpush measure: restore HDR') end
end)
if not restored then
  return { ok = false, message = 'Could not restore the original develop settings: '
    .. tostring(restoreError) }
end
if not ok then return { ok = false, message = tostring(err) } end
return { ok = true, paths = paths }
"""

def lua_string(text: str) -> str:
    """Quote ``text`` as a Lua string literal."""
    escaped = text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def lua_value(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, str):
        return lua_string(value)
    raise BridgeError(f"Unsupported develop setting value: {value!r}")


def _photo_number(photo_id: str) -> int:
    if not photo_id.isdecimal():
        raise BridgeError(f"Invalid photo ID: {photo_id!r}")
    return int(photo_id)


class LightroomPyBridge(Bridge):
    # The ``lightroom bridge eval`` CLI gives up after 30 s; bridges with their own HTTP
    # client set this so measure_states can run a whole sweep in one script.
    supports_long_eval = False

    def __init__(self, executable: str = "lightroom") -> None:
        sibling = Path(sys.executable).with_name(
            "lightroom.exe" if sys.platform == "win32" else "lightroom"
        )
        if executable == "lightroom" and sibling.is_file():
            self._executable = str(sibling)
        else:
            self._executable = shutil.which(executable) or executable
        self._lock = RLock()

    def _run_bridge_cli(self, *args: str, timeout: float) -> str:
        # COLUMNS stops the CLI's rich console from wrapping long JSON strings (paths).
        env = {
            **os.environ,
            "PYTHONIOENCODING": "utf-8",
            "PYTHONUTF8": "1",
            "COLUMNS": "100000",
        }
        creation_flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        with self._lock:
            try:
                process = subprocess.run(
                    [self._executable, "bridge", *args],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout,
                    check=False,
                    env=env,
                    creationflags=creation_flags,
                )
            except subprocess.TimeoutExpired as error:
                raise BridgeTimeoutError(f"Lightroom timed out after {timeout:g} seconds") from error
            except OSError as error:
                raise BridgeNotConnectedError(f"Could not run lightroom-py: {error}") from error

        output = process.stdout.strip()
        if process.returncode:
            message = process.stderr.strip() or output or "Lightroom bridge command failed"
            if any(hint in message.lower() for hint in _CONNECTION_HINTS):
                raise BridgeNotConnectedError(message)
            raise BridgeError(message)
        return output

    def reload_bridge(self, timeout: float = EVAL_TIMEOUT_S) -> str:
        """Ask the running Lightroom plug-in to hot-reload its Lua handlers."""
        return self._run_bridge_cli("reload", timeout=timeout)

    def _eval(self, lua_code: str, timeout: float = EVAL_TIMEOUT_S) -> object:
        """Run Lua inside Lightroom and return the decoded ``result`` value."""
        output = self._run_bridge_cli("eval", lua_code, timeout=timeout)
        if not output:
            return None
        try:
            payload = json.loads(output)
        except json.JSONDecodeError as error:
            raise BridgeError(f"Invalid JSON from lightroom-py: {output[:200]!r}") from error
        if isinstance(payload, dict) and "result" in payload:
            result: object = payload["result"]
            return result
        if payload == []:  # `return nil`
            return None
        result = payload
        return result

    def _eval_checked(self, lua_code: str, timeout: float = EVAL_TIMEOUT_S) -> object:
        result = self._eval(lua_code, timeout)
        if isinstance(result, str) and result.startswith("ERROR:"):
            raise BridgeError(result[len("ERROR:"):].strip())
        return result

    def ping(self) -> bool:
        return self._eval("return 'pong'") == "pong"

    def get_current_module(self) -> str:
        """Read the active module through Lightroom's application view SDK."""
        return self._module_name(self._eval_checked(CURRENT_MODULE_LUA))

    def get_catalog_path(self) -> str:
        result = self._eval_checked(_CATALOG_PATH_LUA)
        if not isinstance(result, str) or not result:
            raise BridgeError(f"Lightroom returned an invalid catalog path: {result!r}")
        return result

    @staticmethod
    def _module_name(result: object) -> str:
        if not isinstance(result, str) or not result.strip():
            raise BridgeError("Could not determine the active Lightroom Classic module.")
        return result.strip().lower()

    def get_selected_photo_ids(self) -> list[str]:
        return [str(photo_id) for photo_id in self._selection(include_names=False)]

    def get_selected_photos(self) -> list[SelectedPhoto]:
        photos: list[SelectedPhoto] = []
        for entry in self._selection(include_names=True):
            if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
                raise BridgeError("Lightroom returned invalid photo information")
            photo_id = str(entry["id"])
            photos.append(SelectedPhoto(
                photo_id, str(entry.get("filename") or photo_id), str(entry.get("copyName") or ""),
                DevelopValues.from_settings(entry),
            ))
        return photos

    def _selection(self, *, include_names: bool) -> list[object]:
        mode = "true" if include_names else "false"
        result = self._eval_checked(f"local includeNames = {mode}\n{_SELECTED_LUA}")
        if result in (None, {}):
            return []
        if not isinstance(result, list):
            raise BridgeError("Lightroom did not return a list of selected photos")
        return result

    def get_develop_settings(self, photo_id: str) -> dict[str, object]:
        result = self._eval_checked(_GET_SETTINGS_LUA.format(photo_id=_photo_number(photo_id)))
        if not isinstance(result, dict):
            raise BridgeError(f"Lightroom did not return develop settings for photo {photo_id}")
        return dict(result)

    def capture_times(self, photo_ids: Sequence[str]) -> dict[str, float]:
        if not photo_ids:
            return {}
        numbers = ", ".join(str(_photo_number(photo_id)) for photo_id in photo_ids)
        result = self._eval_checked(_CAPTURE_TIMES_LUA.format(ids="{ " + numbers + " }"))
        if result in (None, [], {}):
            return {}
        if not isinstance(result, dict):
            raise BridgeError("Lightroom did not return capture times")
        return {
            str(key): float(value) for key, value in result.items()
            if isinstance(value, (int, float)) and not isinstance(value, bool)
        }

    def apply_develop_settings(self, photo_id: str, settings: dict[str, object]) -> None:
        if not settings:
            return
        items: list[str] = []
        for name, value in settings.items():
            key = _SETTING_KEYS.get(name, name)
            if not _KEY_PATTERN.match(key):
                raise BridgeError(f"Invalid develop setting name: {name!r}")
            items.append(f"{key} = {lua_value(value)}")
        number = _photo_number(photo_id)
        lua = _APPLY_LUA.format(photo_id=number, settings="{ " + ", ".join(items) + " }")
        result = self._eval_checked(lua)
        if not isinstance(result, dict) or result.get("id") != str(number):
            raise BridgeError(f"Unexpected develop settings reply for photo {photo_id}: {result!r}")
        if result.get("success") is not True:
            raise BridgeError(str(result.get("error") or "Lightroom did not apply develop settings"))

    def measure_states(
        self,
        photo_id: str,
        states: Sequence[tuple[str, Mapping[str, float]]],
        output_dir: Path,
        *,
        max_pixels: int | None = None,
        timeout: float = 60.0,
    ) -> list[Path]:
        if not self.supports_long_eval or not states:
            return super().measure_states(
                photo_id, states, output_dir, max_pixels=max_pixels, timeout=timeout
            )
        pixels = EXPORT_MAX_PIXELS if max_pixels is None else max_pixels
        if type(pixels) is not int or pixels <= 0:
            raise ValueError("The export long edge must be a positive number of pixels")
        output_dir.mkdir(parents=True, exist_ok=True)
        keys: set[str] = set()
        lua_states: list[str] = []
        for _name, settings in states:
            items: list[str] = []
            for name, value in settings.items():
                key = _SETTING_KEYS.get(name, name)
                if not _KEY_PATTERN.match(key):
                    raise BridgeError(f"Invalid develop setting name: {name!r}")
                keys.add(key)
                items.append(f"{key} = {lua_value(value)}")
            lua_states.append("{ " + ", ".join(items) + " }")
        lua = (
            _MEASURE_STATES_LUA
            .replace("@PHOTO@", str(_photo_number(photo_id)))
            .replace("@DIRECTORY@", lua_string(str(output_dir)))
            .replace("@STATES@", "{ " + ", ".join(lua_states) + " }")
            .replace("@KEYS@", "{ " + ", ".join(lua_string(key) for key in sorted(keys)) + " }")
            .replace("@PIXELS@", str(pixels))
        )
        result = self._eval_checked(lua, timeout * len(states) + 30.0)
        if not isinstance(result, dict) or not result.get("ok"):
            message = result.get("message") if isinstance(result, dict) else result
            raise BridgeError(f"HDR measurement failed: {message}")
        paths = [Path(str(path)) for path in result.get("paths") or []]
        if len(paths) != len(states) or not all(path.is_file() for path in paths):
            raise BridgeError("Lightroom did not produce one HDR TIFF per state")
        return paths

    def export_hdr_tiff(
        self, photo_id: str, output_path: Path, timeout: float = 60.0,
        *, max_pixels: int | None = None, full_headroom: bool = False,
    ) -> Path:
        pixels = EXPORT_MAX_PIXELS if max_pixels is None else max_pixels
        if type(pixels) is not int or pixels <= 0:
            raise ValueError("The export long edge must be a positive number of pixels")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        lua = _EXPORT_LUA.format(
            photo_id=_photo_number(photo_id),
            directory=lua_string(str(output_path.parent)),
            pixels=pixels,
            render_command=_RENDER_AT_FULL_HEADROOM_LUA if full_headroom else "return render()",
        )
        result = self._eval_checked(lua, timeout)
        if not isinstance(result, dict) or not result.get("ok"):
            message = result.get("message") if isinstance(result, dict) else result
            raise BridgeError(f"HDR export failed: {message}")
        exported = Path(str(result.get("path")))
        if not exported.is_file():
            raise BridgeError(f"Lightroom reported {exported} but the file does not exist")
        if exported != output_path:
            try:
                exported.replace(output_path)
            except OSError as error:
                raise BridgeError(f"Could not move {exported} to {output_path}: {error}") from error
        return output_path
