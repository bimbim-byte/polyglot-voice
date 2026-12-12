"""List-chunking utilities.

Previously returned an *iterator* of tuples, which broke ``list(chuck.chunk(x, n))``
when called twice and confused callers that expected lists.  Now returns a
plain list-of-lists so the result is reusable and indexable.
"""

from __future__ import annotations

from typing import Any, List, Sequence

from translator_core import chunk_list  # re-exported for drop-in compatibility


def chunk(it: Sequence[Any], size: int) -> List[List[Any]]:
    """Split *it* into sub-lists of at most *size* items.

    >>> chunk([1, 2, 3, 4, 5], 2)
    [[1, 2], [3, 4], [5]]
    """
    return chunk_list(it, size)


__all__ = ["chunk"]
