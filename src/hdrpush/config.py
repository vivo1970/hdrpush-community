"""Persistent preferences for HDRpush."""

import json
import logging
import math
import os
import platform
from collections.abc import Mapping
from dataclasses import dataclass, fields
from pathlib import Path
from tempfile import NamedTemporaryFile

HDR_LIMIT_MIN_EV = 1.0
HDR_LIMIT_MAX_EV = 8.0


@dataclass
class Settings:
    hdr_limit_ev: float = 2.3

    @staticmethod
    def default_path() -> Path:
        system = platform.system()
        if system == "Windows":
            appdata = os.environ.get("APPDATA")
            directory = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
        elif system == "Darwin":
            directory = Path.home() / "Library" / "Application Support"
        else:
            config_home = os.environ.get("XDG_CONFIG_HOME")
            directory = Path(config_home) if config_home else Path.home() / ".config"
        return directory / "HDRpush" / "settings.json"

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        path = path if path is not None else cls.default_path()
        try:
            with path.open(encoding="utf-8") as file:
                data = json.load(file)
        except FileNotFoundError:
            settings = cls()
            settings.save(path)
            return settings
        if not isinstance(data, dict):
            raise TypeError(f"Expected a JSON object in {path}")
        settings = cls.from_dict(data)
        logging.getLogger(__name__).debug("Loaded settings from %s", path)
        return settings

    def save(self, path: Path | None = None) -> None:
        path = path if path is not None else self.default_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path: Path | None = None
        try:
            with NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=path.parent, delete=False
            ) as file:
                temporary_path = Path(file.name)
                json.dump(self.to_dict(), file, indent=2, allow_nan=False)
                file.write("\n")
            temporary_path.replace(path)
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
        logging.getLogger(__name__).debug("Saved settings to %s", path)

    def to_dict(self) -> dict[str, float | bool | int | str]:
        return {field.name: getattr(self, field.name) for field in fields(self)}

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> "Settings":
        settings = cls()
        for field in fields(settings):
            if field.name not in data:
                continue
            value = data[field.name]
            default = getattr(settings, field.name)
            if isinstance(default, float) and isinstance(value, (int, float)):
                if not isinstance(value, bool) and math.isfinite(value):
                    setattr(settings, field.name, float(value))
                    continue
            elif type(value) is type(default):
                setattr(settings, field.name, value)
                continue
            raise ValueError(f"Invalid value for {field.name}: {value!r}")
        return settings
