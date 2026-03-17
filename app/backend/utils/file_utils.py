import os
from pathlib import Path
from typing import Dict, List, Optional
import shutil

from app.backend.core.logger import Logger

logger = Logger(__name__)


def ensure_directory(path: str) -> Path:
    dir_path = Path(path)
    dir_path.mkdir(parents=True, exist_ok=True)
    logger.debug(f"Directory ensured: {path}")
    return dir_path


def save_file(content: str, file_path: str, encoding: str = "utf-8") -> str:
    file = Path(file_path)
    ensure_directory(file.parent)

    with open(file, "w", encoding=encoding) as f:
        f.write(content)

    logger.info(f"File saved: {file.absolute()}")
    return str(file.absolute())


def save_binary_file(content: bytes, file_path: str) -> str:
    file = Path(file_path)
    ensure_directory(file.parent)

    with open(file, "wb") as f:
        f.write(content)

    logger.info(f"Binary file saved: {file.absolute()}")
    return str(file.absolute())


def load_file(file_path: str, encoding: str = "utf-8") -> str:
    file = Path(file_path)

    if not file.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    with open(file, "r", encoding=encoding) as f:
        content = f.read()

    logger.debug(f"File loaded: {file_path}")
    return content


def load_binary_file(file_path: str) -> bytes:
    file = Path(file_path)

    if not file.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    with open(file, "rb") as f:
        content = f.read()

    logger.debug(f"Binary file loaded: {file_path}")
    return content


def get_file_extension(file_path: str) -> str:
    return Path(file_path).suffix.lstrip(".")


def get_filename_without_extension(file_path: str) -> str:
    return Path(file_path).stem


def copy_file(src: str, dst: str) -> str:
    src_path = Path(src)
    dst_path = Path(dst)

    if not src_path.exists():
        raise FileNotFoundError(f"Source file not found: {src}")

    ensure_directory(dst_path.parent)
    shutil.copy2(src_path, dst_path)

    logger.info(f"File copied: {src} -> {dst_path.absolute()}")
    return str(dst_path.absolute())


def move_file(src: str, dst: str) -> str:
    src_path = Path(src)
    dst_path = Path(dst)

    if not src_path.exists():
        raise FileNotFoundError(f"Source file not found: {src}")

    ensure_directory(dst_path.parent)
    shutil.move(src_path, dst_path)

    logger.info(f"File moved: {src} -> {dst_path.absolute()}")
    return str(dst_path.absolute())


def delete_file(file_path: str) -> bool:
    file = Path(file_path)

    if file.exists():
        file.unlink()
        logger.info(f"File deleted: {file_path}")
        return True

    logger.warning(f"File not found for deletion: {file_path}")
    return False


def get_file_size(file_path: str) -> int:
    return Path(file_path).stat().st_size


def list_files(directory: str, pattern: str = "*") -> List[str]:
    dir_path = Path(directory)

    if not dir_path.exists():
        raise FileNotFoundError(f"Directory not found: {directory}")

    files = [str(f) for f in dir_path.glob(pattern) if f.is_file()]
    logger.debug(f"Files listed in {directory}: {len(files)} files")
    return files


def get_relative_path(path: str, base: str) -> str:
    return str(Path(path).relative_to(base))


def join_paths(*paths: str) -> str:
    return str(Path(*paths))


def get_parent_directory(path: str) -> str:
    return str(Path(path).parent)
