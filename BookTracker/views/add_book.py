from datetime import date
from io import BytesIO

import requests
import streamlit as st

from book_search import render_book_search
from database import add_book, add_book_file, find_duplicates
from storage import save_uploaded_file


# ---------------------------------------------------------------------
# Download Online Cover
# ---------------------------------------------------------------------

def download_online_cover(book_id, cover_url):
    """
    Download an online cover and save it using BookTracker's
    existing storage system.

    Returns the saved path on success, otherwise None.
    """

    if not cover_url:
        return None

    try:
        response = requests.get(
            cover_url,
            timeout=15,
            headers={
                "User-Agent": "BookTracker/1.0",
            },
        )

        response.raise_for_status()

        content_type = response.headers.get(
            "Content-Type",
            ""
        ).lower()

        if "image" not in content_type:
            return None

        if "png" in content_type:
            extension = ".png"
        elif "webp" in content_type:
            extension = ".webp"
        else:
            extension = ".jpg"

        filename = f"openlibrary_cover{extension}"

        cover_file = BytesIO(response.content)
        cover_file.name = filename

        path = save_uploaded_file(
            book_id,
            cover_file,
            "cover",
        )

        add_book_file(
            book_id,
            "cover",
            filename,
            str(path),
            path.stat().st_size,
        )

        return path

    except requests.RequestException:
        return None

    except Exception:
        return None

st.title("➕ Add Book")
st.caption(
    "Search for book information online or enter it manually."
)



# ---------------------------------------------------------------------
# Online book search
# ---------------------------------------------------------------------

with st.expander("🔎 Find Book Online", expanded=False):

    selected_book = render_book_search()

    if selected_book:
        st.session_state["book_import"] = selected_book
        st.success(
            "Book information loaded. Review the information below "
            "before saving."
        )


# ---------------------------------------------------------------------
# Imported metadata
# ---------------------------------------------------------------------

imported = st.session_state.get("book_import", {})

default_title = imported.get("title", "")
default_author = imported.get("authors", "")
default_isbn = imported.get("isbn", "")
default_publisher = imported.get("publisher", "")
default_year = imported.get("publish_year")
default_genre = imported.get("subjects", "")
default_cover_url = imported.get("cover_url", "")


# ---------------------------------------------------------------------
# Clear imported information
# ---------------------------------------------------------------------

if imported:

    clear_col, info_col = st.columns([1, 3])

    with clear_col:

        if st.button(
            "Clear imported book",
            use_container_width=True,
        ):
            st.session_state.pop("book_import", None)
            st.session_state.pop("selected_book", None)
            st.rerun()

    with info_col:
        st.caption(
            "Online information has been loaded into the form. "
            "You can change any field before saving."
        )


# ---------------------------------------------------------------------
# Add Book form
# ---------------------------------------------------------------------

with st.form(
    "add_book_form",
    clear_on_submit=False,
):

    left, right = st.columns([2, 1])

    # -----------------------------------------------------------------
    # Book metadata
    # -----------------------------------------------------------------

    with left:

        title = st.text_input(
            "Title *",
            value=default_title,
        )

        subtitle = st.text_input(
            "Subtitle"
        )

        author = st.text_input(
            "Author *",
            value=default_author,
        )

        c1, c2 = st.columns(2)

        series = c1.text_input(
            "Series"
        )

        series_number = c2.number_input(
            "Series #",
            min_value=0.0,
            step=0.5,
            value=None,
        )

        c1, c2 = st.columns(2)

        isbn = c1.text_input(
            "ISBN",
            value=default_isbn,
        )

        publisher = c2.text_input(
            "Publisher",
            value=default_publisher,
        )

        c1, c2, c3 = st.columns(3)

        publication_year = c1.number_input(
            "Publication year",
            min_value=0,
            max_value=3000,
            value=default_year,
            step=1,
        )

        pages = c2.number_input(
            "Pages",
            min_value=0,
            value=None,
            step=1,
        )

        genre = c3.text_input(
            "Genre",
            value=default_genre,
        )

        description = st.text_area(
            "Description"
        )

    # -----------------------------------------------------------------
    # Cover / EPUB
    # -----------------------------------------------------------------

    with right:

        # Show imported Open Library cover
        if default_cover_url:

            st.caption("Online cover")

            st.image(
                default_cover_url,
                width=220,
            )

        cover = st.file_uploader(
            "Book cover",
            type=[
                "jpg",
                "jpeg",
                "png",
                "webp",
            ],
        )

        if cover:

            st.caption("Uploaded cover")

            st.image(
                cover,
                caption="Cover preview",
                width=220,
            )

        epub = st.file_uploader(
            "EPUB file",
            type=["epub"],
        )

        if epub:

            st.success(
                f"Ready to save: {epub.name}"
            )

    # -----------------------------------------------------------------
    # Personal copy information
    # -----------------------------------------------------------------

    st.subheader("My Copy")

    formats = st.multiselect(
        "Formats owned",
        [
            "Hardcover",
            "Paperback",
            "EPUB",
            "Kindle",
            "Audiobook",
            "PDF",
        ],
    )

    c1, c2, c3 = st.columns(3)

    status = c1.selectbox(
        "Status",
        [
            "Want to Read",
            "Reading",
            "Finished",
            "Reference",
        ],
    )

    rating = c2.selectbox(
        "Rating",
        [
            None,
            1,
            2,
            3,
            4,
            5,
        ],
        format_func=lambda x: (
            "Not rated"
            if x is None
            else "★" * x
        ),
    )

    favorite = c3.checkbox(
        "Favorite"
    )

    current_page = st.number_input(
        "Current page",
        min_value=0,
        step=1,
        value=0,
    )

    # -----------------------------------------------------------------
    # Acquisition / reading dates
    # -----------------------------------------------------------------

    with st.expander(
        "Acquisition and reading dates"
    ):

        c1, c2 = st.columns(2)

        date_acquired = c1.date_input(
            "Date acquired",
            value=None,
        )

        purchase_price = c2.number_input(
            "Purchase price",
            min_value=0.0,
            value=None,
            step=0.01,
        )

        purchased_from = st.text_input(
            "Purchased from"
        )

        c1, c2 = st.columns(2)

        date_started = c1.date_input(
            "Date started",
            value=None,
        )

        date_finished = c2.date_input(
            "Date finished",
            value=None,
        )

    review = st.text_area(
        "My review"
    )

    notes = st.text_area(
        "Notes"
    )

    submitted = st.form_submit_button(
        "Save Book",
        type="primary",
    )


# ---------------------------------------------------------------------
# Save Book
# ---------------------------------------------------------------------

if submitted:

    if not title.strip() or not author.strip():

        st.error(
            "Title and Author are required."
        )

    elif find_duplicates(
        title,
        author,
        isbn,
    ):

        match = find_duplicates(
            title,
            author,
            isbn,
        )[0]

        st.error(
            f"Possible duplicate: "
            f"{match['title']} by "
            f"{match['author']} "
            f"already exists as "
            f"book #{match['id']}."
        )

    else:

        def iso(v):
            return (
                v.isoformat()
                if isinstance(v, date)
                else None
            )

        book_id = add_book(
            {
                "title": title.strip(),
                "subtitle": subtitle.strip(),
                "author": author.strip(),
                "series": series.strip(),
                "series_number": series_number,
                "isbn": isbn.strip(),
                "publisher": publisher.strip(),
                "publication_year": publication_year,
                "genre": genre.strip(),
                "pages": pages,
                "description": description.strip(),
                "status": status,
                "current_page": current_page,
                "rating": rating,
                "favorite": int(favorite),
                "date_acquired": iso(date_acquired),
                "date_started": iso(date_started),
                "date_finished": iso(date_finished),
                "purchase_price": purchase_price,
                "purchased_from": purchased_from.strip(),
                "review": review.strip(),
                "notes": notes.strip(),
            },
            formats,
        )

        # -------------------------------------------------------------
        # Save cover
        # -------------------------------------------------------------

        cover_saved = False

        # Manual upload takes priority over the online cover.
        if cover:

            path = save_uploaded_file(
                book_id,
                cover,
                "cover",
            )

            add_book_file(
                book_id,
                "cover",
                cover.name,
                str(path),
                path.stat().st_size,
            )

            cover_saved = True

        # -------------------------------------------------------------
        # Download online cover if no manual cover was uploaded
        # -------------------------------------------------------------

        elif default_cover_url:

            downloaded_cover = download_online_cover(
                book_id,
                default_cover_url,
            )

            if downloaded_cover:
                cover_saved = True

        # -------------------------------------------------------------
        # Save EPUB
        # -------------------------------------------------------------

        if epub:

            path = save_uploaded_file(
                book_id,
                epub,
                "epub",
            )

            add_book_file(
                book_id,
                "epub",
                epub.name,
                str(path),
                path.stat().st_size,
            )

        # -------------------------------------------------------------
        # Cleanup imported metadata
        # -------------------------------------------------------------

        st.session_state.pop(
            "book_import",
            None,
        )

        st.session_state.pop(
            "selected_book",
            None,
        )

        st.session_state[
            "selected_book_id"
        ] = book_id

        # -------------------------------------------------------------
        # Confirmation
        # -------------------------------------------------------------

        if cover_saved:
            st.success(
                f"Saved '{title}' as book #{book_id} with cover."
            )
        else:
            st.success(
                f"Saved '{title}' as book #{book_id}."
            )

        st.balloons()