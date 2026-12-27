"""Which past edits may the next AI draft see? One recipient's texts never reach another."""
from .core import examples, mask_numbers, one_recipients, own, recipient_key

__all__ = ["examples", "mask_numbers", "one_recipients", "own", "recipient_key"]
__version__ = "0.3.0"
