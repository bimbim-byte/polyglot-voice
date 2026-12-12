"""Backward-compatible data loader.

This module used to parse ``language_list.txt``, ``domain_list.txt`` and
``translate_list.txt`` directly at import time.  The canonical loader now lives
in :mod:`translator_core` (which also handles ``translate_utilities.json``
transparently).  This thin wrapper re-exports the same names so any old
``import dataObject`` still works::

    import dataObject as data
    data.language_dict   # -> {"en": "English", ...}
    data.domain_dict     # -> {"com": "English", ...}  (tld -> Country)
    data.trans_dict      # -> {"af": "afrikaans", ...}
    data.count_language  # -> 63
    data.count_domain    # -> 17
    data.count_trans     # -> 107
    data.pattern_language  # -> "en|id|ko|..."
    data.pattern_domain    # -> "com|cn|de|..."
"""

from __future__ import annotations

from translator_core import build_pattern, load_utilities

language_dict, domain_dict, trans_dict = load_utilities()

count_language = len(language_dict)
count_domain = len(domain_dict)
count_trans = len(trans_dict)

pattern_language = build_pattern(language_dict.keys())
pattern_domain = build_pattern(domain_dict.keys())

__all__ = [
    "language_dict",
    "domain_dict",
    "trans_dict",
    "count_language",
    "count_domain",
    "count_trans",
    "pattern_language",
    "pattern_domain",
]
