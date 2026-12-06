import os
import sqlite3
import sys
from datetime import datetime
from typing import Dict, List

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib, Gtk, Pango


class DatabaseManager:
    def __init__(self, db_path: str):
        self.db_path = db_path

    def init_database(self) -> None:
        with sqlite3.connect(self.db_path) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS entries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    content TEXT NOT NULL,
                    timestamp DATETIME NOT NULL
                )
            """)

    def load_journal(self) -> List[Dict[str, any]]:
        with sqlite3.connect(self.db_path) as db:
            rows = db.execute(
                "SELECT id, content, timestamp FROM entries ORDER BY timestamp DESC"
            ).fetchall()

            return [
                {
                    "id": row[0],
                    "content": row[1],
                    "timestamp": datetime.fromisoformat(row[2]),
                }
                for row in rows
            ]

    def write_entry(self, content: str) -> None:
        if not content.strip():
            return
        with sqlite3.connect(self.db_path) as db:
            db.execute(
                "INSERT INTO entries (content, timestamp) VALUES (?, ?)",
                (content.strip(), datetime.now().isoformat()),
            )

    def delete_entry(self, row_id: int) -> None:
        with sqlite3.connect(self.db_path) as db:
            db.execute("DELETE FROM entries WHERE id = ?", (row_id,))

    def edit_entry(self, row_id: int, new_content: str) -> None:
        with sqlite3.connect(self.db_path) as db:
            db.execute(
                "UPDATE entries SET content = ? WHERE id = ?",
                (new_content.strip(), row_id),
            )

    def wipe_journal(self) -> None:
        with sqlite3.connect(self.db_path) as db:
            db.execute("DELETE FROM entries")


class JournalWindow(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="pynote")
        self.set_default_size(800, 600)

        self.db = DatabaseManager("journal.db")
        self.db.init_database()
        
        # Dictionary to hold all entry widgets in RAM for instant client-side filtering
        self.entry_widgets: Dict[int, Gtk.Widget] = {}

        self.setup_ui()
        self.refresh_entries()

    def setup_ui(self):
        main_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.set_child(main_box)

        header_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        header_box.set_margin_top(10)
        header_box.set_margin_bottom(10)
        header_box.set_margin_start(10)
        header_box.set_margin_end(10)

        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_hexpand(True)
        self.search_entry.set_placeholder_text("Search by keyword or ID...")
        self.search_entry.connect("search-changed", self.on_search_changed)
        header_box.append(self.search_entry)

        wipe_btn = Gtk.Button(label="Wipe Journal")
        wipe_btn.add_css_class("destructive-action")
        wipe_btn.connect("clicked", self.on_wipe_clicked)
        header_box.append(wipe_btn)

        main_box.append(header_box)
        main_box.append(Gtk.Separator())

        self.scrolled_window = Gtk.ScrolledWindow()
        self.scrolled_window.set_vexpand(True)
        self.scrolled_window.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        main_box.append(self.scrolled_window)

        self.entries_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.entries_box.set_margin_top(10)
        self.entries_box.set_margin_bottom(10)
        self.entries_box.set_margin_start(20)
        self.entries_box.set_margin_end(20)
        self.entries_box.set_hexpand(True)
        self.scrolled_window.set_child(self.entries_box)

        main_box.append(Gtk.Separator())

        input_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        input_box.set_margin_top(10)
        input_box.set_margin_bottom(10)
        input_box.set_margin_start(10)
        input_box.set_margin_end(10)

        text_scroll = Gtk.ScrolledWindow()
        text_scroll.set_hexpand(True)
        text_scroll.set_min_content_height(80)

        self.textview = Gtk.TextView()
        self.textview.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        text_scroll.set_child(self.textview)
        input_box.append(text_scroll)

        add_btn = Gtk.Button(label="Post Entry")
        add_btn.add_css_class("suggested-action")
        add_btn.connect("clicked", self.on_add_clicked)
        input_box.append(add_btn)

        main_box.append(input_box)

    def refresh_entries(self):
        while child := self.entries_box.get_first_child():
            self.entries_box.remove(child)
        self.entry_widgets.clear()

        # load all entries from DB into memory
        entries = self.db.load_journal()

        for entry in entries:
            widget = self.create_entry_widget(entry)
            self.entry_widgets[entry["id"]] = widget
            self.entries_box.append(widget)

        # apply current search filter (in case search text persists after an edit/delete)
        self.apply_search_filter(self.search_entry.get_text().strip().lower())

    def create_entry_widget(self, entry: dict) -> Gtk.Widget:
        frame = Gtk.Frame()
        frame.set_hexpand(True)

        frame.entry_id = entry["id"]
        frame.entry_content = entry["content"]

        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        vbox.set_hexpand(True)
        vbox.set_margin_top(10)
        vbox.set_margin_bottom(10)
        vbox.set_margin_start(10)
        vbox.set_margin_end(10)

        hbox_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)

        date_str = entry["timestamp"].strftime("%m/%d/%Y @ %I:%M %p")
        time_diff = self.calculate_time_diff_string(entry["timestamp"])

        header_label = Gtk.Label()
        header_label.set_margin_top(4)
        header_label.set_margin_bottom(4)
        header_label.set_markup(
            f"<span size='11000'>"
            f"<b>[ID: {entry['id']}]</b> "
            f"<span fgcolor='gray'>{date_str} — <i>{time_diff}</i></span>"
            f"</span>"
        )
        header_label.set_halign(Gtk.Align.START)
        header_label.set_hexpand(True)
        hbox_top.append(header_label)

        show_btn = Gtk.Button(icon_name="go-top-symbolic")
        show_btn.set_tooltip_text("Show in full journal")
        show_btn.set_visible(False)  # Hidden by default, shown only during search matches
        show_btn.connect("clicked", lambda b, e_id=entry["id"]: self.on_show_in_list_clicked(e_id))
        hbox_top.append(show_btn)
        
        # Store reference to toggle visibility during search
        frame.show_btn = show_btn
        # -------------------------------------

        del_btn = Gtk.Button(icon_name="user-trash-symbolic")
        del_btn.connect("clicked", lambda b, e_id=entry["id"]: self.on_delete_clicked(e_id))
        hbox_top.append(del_btn)

        edit_btn = Gtk.Button(icon_name="edit-symbolic")
        hbox_top.append(edit_btn)

        vbox.append(hbox_top)

        content_stack = Gtk.Stack()
        content_stack.set_hexpand(True)
        content_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)

        content_label = Gtk.Label(label=entry["content"])
        content_label.set_name("entry_content")
        content_label.set_halign(Gtk.Align.FILL)
        content_label.set_xalign(0.0)
        content_label.set_hexpand(True)
        content_label.set_wrap(True)
        content_label.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        content_label.set_selectable(True)
        
        content_stack.add_named(content_label, "view")

        edit_container = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        
        edit_scroll = Gtk.ScrolledWindow()
        edit_scroll.set_hexpand(True)
        edit_scroll.set_min_content_height(60)
        
        edit_textview = Gtk.TextView()
        edit_textview.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        edit_scroll.set_child(edit_textview)
        edit_container.append(edit_scroll)

        edit_actions = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        edit_actions.set_valign(Gtk.Align.CENTER)
        
        save_btn = Gtk.Button(icon_name="object-select-symbolic")
        save_btn.add_css_class("suggested-action")
        
        cancel_btn = Gtk.Button(icon_name="window-close-symbolic")
        cancel_btn.add_css_class("destructive-action")
        
        edit_actions.append(save_btn)
        edit_actions.append(cancel_btn)
        edit_container.append(edit_actions)
        
        content_stack.add_named(edit_container, "edit")
        vbox.append(content_stack)

        def switch_to_edit(btn):
            buffer = edit_textview.get_buffer()
            buffer.set_text(entry["content"])
            edit_btn.set_sensitive(False)
            del_btn.set_sensitive(False)
            content_stack.set_visible_child_name("edit")

        def switch_to_view(btn):
            edit_btn.set_sensitive(True)
            del_btn.set_sensitive(True)
            content_stack.set_visible_child_name("view")

        def save_changes(btn):
            buffer = edit_textview.get_buffer()
            start, end = buffer.get_bounds()
            new_text = buffer.get_text(start, end, True)
            if new_text.strip() and new_text.strip() != entry["content"]:
                self.db.edit_entry(entry["id"], new_text)
                self.refresh_entries()
            else:
                switch_to_view(None)

        edit_btn.connect("clicked", switch_to_edit)
        cancel_btn.connect("clicked", switch_to_view)
        save_btn.connect("clicked", save_changes)

        frame.set_child(vbox)
        return frame

    def calculate_time_diff_string(self, timestamp: datetime) -> str:
        delta = datetime.now() - timestamp
        weeks = delta.days // 7
        days = delta.days
        hours = delta.seconds // 3600
        return f"{days}d {hours}h ago ({weeks} weeks)"

    def on_search_changed(self, search_entry):
        """Instantly filters visible widgets without touching the database."""
        query = search_entry.get_text().strip().lower()
        self.apply_search_filter(query)

    def apply_search_filter(self, query: str):
        """Toggles widget visibility based on the search query."""
        for entry_id, widget in self.entry_widgets.items():
            content = widget.entry_content.lower()
            id_str = str(entry_id)

            is_match = (not query) or (id_str == query) or (query in content)

            widget.set_visible(is_match)

            if hasattr(widget, 'show_btn'):
                widget.show_btn.set_visible(is_match and bool(query))

    def on_show_in_list_clicked(self, entry_id: int):
        """Exits search mode and scrolls to the specific entry."""
        self.search_entry.set_text("")
        
        for widget in self.entry_widgets.values():
            widget.set_visible(True)
            if hasattr(widget, 'show_btn'):
                widget.show_btn.set_visible(False)

        target_widget = self.entry_widgets.get(entry_id)
        if target_widget:
            GLib.idle_add(self._do_scroll_to_widget, target_widget)

    def _do_scroll_to_widget(self, target_widget: Gtk.Widget):
        """Helper to calculate Y position and scroll the window."""
        success, x, y = target_widget.translate_coordinates(self.entries_box, 0, 0)
        if success:
            adj = self.scrolled_window.get_vadjustment()
            max_val = adj.get_upper() - adj.get_page_size()
            scroll_val = max(0.0, min(y, max_val))
            adj.set_value(scroll_val)
        return False 

    def on_add_clicked(self, button):
        buffer = self.textview.get_buffer()
        start, end = buffer.get_bounds()
        text = buffer.get_text(start, end, True)

        if text.strip():
            self.db.write_entry(text)
            buffer.set_text("")
            self.refresh_entries()

            vadjustment = self.scrolled_window.get_vadjustment()
            vadjustment.set_value(vadjustment.get_lower())

    def on_delete_clicked(self, entry_id):
        self.db.delete_entry(entry_id)
        self.refresh_entries()

    def on_wipe_clicked(self, button):
        dialog = Gtk.MessageDialog(
            transient_for=self, modal=True, message_type=Gtk.MessageType.WARNING
        )
        dialog.props.text = "Wipe Journal"
        dialog.props.secondary_text = "Are you absolutely sure you want to wipe all entries? This action cannot be undone."

        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        wipe_button = dialog.add_button("Wipe Everything", Gtk.ResponseType.YES)
        wipe_button.add_css_class("destructive-action")

        dialog.connect("response", self.on_wipe_dialog_response)
        dialog.present()

    def on_wipe_dialog_response(self, dialog, response_id):
        if response_id == Gtk.ResponseType.YES:
            self.db.wipe_journal()
            self.refresh_entries()
        dialog.destroy()


class JournalApp(Gtk.Application):
    def __init__(self):
        super().__init__(
            application_id="com.example.PyNoteGTK4",
            flags=Gio.ApplicationFlags.FLAGS_NONE,
        )

    def do_activate(self):
        win = self.props.active_window
        if not win:
            win = JournalWindow(self)
        win.present()


if __name__ == "__main__":
    app = JournalApp()
    exit_status = app.run(sys.argv)
    sys.exit(exit_status)