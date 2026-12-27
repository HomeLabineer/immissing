"""immissing: know when a phone stops backing up to Immich."""

from importlib.metadata import PackageNotFoundError, version

# The one place the version is written is server/pyproject.toml
try:
    __version__ = version("immissing")
except PackageNotFoundError:  # running from a source tree that isn't installed
    __version__ = "0.0.0"
