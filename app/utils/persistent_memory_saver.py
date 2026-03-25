import pickle
import threading
from collections import defaultdict
from pathlib import Path
from typing import Any

from langgraph.checkpoint.memory import MemorySaver


def _storage_ns_factory():
    return defaultdict(dict)


class PersistentMemorySaver(MemorySaver):
    """A file-backed MemorySaver for lightweight local persistence."""

    def __init__(self, checkpoint_file: str | Path):
        self.checkpoint_file = Path(checkpoint_file)
        self.checkpoint_file.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        super().__init__()
        self._restore_from_disk()

    def _serialize_payload(self) -> dict[str, Any]:
        return {
            "storage": {
                thread_id: {
                    checkpoint_ns: dict(checkpoints)
                    for checkpoint_ns, checkpoints in namespaces.items()
                }
                for thread_id, namespaces in self.storage.items()
            },
            "writes": {
                key: dict(value)
                for key, value in self.writes.items()
            },
            "blobs": dict(self.blobs),
        }

    def _restore_from_disk(self) -> None:
        if not self.checkpoint_file.exists():
            return

        with self._lock:
            try:
                with self.checkpoint_file.open("rb") as handle:
                    payload = pickle.load(handle)
            except Exception:
                return

            storage = defaultdict(_storage_ns_factory)
            for thread_id, namespaces in payload.get("storage", {}).items():
                storage[thread_id] = defaultdict(
                    dict,
                    {
                        checkpoint_ns: dict(checkpoints)
                        for checkpoint_ns, checkpoints in namespaces.items()
                    },
                )

            self.storage = storage
            self.writes = defaultdict(
                dict,
                {
                    key: dict(value)
                    for key, value in payload.get("writes", {}).items()
                },
            )
            self.blobs = dict(payload.get("blobs", {}))

    def _persist_to_disk(self) -> None:
        payload = self._serialize_payload()
        temp_path = self.checkpoint_file.with_suffix(f"{self.checkpoint_file.suffix}.tmp")
        with self._lock:
            with temp_path.open("wb") as handle:
                pickle.dump(payload, handle, protocol=pickle.HIGHEST_PROTOCOL)
            temp_path.replace(self.checkpoint_file)

    def put(self, config, checkpoint, metadata, new_versions):
        result = super().put(config, checkpoint, metadata, new_versions)
        self._persist_to_disk()
        return result

    def put_writes(self, config, writes, task_id, task_path=""):
        super().put_writes(config, writes, task_id, task_path)
        self._persist_to_disk()

    def delete_thread(self, thread_id: str) -> None:
        super().delete_thread(thread_id)
        self._persist_to_disk()

    def delete_for_runs(self, run_ids):
        super().delete_for_runs(run_ids)
        self._persist_to_disk()

    def copy_thread(self, source_thread_id: str, target_thread_id: str) -> None:
        super().copy_thread(source_thread_id, target_thread_id)
        self._persist_to_disk()

    def prune(self, thread_ids, *, strategy: str = "keep_latest") -> None:
        super().prune(thread_ids, strategy=strategy)
        self._persist_to_disk()
