# book_search.py
#
# BookTracker - Open Library Book Search
#
# Features:
#   - Search by title, author, ISBN, or general keywords
#   - Display cover images
#   - Display useful book metadata
#   - Select a book
#   - Return normalized metadata to the main BookTracker app
#   - Cache Open Library searches
#   - Gracefully handle missing covers/data
#
# Requirements:
#   pip install streamlit requests
#
# Example usage from another Streamlit page:
#
#   from book_search import render_book_search
#
#   selected_book = render_book_search()
#
#   if selected_book:
#       st.write(selected_book)

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Optional
from urllib.parse import quote_plus

import requests
import streamlit as st


# ---------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------

OPEN_LIBRARY_SEARCH_URL = "https://openlibrary.org/search.json"
OPEN_LIBRARY_BASE_URL = "https://openlibrary.org"

# Open Library recommends identifying applications that make
# regular API requests.
#
# You can replace the contact value with your email if desired.
USER_AGENT = "BookTracker/1.0"

REQUEST_HEADERS = {
    "User-Agent": USER_AGENT,
}

REQUEST_TIMEOUT = 12

MAX_RESULTS = 12


# ---------------------------------------------------------------------
# Book model
# ---------------------------------------------------------------------

@dataclass
class BookSearchResult:
    title: str
    authors: str = ""
    isbn: str = ""
    publish_year: Optional[int] = None
    publisher: str = ""
    subjects: str = ""
    edition_count: Optional[int] = None
    cover_id: Optional[int] = None
    open_library_key: str = ""
    open_library_url: str = ""
    cover_url: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------

def _first_value(value, default=""):
    """Return the first item from an Open Library list field."""

    if isinstance(value, list):
        if value:
            return value[0]
        return default

    if value is None:
        return default

    return value


def _join_values(value, limit=6):
    """Convert list-based Open Library fields to readable text."""

    if not value:
        return ""

    if isinstance(value, list):
        cleaned = [str(v).strip() for v in value if str(v).strip()]
        return ", ".join(cleaned[:limit])

    return str(value)


def _clean_isbn(doc: dict) -> str:
    """
    Get a useful ISBN from the search result.

    Prefer ISBN-13 when available.
    """

    isbns = doc.get("isbn", [])

    if not isbns:
        return ""

    # Prefer ISBN-13
    for isbn in isbns:
        isbn = str(isbn).replace("-", "").strip()

        if len(isbn) == 13:
            return isbn

    # Fall back to first ISBN
    return str(isbns[0]).replace("-", "").strip()


def _cover_url_from_id(
    cover_id: Optional[int],
    size: str = "L",
) -> str:
    """Build an Open Library cover URL from a cover ID."""

    if not cover_id:
        return ""

    return (
        f"https://covers.openlibrary.org/"
        f"b/id/{cover_id}-{size}.jpg?default=false"
    )


def _cover_url_from_isbn(
    isbn: str,
    size: str = "L",
) -> str:
    """Build an Open Library cover URL from ISBN."""

    if not isbn:
        return ""

    return (
        f"https://covers.openlibrary.org/"
        f"b/isbn/{isbn}-{size}.jpg?default=false"
    )


def _open_library_url(key: str) -> str:
    """Convert an Open Library work key into a web URL."""

    if not key:
        return ""

    return f"{OPEN_LIBRARY_BASE_URL}{key}"


# ---------------------------------------------------------------------
# Open Library API
# ---------------------------------------------------------------------

@st.cache_data(ttl=3600, show_spinner=False)
def search_open_library(
    query: str,
    search_type: str = "General",
    limit: int = MAX_RESULTS,
) -> list[dict]:
    """
    Search Open Library.

    Results are cached for one hour to avoid unnecessary API requests.
    """

    query = query.strip()

    if not query:
        return []

    params = {
        "limit": limit,
        "fields": (
            "key,"
            "title,"
            "author_name,"
            "first_publish_year,"
            "isbn,"
            "publisher,"
            "subject,"
            "edition_count,"
            "cover_i"
        ),
    }

    if search_type == "Title":
        params["title"] = query

    elif search_type == "Author":
        params["author"] = query

    elif search_type == "ISBN":
        clean_isbn = (
            query
            .replace("-", "")
            .replace(" ", "")
        )

        params["isbn"] = clean_isbn

    else:
        params["q"] = query

    try:
        response = requests.get(
            OPEN_LIBRARY_SEARCH_URL,
            params=params,
            headers=REQUEST_HEADERS,
            timeout=REQUEST_TIMEOUT,
        )

        response.raise_for_status()

        data = response.json()

        return data.get("docs", [])

    except requests.exceptions.Timeout:
        raise RuntimeError(
            "Open Library took too long to respond."
        )

    except requests.exceptions.ConnectionError:
        raise RuntimeError(
            "Unable to connect to Open Library."
        )

    except requests.exceptions.HTTPError as exc:
        raise RuntimeError(
            f"Open Library returned an HTTP error: {exc}"
        )

    except requests.exceptions.RequestException as exc:
        raise RuntimeError(
            f"Unable to search Open Library: {exc}"
        )

    except ValueError:
        raise RuntimeError(
            "Open Library returned an invalid response."
        )


# ---------------------------------------------------------------------
# Normalize API data
# ---------------------------------------------------------------------

def normalize_book(doc: dict) -> BookSearchResult:
    """Convert an Open Library search document into our BookTracker model."""

    title = doc.get("title", "Unknown Title")

    authors = _join_values(
        doc.get("author_name", []),
        limit=4,
    )

    isbn = _clean_isbn(doc)

    publish_year = doc.get("first_publish_year")

    publisher = _join_values(
        doc.get("publisher", []),
        limit=3,
    )

    subjects = _join_values(
        doc.get("subject", []),
        limit=8,
    )

    edition_count = doc.get("edition_count")

    cover_id = doc.get("cover_i")

    key = doc.get("key", "")

    if cover_id:
        cover_url = _cover_url_from_id(
            cover_id,
            size="L",
        )

    elif isbn:
        cover_url = _cover_url_from_isbn(
            isbn,
            size="L",
        )

    else:
        cover_url = ""

    return BookSearchResult(
        title=title,
        authors=authors,
        isbn=isbn,
        publish_year=publish_year,
        publisher=publisher,
        subjects=subjects,
        edition_count=edition_count,
        cover_id=cover_id,
        open_library_key=key,
        open_library_url=_open_library_url(key),
        cover_url=cover_url,
    )


# ---------------------------------------------------------------------
# Display a search result
# ---------------------------------------------------------------------

def _render_book_card(
    book: BookSearchResult,
    index: int,
) -> Optional[dict]:
    """Display one book search result."""

    with st.container(border=True):

        cover_col, info_col = st.columns(
            [1, 3],
            gap="medium",
        )

        # -------------------------------------------------------------
        # Cover
        # -------------------------------------------------------------

        with cover_col:

            if book.cover_url:
                try:
                    st.image(
                        book.cover_url,
                        use_container_width=True,
                    )
                except Exception:
                    st.caption("No cover available")
            else:
                st.caption("📕 No cover available")

        # -------------------------------------------------------------
        # Metadata
        # -------------------------------------------------------------

        with info_col:

            st.subheader(book.title)

            if book.authors:
                st.write(f"**Author:** {book.authors}")

            if book.publish_year:
                st.write(
                    f"**First published:** {book.publish_year}"
                )

            if book.publisher:
                st.write(
                    f"**Publisher:** {book.publisher}"
                )

            if book.isbn:
                st.write(
                    f"**ISBN:** {book.isbn}"
                )

            if book.edition_count:
                st.write(
                    f"**Editions:** {book.edition_count}"
                )

            if book.subjects:
                with st.expander("Subjects"):
                    st.write(book.subjects)

            button_col1, button_col2 = st.columns(2)

            with button_col1:

                selected = st.button(
                    "➕ Add to Library",
                    key=f"book_select_{index}",
                    use_container_width=True,
                    type="primary",
                )

            with button_col2:

                if book.open_library_url:

                    st.link_button(
                        "🌐 Open Library",
                        book.open_library_url,
                        use_container_width=True,
                    )

            if selected:
                return book.to_dict()

    return None


# ---------------------------------------------------------------------
# Main Streamlit UI
# ---------------------------------------------------------------------

def render_book_search() -> Optional[dict]:
    """
    Render the complete BookTracker search interface.

    Returns:
        dict:
            Selected book metadata when the user clicks
            "Add to Library".

        None:
            If no book has been selected.
    """

    st.header("🔎 Find a Book")

    st.caption(
        "Search Open Library by title, author, ISBN, or keywords."
    )

    # -------------------------------------------------------------
    # Search controls
    # -------------------------------------------------------------

    search_col, type_col = st.columns(
        [3, 1],
    )

    with search_col:

        query = st.text_input(
            "Search",
            placeholder="Title, author, ISBN, or keywords...",
            label_visibility="collapsed",
            key="book_search_query",
        )

    with type_col:

        search_type = st.selectbox(
            "Search by",
            [
                "General",
                "Title",
                "Author",
                "ISBN",
            ],
            label_visibility="collapsed",
            key="book_search_type",
        )

    search_button = st.button(
        "🔎 Search Books",
        type="primary",
        use_container_width=True,
    )

    # -------------------------------------------------------------
    # Execute search
    # -------------------------------------------------------------

    if search_button:

        if not query.strip():

            st.warning(
                "Enter a title, author, or ISBN."
            )

            return None

        with st.spinner("Searching for books..."):

            try:
                
                docs = search_open_library(
                    query=query,
                    search_type=search_type,
                )

                books = [
                    normalize_book(doc)
                    for doc in docs
                ]

                st.session_state[
                    "book_search_results"
                ] = books

            except RuntimeError as exc:

                st.error(str(exc))

                return None

    # -------------------------------------------------------------
    # Retrieve saved search results
    # -------------------------------------------------------------

    books = st.session_state.get(
        "book_search_results",
        [],
    )

    if not books:
        return None

    # -------------------------------------------------------------
    # Results heading
    # -------------------------------------------------------------

    st.divider()

    st.subheader(
        f"Search Results ({len(books)})"
    )

    # -------------------------------------------------------------
    # Display results
    # -------------------------------------------------------------

    for index, book in enumerate(books):

        selected = _render_book_card(
            book,
            index,
        )

        if selected:

            st.session_state[
                "selected_book"
            ] = selected

            st.success(
                f"Selected: {book.title}"
            )

            return selected

    return None


# ---------------------------------------------------------------------
# Optional standalone Streamlit page
# ---------------------------------------------------------------------

def main():

    st.set_page_config(
        page_title="Book Search",
        page_icon="📚",
        layout="wide",
    )

    selected_book = render_book_search()

    if selected_book:

        st.divider()

        st.subheader("Selected Book")

        st.json(selected_book)


if __name__ == "__main__":
    main()