from pathlib import Path, PureWindowsPath

import streamlit as st

from database import get_book, list_books


st.title("📖 Book Details")

books = list_books()
if not books:
    st.info("Add a book first.")
    st.stop()


def resolve_library_path(file_path):
    """Resolve stored library file paths locally and on Streamlit Cloud."""
    if not file_path:
        return None

    raw_path = str(file_path).strip().strip('"').strip("'")
    if not raw_path:
        return None

    project_dir = Path(__file__).resolve().parent.parent
    library_dir = project_dir / "library"

    # Use the stored path directly when it is valid on this machine.
    direct_path = Path(raw_path)
    if direct_path.is_file():
        return direct_path.resolve()

    # Stored paths may have been created on Windows. Parse them using
    # Windows path rules even when the app is running on Linux/Streamlit Cloud.
    windows_path = PureWindowsPath(raw_path)
    path_parts = windows_path.parts

    # Rebuild everything after the "library" directory beneath the
    # current BookTracker project.
    for index, part in enumerate(path_parts):
        if part.casefold() == "library":
            relative_parts = path_parts[index + 1:]
            if relative_parts:
                reconstructed_path = library_dir.joinpath(*relative_parts)
                if reconstructed_path.is_file():
                    return reconstructed_path.resolve()
            break

    # Final fallback: library/<book folder>/<filename>.
    if windows_path.parent.name and windows_path.name:
        fallback_path = library_dir / windows_path.parent.name / windows_path.name
        if fallback_path.is_file():
            return fallback_path.resolve()

    return None


ids = [b["id"] for b in books]
selected = st.session_state.get("selected_book_id", ids[0])
if selected not in ids:
    selected = ids[0]

book_id = st.selectbox(
    "Book",
    ids,
    index=ids.index(selected),
    format_func=lambda x: next(
        f"{b['title']} — {b['author']}" for b in books if b["id"] == x
    ),
)

st.session_state["selected_book_id"] = book_id
book, formats, files = get_book(book_id)

cover = None
cover_path = None
epub = None
epub_path = None

for file_record in files:
    file_type = file_record["file_type"]
    resolved_path = resolve_library_path(file_record["file_path"])

    if file_type == "cover" and resolved_path and cover is None:
        cover = file_record
        cover_path = resolved_path
    elif file_type == "epub" and resolved_path and epub is None:
        epub = file_record
        epub_path = resolved_path

left, right = st.columns([1, 2])

with left:
    if cover_path:
        st.image(str(cover_path), width=225)
    else:
        st.info("No cover saved")

with right:
    st.header(book["title"])

    if book["subtitle"]:
        st.subheader(book["subtitle"])

    st.write(f"**{book['author']}**")

    if book["rating"]:
        st.write("★" * book["rating"])

    st.write(f"**Status:** {book['status']}")
    st.write(f"**Genre:** {book['genre'] or '—'}")
    st.write(f"**Formats:** {', '.join(formats) if formats else '—'}")

    if book["isbn"]:
        st.write(f"**ISBN:** {book['isbn']}")

    if epub and epub_path:
        data = epub_path.read_bytes()
        st.download_button(
            "Download EPUB",
            data=data,
            file_name=epub["file_name"],
            mime="application/epub+zip",
        )

if book["review"]:
    st.subheader("My Review")
    st.write(book["review"])

if book["notes"]:
    st.subheader("Notes")
    st.write(book["notes"])
