"""Pagination helpers for iterating through large result sets."""

from collections.abc import AsyncIterator, Callable, Iterator
from typing import Any, TypeVar

from .exceptions import ColaCloudError, ValidationError
from .models import ColaSummary, Pagination, PermitteeSummary

T = TypeVar("T", ColaSummary, PermitteeSummary)

# Type alias for fetch_page functions
FetchPageFunc = Callable[[int], tuple[list[T], Pagination]]
AsyncFetchPageFunc = Callable[[int], "tuple[list[T], Pagination]"]


def search_page_params(page: int, per_page: int, cursor: str | None) -> dict[str, Any]:
    """An empty cursor selects cursor mode. Only omission selects numbered pages."""
    params: dict[str, Any] = {"per_page": min(per_page, 100)}
    if cursor is not None:
        if page != 1 or cursor.strip() != cursor:
            raise ValidationError("Use an empty or unmodified cursor without a page number.")
        params["cursor"] = cursor
    else:
        if not 1 <= page <= 100:
            raise ValidationError("Use pages 1 through 100, or start with cursor=''.")
        params["page"] = page
    return params


def advance_cursor(cursor: str | None, pagination: Pagination) -> str | None:
    """Fail closed if a continuation would restart a metered search."""
    if cursor is None:
        return None
    if pagination.mode != "cursor" or pagination.has_more is None:
        raise ColaCloudError("Expected cursor pagination with has_more.")
    if not pagination.has_more:
        return None
    token = pagination.next_cursor
    if not token or token == cursor or token.strip() != token:
        raise ColaCloudError("Expected a new, nonempty next_cursor.")
    return token


class PaginatedIterator(Iterator[T]):
    """Iterator for paginating through sync API responses.

    This iterator automatically fetches additional pages as needed,
    allowing you to iterate through all results without manually
    handling pagination.

    Example:
        ```python
        for cola in client.colas.iterate(q="whiskey"):
            print(cola.brand_name)
        ```
    """

    def __init__(
        self,
        fetch_page: Callable[[int], tuple[list[T], Pagination]],
        start_page: int = 1,
        *,
        max_pages: int | None = None,
    ) -> None:
        """Initialize the paginated iterator.

        Args:
            fetch_page: Function that takes a page number and returns
                (items, pagination) tuple.
            start_page: Starting page number (default: 1).
            max_pages: Stop after at most this many requests for pages.
        """
        self._fetch_page: Callable[[int], tuple[list[T], Pagination]] = fetch_page
        if max_pages is not None and max_pages < 1:
            raise ValueError("max_pages must be positive")
        self._stop_page = None if max_pages is None else start_page + max_pages
        self._current_page = start_page
        self._items: list[T] = []
        self._item_index = 0
        self._pagination: Pagination | None = None
        self._exhausted = False

    def __iter__(self) -> "PaginatedIterator[T]":
        return self

    def __next__(self) -> T:
        # If we have items left in current batch, return next one
        if self._item_index < len(self._items):
            item = self._items[self._item_index]
            self._item_index += 1
            return item

        # Check if we've exhausted all pages
        if self._exhausted or (
            self._stop_page is not None and self._current_page >= self._stop_page
        ):
            raise StopIteration

        # Fetch next page
        self._items, self._pagination = self._fetch_page(self._current_page)
        self._item_index = 0
        self._current_page += 1

        # Check if this was the last page
        if len(self._items) == 0:
            self._exhausted = True
        elif self._pagination.has_more is not None:
            self._exhausted = not self._pagination.has_more
        elif self._pagination.pages is not None and self._pagination.page is not None:
            self._exhausted = self._pagination.page >= self._pagination.pages

        # If no items in this page, we're done
        if len(self._items) == 0:
            raise StopIteration

        # Return first item from new batch
        item = self._items[self._item_index]
        self._item_index += 1
        return item

    @property
    def total(self) -> int | None:
        """Total number of items across all pages, if known."""
        return self._pagination.total if self._pagination else None

    @property
    def pages(self) -> int | None:
        """Total number of pages, if known."""
        return self._pagination.pages if self._pagination else None


class AsyncPaginatedIterator(AsyncIterator[T]):
    """Async iterator for paginating through async API responses.

    This iterator automatically fetches additional pages as needed,
    allowing you to iterate through all results without manually
    handling pagination.

    Example:
        ```python
        async for cola in client.colas.iterate(q="whiskey"):
            print(cola.brand_name)
        ```
    """

    def __init__(
        self,
        fetch_page: Callable[[int], Any],  # Returns Awaitable[tuple[list[T], Pagination]]
        start_page: int = 1,
        *,
        max_pages: int | None = None,
    ) -> None:
        """Initialize the async paginated iterator.

        Args:
            fetch_page: Async function that takes a page number and returns
                (items, pagination) tuple.
            start_page: Starting page number (default: 1).
            max_pages: Stop after at most this many requests for pages.
        """
        self._fetch_page = fetch_page
        if max_pages is not None and max_pages < 1:
            raise ValueError("max_pages must be positive")
        self._stop_page = None if max_pages is None else start_page + max_pages
        self._current_page = start_page
        self._items: list[T] = []
        self._item_index = 0
        self._pagination: Pagination | None = None
        self._exhausted = False

    def __aiter__(self) -> "AsyncPaginatedIterator[T]":
        return self

    async def __anext__(self) -> T:
        # If we have items left in current batch, return next one
        if self._item_index < len(self._items):
            item = self._items[self._item_index]
            self._item_index += 1
            return item

        # Check if we've exhausted all pages
        if self._exhausted or (
            self._stop_page is not None and self._current_page >= self._stop_page
        ):
            raise StopAsyncIteration

        # Fetch next page
        self._items, self._pagination = await self._fetch_page(self._current_page)
        self._item_index = 0
        self._current_page += 1

        # Check if this was the last page
        if len(self._items) == 0:
            self._exhausted = True
        elif self._pagination.has_more is not None:
            self._exhausted = not self._pagination.has_more
        elif self._pagination.pages is not None and self._pagination.page is not None:
            self._exhausted = self._pagination.page >= self._pagination.pages

        # If no items in this page, we're done
        if len(self._items) == 0:
            raise StopAsyncIteration

        # Return first item from new batch
        item = self._items[self._item_index]
        self._item_index += 1
        return item

    @property
    def total(self) -> int | None:
        """Total number of items across all pages, if known."""
        return self._pagination.total if self._pagination else None

    @property
    def pages(self) -> int | None:
        """Total number of pages, if known."""
        return self._pagination.pages if self._pagination else None
