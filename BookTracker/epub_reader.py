"""Simple embedded EPUB reader for BookTracker.

No Streamlit page routing. The reader stays inside Book Details.
"""
from __future__ import annotations

import base64
import hashlib
import mimetypes
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

import ebooklib
import streamlit as st
import streamlit.components.v1 as components
from bs4 import BeautifulSoup
from ebooklib import epub


@dataclass(frozen=True)
class Chapter:
    title: str
    name: str
    content: str


THEMES = {
    "Light": ("#ffffff", "#202124", "#2563eb"),
    "Sepia": ("#f4ecd8", "#3f3528", "#8a4b08"),
    "Dark": ("#15171a", "#e8eaed", "#8ab4f8"),
}


def _db(db_path):
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    return con


def _ensure_schema(db_path):
    with _db(db_path) as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS reading_progress (
                book_id INTEGER PRIMARY KEY,
                chapter_index INTEGER NOT NULL DEFAULT 0,
                progress_percent REAL NOT NULL DEFAULT 0,
                theme TEXT NOT NULL DEFAULT 'Light',
                font_size INTEGER NOT NULL DEFAULT 19,
                reader_width INTEGER NOT NULL DEFAULT 760,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS epub_bookmarks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                book_id INTEGER NOT NULL,
                chapter_index INTEGER NOT NULL,
                chapter_title TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(book_id, chapter_index)
            )
        """)


def _load_progress(db_path, book_id):
    _ensure_schema(db_path)
    with _db(db_path) as con:
        row = con.execute(
            "SELECT * FROM reading_progress WHERE book_id=?", (book_id,)
        ).fetchone()
    return dict(row) if row else {
        "chapter_index": 0, "progress_percent": 0,
        "theme": "Light", "font_size": 19, "reader_width": 760,
    }


def _save_progress(db_path, book_id, chapter, percent, theme, font_size, width):
    _ensure_schema(db_path)
    with _db(db_path) as con:
        con.execute("""
            INSERT INTO reading_progress
                (book_id, chapter_index, progress_percent, theme, font_size, reader_width, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(book_id) DO UPDATE SET
                chapter_index=excluded.chapter_index,
                progress_percent=excluded.progress_percent,
                theme=excluded.theme,
                font_size=excluded.font_size,
                reader_width=excluded.reader_width,
                updated_at=CURRENT_TIMESTAMP
        """, (book_id, chapter, percent, theme, font_size, width))


def _list_bookmarks(db_path, book_id):
    _ensure_schema(db_path)
    with _db(db_path) as con:
        return con.execute(
            "SELECT id, chapter_index, chapter_title, created_at "
            "FROM epub_bookmarks WHERE book_id=? ORDER BY chapter_index",
            (book_id,),
        ).fetchall()


def _add_bookmark(db_path, book_id, chapter_index, chapter_title):
    _ensure_schema(db_path)
    with _db(db_path) as con:
        con.execute(
            "INSERT OR REPLACE INTO epub_bookmarks "
            "(book_id, chapter_index, chapter_title, created_at) "
            "VALUES (?, ?, ?, CURRENT_TIMESTAMP)",
            (book_id, chapter_index, chapter_title),
        )


def _delete_bookmark(db_path, bookmark_id):
    with _db(db_path) as con:
        con.execute("DELETE FROM epub_bookmarks WHERE id=?", (bookmark_id,))


def _resolve_relative(base_name, source):
    source = unquote(source.split("#", 1)[0].split("?", 1)[0])
    parts = []
    for part in (PurePosixPath(base_name).parent / source).parts:
        if part in ("", "."):
            continue
        if part == "..":
            if parts:
                parts.pop()
        else:
            parts.append(part)
    return "/".join(parts).lstrip("/")


def _resources(book):
    result = {}
    for item in book.get_items():
        if item.get_type() == ebooklib.ITEM_IMAGE:
            name = unquote(item.get_name()).lstrip("/")
            media = item.media_type or mimetypes.guess_type(name)[0] or "application/octet-stream"
            result[name] = (media, item.get_content())
    return result


def _chapter_html(raw, name, resources):
    soup = BeautifulSoup(raw, "html.parser")
    for tag in soup.find_all(["script", "iframe", "object", "embed", "form"]):
        tag.decompose()
    for tag in soup.find_all(True):
        for attr in list(tag.attrs):
            if attr.lower().startswith("on"):
                del tag.attrs[attr]
    for img in soup.find_all("img"):
        src = img.get("src")
        if not src or src.startswith("data:"):
            continue
        resource = resources.get(_resolve_relative(name, src))
        if resource:
            media, data = resource
            img["src"] = f"data:{media};base64,{base64.b64encode(data).decode('ascii')}"
        else:
            img.decompose()

    # EPUB chapter links are relative paths inside the EPUB archive. In a
    # Streamlit iframe those paths are treated as Streamlit page routes,
    # producing the misleading "Page not found" dialog. Disable internal
    # EPUB links; chapter navigation is provided by the selector/buttons.
    for link in soup.find_all("a"):
        # Replace every EPUB anchor with a non-clickable span. This removes
        # href, xlink:href, target, and any anchor behavior completely.
        span = soup.new_tag("span")
        span["class"] = "epub-link-disabled"
        span.extend(list(link.contents))
        link.replace_with(span)

    body = soup.body
    return "".join(str(x) for x in body.contents) if body else str(soup)


def _title(raw, fallback):
    soup = BeautifulSoup(raw, "html.parser")
    heading = soup.find(["h1", "h2", "h3"])
    if heading:
        text = heading.get_text(" ", strip=True)
        if text:
            return text
    if soup.title:
        text = soup.title.get_text(" ", strip=True)
        if text:
            return text
    return fallback


@st.cache_data(show_spinner=False)
def _read_epub(path_string, modified_ns, parser_version):
    del modified_ns, parser_version
    book = epub.read_epub(path_string, options={"ignore_ncx": False})
    resources = _resources(book)
    documents = {item.get_id(): item for item in book.get_items_of_type(ebooklib.ITEM_DOCUMENT)}

    ordered = []
    seen = set()

    # Primary EPUB reading order.
    for entry in book.spine:
        item_id = entry[0] if isinstance(entry, tuple) else entry
        item = documents.get(item_id)
        if item is not None and item_id not in seen:
            ordered.append(item)
            seen.add(item_id)

    # Some EPUB producers omit real content documents from the spine.
    for item in book.get_items_of_type(ebooklib.ITEM_DOCUMENT):
        if item.get_id() in seen:
            continue
        props = set(getattr(item, "properties", []) or [])
        lower = item.get_name().casefold()
        if "nav" in props or lower.endswith(("nav.xhtml", "toc.xhtml", "toc.html")):
            continue
        text = BeautifulSoup(item.get_content(), "html.parser").get_text(" ", strip=True)
        if len(text) >= 40:
            ordered.append(item)
            seen.add(item.get_id())

    chapters = []
    for i, item in enumerate(ordered, start=1):
        raw = item.get_content()
        chapters.append(Chapter(
            title=_title(raw, f"Section {i}"),
            name=item.get_name(),
            content=_chapter_html(raw, item.get_name(), resources),
        ))

    if not chapters:
        raise ValueError("No readable HTML/XHTML sections were found in this EPUB.")
    return chapters


def _document(chapter, theme, font_size, width):
    bg, fg, link = THEMES[theme]
    content = re.sub(r"<style\b[^>]*>.*?</style>", "", chapter.content, flags=re.I | re.S)
    color_scheme = "dark" if theme == "Dark" else "light"
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{{color-scheme:{color_scheme}}}*{{box-sizing:border-box}}html,body{{margin:0;background:{bg};color:{fg}}}
body{{font-family:Georgia,'Times New Roman',serif;font-size:{font_size}px;line-height:1.75}}
main{{max-width:{width}px;margin:auto;padding:32px 28px 80px}}p{{margin:0 0 1.1em}}h1,h2,h3{{line-height:1.25}}
.epub-link-disabled{{color:inherit;text-decoration:none;cursor:default}}img,svg{{max-width:100%;height:auto;display:block;margin:1em auto}}pre{{white-space:pre-wrap}}
</style></head><body><main>{content}</main></body></html>"""


def render_epub_reader(*, book_id, epub_path, db_path="data/booktracker.db", book_title=None, reader_height=760):
    path = Path(epub_path)
    if not path.is_file():
        st.error(f"EPUB file not found: {path}")
        return

    try:
        chapters = _read_epub(str(path.resolve()), path.stat().st_mtime_ns, "anchors-disabled-v3")
    except Exception as exc:
        st.error(f"BookTracker could not read this EPUB: {exc}")
        return

    saved = _load_progress(db_path, int(book_id))
    prefix = "reader_" + hashlib.sha1(f"{book_id}:{path}".encode()).hexdigest()[:10]
    selector_key = f"{prefix}_selector"

    if selector_key not in st.session_state:
        st.session_state[selector_key] = max(
            0, min(int(saved["chapter_index"]), len(chapters) - 1)
        )

    def previous():
        st.session_state[selector_key] = max(
            0, int(st.session_state[selector_key]) - 1
        )

    def next_chapter():
        st.session_state[selector_key] = min(
            len(chapters) - 1, int(st.session_state[selector_key]) + 1
        )

    st.subheader(f"📖 {book_title or path.stem}")
    st.caption(f"{len(chapters)} readable sections")

    st.selectbox(
        "Chapter / section",
        options=list(range(len(chapters))),
        format_func=lambda i: f"{i + 1}. {chapters[i].title}",
        key=selector_key,
    )
    current = int(st.session_state[selector_key])

    with st.expander("Reader settings"):
        c1, c2, c3 = st.columns(3)
        with c1:
            saved_theme = saved.get("theme", "Light")
            if saved_theme not in THEMES:
                saved_theme = "Light"
            theme = st.selectbox(
                "Theme", list(THEMES),
                index=list(THEMES).index(saved_theme),
                key=f"{prefix}_theme",
            )
        with c2:
            font_size = st.slider(
                "Font size", 14, 30, int(saved.get("font_size", 19)),
                key=f"{prefix}_font",
            )
        with c3:
            width = st.slider(
                "Reading width", 520, 1100,
                int(saved.get("reader_width", 760)), 20,
                key=f"{prefix}_width",
            )

    left, center, right = st.columns([1, 2, 1])
    with left:
        st.button(
            "◀ Previous", on_click=previous,
            disabled=current == 0, use_container_width=True,
            key=f"{prefix}_previous",
        )
    with center:
        percent = ((current + 1) / len(chapters)) * 100
        st.markdown(
            f"<div style='text-align:center'><b>{current + 1} of {len(chapters)}</b> · {percent:.0f}%</div>",
            unsafe_allow_html=True,
        )
    with right:
        st.button(
            "Next ▶", on_click=next_chapter,
            disabled=current == len(chapters) - 1,
            use_container_width=True, key=f"{prefix}_next",
        )

    st.progress(percent / 100)
    components.html(
        _document(chapters[current], theme, font_size, width),
        height=reader_height, scrolling=True,
    )
    _save_progress(
        db_path, int(book_id), current, percent, theme, font_size, width
    )

    st.divider()
    bookmark_col, label_col = st.columns([1, 3])
    with bookmark_col:
        current_bookmarked = any(
            int(row["chapter_index"]) == current
            for row in _list_bookmarks(db_path, int(book_id))
        )
        if st.button(
            "🔖 Bookmarked" if current_bookmarked else "🔖 Add bookmark",
            disabled=current_bookmarked,
            use_container_width=True,
            key=f"{prefix}_add_bookmark",
        ):
            _add_bookmark(
                db_path, int(book_id), current, chapters[current].title
            )
            st.rerun()
    with label_col:
        st.caption(f"Bookmark section {current + 1}: {chapters[current].title}")

    bookmarks = _list_bookmarks(db_path, int(book_id))
    with st.expander(f"Bookmarks ({len(bookmarks)})"):
        if not bookmarks:
            st.caption("No bookmarks yet.")
        else:
            for row in bookmarks:
                b_index = int(row["chapter_index"])
                b_id = int(row["id"])
                cols = st.columns([5, 1, 1])
                with cols[0]:
                    st.write(f"**{b_index + 1}. {row['chapter_title']}**")
                with cols[1]:
                    st.button(
                        "Go", key=f"{prefix}_bookmark_go_{b_id}",
                        on_click=lambda index=b_index: st.session_state.__setitem__(selector_key, index),
                        use_container_width=True,
                    )
                with cols[2]:
                    if st.button(
                        "✕", key=f"{prefix}_bookmark_delete_{b_id}",
                        use_container_width=True,
                    ):
                        _delete_bookmark(db_path, b_id)
                        st.rerun()


__all__ = ["render_epub_reader"]
