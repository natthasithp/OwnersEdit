"""Learn lasting writing rules from (AI draft, text the person really sent) pairs."""
from .core import Context, Learner, Pair, Rule, recipient_key
from .store import MemoryStore, SQLiteStore, Store

__all__ = ["Context", "Learner", "MemoryStore", "Pair", "Rule", "SQLiteStore", "Store", "recipient_key"]
__version__ = "0.2.0"
