from asyncio import Lock
from uuid import UUID
from weakref import WeakValueDictionary


class SessionLocks:
    def __init__(self) -> None:
        self.locks: WeakValueDictionary[UUID, Lock] = WeakValueDictionary()
        self.receipt_modes: dict[UUID, tuple[str, int]] = {}

    def __getitem__(self, session_id: UUID) -> Lock:
        return self.locks.setdefault(session_id, Lock())
