"""Inline-keyboard pagination helpers for the Telegram bot.

Builds paginated ``InlineKeyboardMarkup`` button grids for the language and
domain pickers.  Uses ``chuckSpliter.chunk`` (now returning plain lists) so the
result is reusable and never exhausts mid-construction.
"""

from __future__ import annotations

from typing import List, Mapping

from telegram import InlineKeyboardButton

import chuckSpliter as chuck

_LANG_SUFFIX = "_lang"
_DOM_SUFFIX = "_dom"


def _grid_size(count: int) -> tuple[int, int]:
    """Return ``(cols, page_rows)`` adapted to how many buttons we have."""
    if count <= 15:
        return 3, 2
    if count <= 30:
        return 4, 3
    return 4, 5


def _build_buttons(data: Mapping[str, str]) -> List[InlineKeyboardButton]:
    return [InlineKeyboardButton(value, callback_data=key) for key, value in data.items()]


def _paginate(data: Mapping[str, str], suffix: str) -> List[List[InlineKeyboardButton]]:
    """Build all pages; each page is a flat list of button rows."""
    cols, page_rows = _grid_size(len(data))
    buttons = _build_buttons(data)

    # chunk into rows of ``cols`` buttons, then group rows into pages
    all_rows = [[btn for btn in row] for row in chuck.chunk(buttons, cols)]
    raw_pages = [list(page) for page in chuck.chunk(all_rows, page_rows)]

    total_pages = len(raw_pages)
    if total_pages == 0:
        total_pages = 1
        raw_pages = [[]]

    pages: List[List[InlineKeyboardButton]] = []
    for page_no in range(1, total_pages + 1):
        page_rows_list = raw_pages[page_no - 1]

        if page_no == 1:
            left = InlineKeyboardButton(" ", callback_data=f"none_{page_no}{suffix}")
        else:
            left = InlineKeyboardButton("<", callback_data=f"left_{page_no}{suffix}")

        if page_no == total_pages:
            right = InlineKeyboardButton(" ", callback_data=f"none_{page_no}{suffix}")
        else:
            right = InlineKeyboardButton(">", callback_data=f"right_{page_no}{suffix}")

        nav_label = f"{page_no}/{total_pages}"
        nav = InlineKeyboardButton(nav_label, callback_data=f"none_{page_no}{suffix}")
        nav_row = [left, nav, right]

        # each page = data rows + nav row
        pages.append(list(page_rows_list) + [nav_row])

    return pages


def language_page(page: int, data: Mapping[str, str]) -> List[List[InlineKeyboardButton]]:
    """Return the keyboard grid for the requested *page* (1-based)."""
    pages = _paginate(data, _LANG_SUFFIX)
    idx = max(0, min(page - 1, len(pages) - 1))
    return pages[idx]


def domainPage(page: int, data: Mapping[str, str]) -> List[List[InlineKeyboardButton]]:
    """Return the keyboard grid for the requested *page* (1-based)."""
    pages = _paginate(data, _DOM_SUFFIX)
    idx = max(0, min(page - 1, len(pages) - 1))
    return pages[idx]


# Keep the original snake_case name as an alias for backwards compatibility
languagePage = language_page

__all__ = ["language_page", "languagePage", "domainPage"]
