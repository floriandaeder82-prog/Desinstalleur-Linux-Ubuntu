"""Panneau GTK 3, en français, du Désinstalleur Linux Ubuntu."""
import os
import threading
from functools import lru_cache
from textwrap import wrap
from pathlib import Path

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango

from catalogue import SOURCES, folded, inventory
from operations import DESCRIPTIONS, prepare, execute

TITLE = "Désinstalleur Linux Ubuntu"
ICON = "desinstalleur-linux-ubuntu"
BRAND = Path(__file__).resolve().parents[2] / "share/icons/hicolor/scalable/apps" / (ICON + ".svg")
FILTERS = [("all", "Toutes les sources"), *SOURCES.items(), ("packages", "Tous les paquets APT")]
COLUMNS = ("Application", "Éditeur / équipe", "Version", "Source", "Installé le", "Taille")
CSS = b"""
.heading {font-size: 150%; font-weight: bold;}
.subheading {font-size: 112%; font-weight: bold;}
.toolbar-area {padding: 17px 22px;}
.modebar {padding: 14px 22px;}
.modebar button {padding-left: 14px; padding-right: 14px; min-height: 29px;}
.modebar .destructive-action {font-weight: bold;}
.modebar button:checked:not(:disabled) {background-image: none; background-color: @theme_selected_bg_color;
    color: @theme_selected_fg_color; text-shadow: none; box-shadow: none;}
treeview.apps { -GtkTreeView-vertical-separator: 12; -GtkTreeView-horizontal-separator: 10; }
treeview.apps header button {padding: 7px 5px; font-weight: bold;}
treeview.apps header button:first-child {padding-left: 22px;}
iconview.apps cell {border-radius: 10px;}
.statusarea {padding: 8px 16px;}
"""


def style(widget, *names):
    for name in names:
        widget.get_style_context().add_class(name)
    return widget


def label(text="", *classes, clip=False):
    w = Gtk.Label(label=text, xalign=0)
    if clip:
        w.set_ellipsize(Pango.EllipsizeMode.END)
        w.set_width_chars(1)
    return style(w, *classes)


def stack(spacing=0):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)


def button(icon, text, action, toggle=False):
    w = Gtk.ToggleButton() if toggle else Gtk.Button()
    w.set_image(Gtk.Image.new_from_icon_name(icon + "-symbolic", Gtk.IconSize.BUTTON))
    w.set_tooltip_text(text)
    w.get_accessible().set_name(text)
    w.connect("clicked", action)
    return w


def file_icon(path, size):
    return GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path), size, size, True)


@lru_cache(maxsize=800)
def pixbuf(icon, key, size):
    theme = Gtk.IconTheme.get_default()
    for name in (icon, key, "application-x-executable", "package-x-generic", "image-missing"):
        if not name:
            continue
        try:
            if os.path.isabs(name):
                if Path(name).is_file():
                    return file_icon(name, size)
            elif "/" not in name:
                return theme.load_icon(name, size, Gtk.IconLookupFlags.FORCE_SIZE)
        except (GLib.Error, OSError):
            continue
    return None


def picture(app, size):
    fallback = app.key.split(":")[0] if app.kind != "appimage" else "application-x-executable"
    return pixbuf(app.icon, fallback, size)


def fmt_size(value):
    if not value:
        return "—"
    for unit in ["o", "Ko", "Mo", "Go", "To"]:
        if value < 1000 or unit == "To":
            s = f"{value:.1f}".removesuffix(".0").replace(".", ",")
            return f"{s} {unit}"
        value /= 1000


def sort_value(app, column):
    return (folded(app.name), folded(app.publisher), app.version.casefold(), app.source,
            app.date, app.size)[column]


def scroll(child):
    box = Gtk.ScrolledWindow()
    box.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
    box.add(child)
    return box


def threaded(job, complete):
    def worker():
        try:
            result = job()
        except Exception as exc:
            GLib.idle_add(complete, None, str(exc) or type(exc).__name__)
        else:
            GLib.idle_add(complete, result, None)
    threading.Thread(target=worker, daemon=True).start()


class Desinstalleur(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="org.local.DesinstalleurLinuxUbuntu",
                         flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.win = None
        self.apps = []
        self.errors = []
        self.grid_mode = False
        self.sort_by = 0
        self.reverse = False
        self.busy = False
        self.updating = False
        self.locked = False
        self.chosen = None
        self.last_width = 0

    def do_activate(self):
        if self.win:
            self.win.present()
            return
        GLib.set_application_name(TITLE)
        self.win = Gtk.ApplicationWindow(application=self, title=TITLE)
        monitor = self.win.get_display().get_primary_monitor() or self.win.get_display().get_monitor(0)
        area = monitor.get_workarea()
        self.win.set_default_size(min(1090, area.width - 20), min(730, area.height - 90))
        self.win.set_size_request(730, 470)
        self.win.connect("delete-event", self.on_close)
        self.win.connect("key-press-event", self.shortcuts)
        css = Gtk.CssProvider()
        css.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(self.win.get_screen(), css,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        theme = Gtk.IconTheme.get_default()
        for base in (Path(GLib.get_user_data_dir()) / "flatpak", Path("/var/lib/flatpak")):
            theme.append_search_path(str(base / "exports/share/icons"))
        theme.connect("changed", self.change_icons)
        try:
            self.logo = file_icon(BRAND, 44)
            self.win.set_icon(file_icon(BRAND, 96))
        except GLib.Error:
            self.logo = pixbuf("package-x-generic", "", 44)

        header = Gtk.HeaderBar(title=TITLE, show_close_button=True)
        self.win.set_titlebar(header)
        self.refresh_btn = button("view-refresh", "Actualiser la liste (F5)", self.refresh)
        header.pack_start(self.refresh_btn)
        header.pack_end(button("help-about", "Aide et informations", self.about))

        self.main = stack()
        self.win.add(self.main)
        self.make_toolbar()
        self.make_views()
        self.make_details()
        self.win.show_all()
        self.notice.hide()
        self.sort_button.hide()
        self.search.grab_focus()
        if os.geteuid() == 0:
            self.notify("Ouverture impossible", "Lancez cette application depuis votre session "
                        "habituelle. Les droits seront demandés au besoin.", True)
            self.quit()
            return
        self.refresh()

    def make_toolbar(self):
        bar = style(Gtk.Box(spacing=10), "toolbar-area")
        self.main.pack_start(bar, False, False, 0)
        self.headings = headings = stack(3)
        self.heading = label("Applications installées", "heading")
        self.summary = label("Lecture de l’inventaire…", "dim-label")
        headings.add(self.heading)
        headings.add(self.summary)
        bar.pack_start(headings, False, False, 0)
        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text("Rechercher une application…")
        self.search.set_width_chars(12)
        self.search.get_accessible().set_name("Rechercher")
        self.search.set_margin_start(12)
        self.search.set_max_length(256)
        self.search.connect("search-changed", self.populate)
        bar.pack_start(self.search, True, True, 0)
        self.source = Gtk.ComboBoxText()
        for key, name in FILTERS:
            self.source.append(key, name)
        self.source.set_active_id("all")
        self.source.set_tooltip_text("Filtrer par source d’installation")
        self.source.get_accessible().set_name("Source d’installation")
        self.source.connect("changed", self.change_source)
        bar.add(self.source)
        self.sort_button = Gtk.MenuButton()
        self.sort_button.set_image(Gtk.Image.new_from_icon_name("view-sort-ascending-symbolic",
                                                                Gtk.IconSize.BUTTON))
        self.sort_button.set_tooltip_text("Trier les vignettes")
        self.sort_menu = Gtk.Menu()
        self.sort_button.set_popup(self.sort_menu)
        bar.add(self.sort_button)
        switch = style(Gtk.Box(), "linked")
        self.list_button = button("view-list", "Liste détaillée (Ctrl+1)",
                                  lambda *_: self.choose_view(False), True)
        self.grid_button = button("view-grid", "Grandes icônes (Ctrl+2)",
                                  lambda *_: self.choose_view(True), True)
        self.list_button.set_active(True)
        switch.add(self.list_button)
        switch.add(self.grid_button)
        bar.add(switch)
        for w in (self.search, self.source, self.sort_button, switch):
            w.set_valign(Gtk.Align.CENTER)
        self.main.add(Gtk.Separator())
        self.notice = style(Gtk.Box(spacing=10), "statusarea")
        self.spin = Gtk.Spinner()
        self.notice.add(self.spin)
        self.message = label(clip=True)
        self.notice.pack_start(self.message, True, True, 0)
        self.more = Gtk.Button(label="Détails")
        self.more.connect("clicked", lambda *_: self.notify("Inventaire incomplet",
                                                            "\n\n".join(self.errors), True))
        self.notice.add(self.more)
        self.main.pack_start(self.notice, False, False, 0)

    def make_views(self):
        # Objets, deux tailles d'icônes, colonnes textuelles, légende et infobulle.
        self.store = Gtk.ListStore(object, GdkPixbuf.Pixbuf, GdkPixbuf.Pixbuf,
                                   str, str, str, str, str, str, str, str)
        self.pages = Gtk.Stack()
        self.main.pack_start(self.pages, True, True, 0)
        self.tree = style(Gtk.TreeView(model=self.store), "apps")
        self.tree.set_enable_search(False)
        self.tree.set_grid_lines(Gtk.TreeViewGridLines.HORIZONTAL)
        self.tree.set_tooltip_column(10)
        self.tree.get_selection().connect("changed", self.selection_changed)
        self.tree.connect("row-activated", self.start)
        self.columns = []
        for i, title in enumerate(COLUMNS):
            col = Gtk.TreeViewColumn(title=title)
            col.set_clickable(True)
            col.set_resizable(True)
            col.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
            col.set_fixed_width((238, 175, 145, 108, 121, 105)[i])
            col.set_min_width((170, 105, 90, 88, 100, 88)[i])
            col.set_expand(i in (0, 1, 2))
            if i == 0:
                icon = Gtk.CellRendererPixbuf()
                icon.set_fixed_size(62, 38)
                col.pack_start(icon, False)
                col.add_attribute(icon, "pixbuf", 1)
            cell = Gtk.CellRendererText(ellipsize=Pango.EllipsizeMode.END)
            if i == 0:
                cell.props.weight = Pango.Weight.SEMIBOLD
            if i == 5:
                cell.props.xalign = 1
                cell.props.xpad = 16
                col.set_alignment(0.85)
            col.pack_start(cell, True)
            col.add_attribute(cell, "text", i + 3)
            col.connect("clicked", lambda _, n=i: self.change_sort(n))
            self.tree.append_column(col)
            self.columns.append(col)
        self.pages.add_named(scroll(self.tree), "list")
        self.grid = style(Gtk.IconView.new(), "apps")
        self.grid.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.grid.set_tooltip_column(10)
        self.grid.set_item_width(146)
        self.grid.set_item_padding(8)
        self.grid.set_margin(12)
        self.grid.set_column_spacing(6)
        self.grid.set_row_spacing(10)
        self.grid.set_spacing(10)
        icon = Gtk.CellRendererPixbuf()
        icon.set_fixed_size(-1, 64)
        self.grid.pack_start(icon, False)
        self.grid.add_attribute(icon, "pixbuf", 2)
        text = Gtk.CellRendererText(alignment=Pango.Alignment.CENTER, xalign=.5,
                                    ellipsize=Pango.EllipsizeMode.END, width_chars=1)
        self.grid.pack_start(text, True)
        self.grid.add_attribute(text, "markup", 9)
        self.grid.connect("selection-changed", self.selection_changed)
        self.grid.connect("item-activated", self.start)
        self.pages.add_named(scroll(self.grid), "grid")
        empty = stack(10)
        empty.set_halign(Gtk.Align.CENTER)
        empty.set_valign(Gtk.Align.CENTER)
        empty.add(style(Gtk.Image.new_from_icon_name("system-search-symbolic",
                                                      Gtk.IconSize.DIALOG), "dim-label"))
        self.empty_title = label("Chargement des applications…", "subheading")
        self.empty_text = label("", "dim-label")
        for w in (self.empty_title, self.empty_text):
            w.set_xalign(.5)
            empty.add(w)
        self.reset = Gtk.Button(label="Réinitialiser les filtres", halign=Gtk.Align.CENTER)
        self.reset.connect("clicked", self.reset_filters)
        empty.add(self.reset)
        self.pages.add_named(empty, "empty")
        self.pages.set_visible_child_name("empty")
        self.update_sort()

    def make_details(self):
        self.main.add(Gtk.Separator())
        bar = style(Gtk.Box(spacing=14), "modebar")
        self.main.pack_end(bar, False, False, 0)
        self.art = Gtk.Image.new_from_pixbuf(self.logo)
        bar.add(self.art)
        details = stack(4)
        self.title = label("", "subheading", clip=True)
        self.subtitle = label("", "dim-label", clip=True)
        details.add(self.title)
        details.add(self.subtitle)
        bar.pack_start(details, True, True, 0)
        modes = style(Gtk.Box(valign=Gtk.Align.CENTER), "linked")
        self.simple = Gtk.RadioButton.new_with_label_from_widget(None, "Simple")
        self.deep = Gtk.RadioButton.new_with_label_from_widget(self.simple, "En profondeur")
        self.simple.set_active(True)
        for w in (self.simple, self.deep):
            w.set_mode(False)
            modes.add(w)
        bar.add(modes)
        self.remove = style(Gtk.Button(label="Désinstaller…", valign=Gtk.Align.CENTER),
                            "destructive-action")
        self.remove.set_image(Gtk.Image.new_from_icon_name("user-trash-symbolic", Gtk.IconSize.BUTTON))
        self.remove.set_always_show_image(True)
        self.remove.connect("clicked", self.start)
        bar.add(self.remove)
        self.show_details(None)
        self.win.connect("size-allocate", self.adapt)

    def adapt(self, _w, rect):
        # Les colonnes masquées sur petit écran restent dans l’infobulle et les détails.
        if rect.width != self.last_width:
            self.last_width = rect.width
            GLib.idle_add(self.layout)

    def layout(self):
        width = self.last_width
        self.columns[1].set_visible(width >= 915)
        self.columns[4].set_visible(width >= 1010)
        self.headings.set_visible(width >= 910)
        self.search.set_margin_start(12 if width >= 910 else 0)
        count = max(3, (width - 24) // 172)
        w = (width - 36) // count - 22
        self.grid.set_item_width(w)
        self.tree.queue_resize()

    def shortcuts(self, _, event):
        if event.keyval == Gdk.KEY_F5:
            self.refresh()
        elif event.state & Gdk.ModifierType.CONTROL_MASK and event.keyval == Gdk.KEY_f:
            self.search.grab_focus()
            self.search.select_region(0, -1)
        elif event.state & Gdk.ModifierType.CONTROL_MASK and event.keyval in (Gdk.KEY_1, Gdk.KEY_2):
            self.choose_view(event.keyval == Gdk.KEY_2)
        elif event.keyval == Gdk.KEY_Escape and self.search.get_text():
            self.search.set_text("")
        else:
            return False
        return True

    def change_icons(self, *_):
        pixbuf.cache_clear()
        if hasattr(self, "store") and self.apps:
            self.populate(keep=True)

    def on_close(self, *_):
        if self.locked:
            self.notify("Désinstallation en cours", "Attendez la fin de l’opération avant de fermer la fenêtre.")
            return True
        return False

    def change_source(self, *_):
        advanced = self.source.get_active_id() == "packages"
        self.heading.set_text("Paquets APT" if advanced else "Applications installées")
        self.columns[0].set_title("Paquet" if advanced else "Application")
        self.search.set_placeholder_text("Rechercher un paquet…" if advanced else
                                         "Rechercher une application…")
        self.populate()

    def reset_filters(self, *_):
        self.search.set_text("")
        self.source.set_active_id("all")
        self.search.grab_focus()

    def choose_view(self, grid):
        if self.updating or self.busy:
            return
        self.updating = True
        self.list_button.set_active(not grid)
        self.grid_button.set_active(grid)
        self.updating = False
        if grid != self.grid_mode:
            self.grid_mode = grid
            self.sort_button.set_visible(grid)
            self.populate(keep=True)

    def update_sort(self):
        for item in self.sort_menu.get_children():
            self.sort_menu.remove(item)
        for i, col in enumerate(self.columns):
            col.set_sort_indicator(self.sort_by == i)
            col.set_sort_order(Gtk.SortType.DESCENDING if self.reverse else Gtk.SortType.ASCENDING)
            arrow = (" ↓" if self.reverse else " ↑") if i == self.sort_by else ""
            item = Gtk.MenuItem(label=COLUMNS[i] + arrow)
            item.connect("activate", lambda _, n=i: self.change_sort(n))
            self.sort_menu.add(item)
        self.sort_menu.show_all()

    def change_sort(self, column):
        self.reverse = not self.reverse if column == self.sort_by else column in (4, 5)
        self.sort_by = column
        self.update_sort()
        self.populate(keep=True)

    def refresh(self, *_):
        if self.busy:
            return
        self.set_busy(True, "Lecture des applications installées…")
        self.reset.hide()
        self.simple.set_active(True)
        threaded(inventory, self.loaded)

    def loaded(self, result, error):
        self.apps, self.errors = result if result else ([], [error])
        pixbuf.cache_clear()
        self.set_busy(False)
        self.populate()

    def set_busy(self, busy, text=""):
        self.busy = busy
        for widget in (self.refresh_btn, self.source, self.search, self.pages,
                       self.list_button, self.grid_button, self.sort_button):
            widget.set_sensitive(not busy)
        for widget in (self.remove, self.simple, self.deep):
            widget.set_sensitive(self.chosen is not None and not busy)
        if busy:
            self.spin.start()
        else:
            self.spin.stop()
        self.spin.set_visible(busy)
        self.more.set_visible(not busy and bool(self.errors))
        self.message.set_text(text or ("Certaines sources sont indisponibles." if self.errors else ""))
        self.notice.set_visible(busy or bool(self.errors))

    def populate(self, *_, keep=False):
        if not hasattr(self, "store") or self.busy:
            return
        current = self.source.get_active_id()
        advanced = current == "packages"
        query = folded(self.search.get_text().strip())
        previous = self.chosen if keep else None
        def visible(d):
            if advanced:
                return d.kind == "apt"
            return current in ("all", d.kind) and (d.kind != "apt" or d.desktop)
        items = [d for d in self.apps if visible(d) and d.matches(query)]
        def sort_key(d):
            if self.sort_by == 0 and advanced:
                return d.key
            return sort_value(d, self.sort_by)
        items.sort(key=sort_key, reverse=self.reverse)
        self.updating = True
        self.tree.set_model(None)
        self.grid.set_model(None)
        self.store.clear()
        index = None
        for i, app in enumerate(items):
            if app == previous:
                index = i
            name = app.key if advanced else app.name
            size = fmt_size(app.size)
            date = "/".join(reversed(app.date.split("-"))) or "—"
            caption = GLib.markup_escape_text("\n".join(wrap(name, width=18, max_lines=2,
                                                             placeholder="…")))
            meta = app.source + ("  ·  " + size if app.size else "")
            tile = f"<b>{caption}</b>\n<span size='small'>{meta}</span>"
            tooltip = "\n".join(s for s in dict.fromkeys((app.name, app.detail, app.publisher,
                                 app.source + " · " + (app.version or "—"), date + " · " + size)) if s)
            self.store.append([app, picture(app, 36) if not self.grid_mode else None,
                               picture(app, 64) if self.grid_mode else None, name,
                               app.publisher or "—", app.version or "—", app.source, date, size,
                               tile, GLib.markup_escape_text(tooltip)])
        total = sum(a.size for a in items)
        noun = "paquet" if advanced else "application"
        count = f"{len(items)} {noun}" + ("s" if len(items) > 1 else "")
        self.summary.set_text(count + ("  ·  " + fmt_size(total) if total else ""))
        self.summary.set_tooltip_text("Somme des tailles disponibles, hors données personnelles.")
        if not items:
            self.empty_title.set_text("Aucun résultat" if query else "Aucune application à afficher")
            self.empty_text.set_text("Essayez un autre nom ou une autre source." if query else
                                     "Vérifiez le filtre ou actualisez l’inventaire.")
            self.reset.set_visible(bool(query) or current != "all")
            self.pages.set_visible_child_name("empty")
        else:
            active = self.grid if self.grid_mode else self.tree
            active.set_model(self.store)
            if not self.grid_mode:
                self.columns[self.sort_by].set_sort_indicator(True)
            self.pages.set_visible_child_name("grid" if self.grid_mode else "list")
            if index is not None:
                path = Gtk.TreePath.new_from_indices([index])
                if self.grid_mode:
                    self.grid.select_path(path)
                    self.grid.scroll_to_path(path, False, 0, 0)
                else:
                    self.tree.get_selection().select_path(path)
                    self.tree.scroll_to_cell(path, None, False, 0, 0)
            elif self.grid_mode:
                self.grid.unselect_all()
            else:
                self.tree.get_selection().unselect_all()
        self.updating = False
        self.show_details(previous if index is not None else None)

    def selection_changed(self, *_):
        if self.updating or self.busy:
            return
        if self.grid_mode:
            paths = self.grid.get_selected_items()
            app = self.store[paths[0]][0] if paths else None
        else:
            model, it = self.tree.get_selection().get_selected()
            app = model[it][0] if it is not None else None
        self.show_details(app)

    def show_details(self, app):
        if app != self.chosen:
            self.simple.set_active(True)
        self.chosen = app
        if app:
            self.art.set_from_pixbuf(picture(app, 44))
            title = app.name
            subtitle = "  ·  ".join(filter(None, (app.detail, app.source, fmt_size(app.size) if app.size else "")))
            self.simple.set_tooltip_text(DESCRIPTIONS[app.kind][0])
            self.deep.set_tooltip_text(DESCRIPTIONS[app.kind][1])
        else:
            self.art.set_from_pixbuf(self.logo)
            title = "Sélectionnez une application"
            subtitle = "Vérifiez les détails avant de confirmer."
            self.simple.set_tooltip_text("Désinstallation standard")
            self.deep.set_tooltip_text("Options de nettoyage selon la source")
        for w, value in ((self.title, title), (self.subtitle, subtitle)):
            w.set_text(value)
            w.set_tooltip_text(value)
        for w in (self.simple, self.deep, self.remove):
            w.set_sensitive(app is not None and not self.busy)

    def start(self, *_):
        if self.busy or self.chosen is None:
            return
        app, deep = self.chosen, self.deep.get_active()
        self.set_busy(True, "Vérification de la désinstallation…")
        threaded(lambda: prepare(app, deep), self.ready)

    def ready(self, plan, error):
        if error:
            self.set_busy(False)
            self.notify("Désinstallation impossible", error, True)
            return
        selected = self.confirm(plan)
        if selected is None:
            self.set_busy(False)
            return
        self.locked = True
        self.set_busy(True, "Désinstallation en cours…")
        threaded(lambda: execute(plan, selected), self.finished)

    def finished(self, skipped, error):
        self.locked = False
        self.set_busy(False)
        if error:
            self.notify("Désinstallation interrompue", error, True)
        elif skipped:
            self.notify("Logiciel désinstallé", "Ces éléments n’ont pas pu être mis à la "
                        "corbeille et ont été conservés.\n\n" + "\n".join(skipped), True)
        else:
            text = ("Le fichier a été déplacé dans la corbeille." if self.chosen.kind == "appimage"
                    else f"« {self.chosen.name} » a été désinstallé.")
            self.notify("Désinstallation terminée", text)
        self.refresh()

    def dialog(self, title):
        box = Gtk.Dialog(title=title, transient_for=self.win, modal=True, resizable=True,
                         destroy_with_parent=True)
        box.set_default_size(510, -1)
        box.get_content_area().set_border_width(10)
        return box

    def content(self, box, area):
        view = scroll(area)
        view.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        view.set_max_content_height(410)
        view.set_propagate_natural_height(True)
        box.get_content_area().pack_start(view, True, True, 0)

    def paragraph(self, area, text, *classes, selectable=False):
        item = label(text, *classes)
        item.set_line_wrap(True)
        item.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        item.set_max_width_chars(52)
        item.set_selectable(selectable)
        area.add(item)
        return item

    def confirm(self, plan):
        app = plan.app
        box = self.dialog("Confirmer la désinstallation")
        area = stack(12)
        area.set_border_width(12)
        header = Gtk.Box(spacing=14)
        header.add(Gtk.Image.new_from_pixbuf(picture(app, 52)))
        text = stack(4)
        self.paragraph(text, app.name, "heading")
        mode = "En profondeur" if plan.deep else "Simple"
        self.paragraph(text, app.source + "  ·  Désinstallation " + mode.lower(), "dim-label")
        header.pack_start(text, True, True, 0)
        area.add(header)
        area.add(Gtk.Separator())
        self.paragraph(area, plan.explanation)
        if plan.removals:
            self.paragraph(area, "Paquets concernés par la simulation APT", "subheading")
            labels = {a.key: a.name for a in self.apps if a.kind == "apt" and a.desktop}
            lines = []
            for key in plan.removals:
                name = labels.get(key)
                lines.append(f"{name} ({key})" if name and name != key else key)
            if len(lines) > 1:
                self.paragraph(area, "Attention, APT retirera aussi les autres paquets de cette liste.")
            self.paragraph(area, "\n".join("•  " + line for line in lines), selectable=True)
            others = sorted(set(app.aliases) - {app.name})
            if others:
                self.paragraph(area, "Autres lanceurs du paquet — " + ", ".join(others))
        else:
            self.paragraph(area, app.detail, "dim-label", selectable=True)
        options = []
        if plan.optional:
            area.add(Gtk.Separator())
            self.paragraph(area, "À mettre aussi à la corbeille", "subheading")
            self.paragraph(area, "Vérifiez chaque chemin. Ces dossiers peuvent contenir des "
                           "fichiers personnels ou servir à une autre application.", "dim-label")
            for item in plan.optional:
                check = Gtk.CheckButton()
                self.paragraph(check, str(item.path))
                area.add(check)
                options.append((check, item))
        elif plan.deep and app.kind in ("apt", "pipx", "appimage"):
            self.paragraph(area, "Aucun élément personnel supplémentaire détecté. "
                           "Les autres fichiers de votre compte seront conservés.", "dim-label")
        elif not plan.deep and app.kind == "apt":
            self.paragraph(area, "Les réglages personnels de votre compte sont conservés.", "dim-label")
        self.content(box, area)
        cancel = box.add_button("Annuler", Gtk.ResponseType.CANCEL)
        action = style(box.add_button("Désinstaller", Gtk.ResponseType.OK), "destructive-action")
        if len(plan.removals) > 1 or (plan.deep and app.kind in ("snap", "flatpak")):
            if app.kind == "flatpak":
                self.paragraph(area, str(Path.home() / ".var/app" / app.key), selectable=True)
            ack = Gtk.CheckButton()
            self.paragraph(ack, f"J’accepte le retrait des {len(plan.removals)} paquets."
                           if plan.removals else "J’accepte la suppression de ces données.")
            area.add(ack)
            action.set_sensitive(False)
            ack.connect("toggled", lambda w: action.set_sensitive(w.get_active()))
        box.set_default_response(Gtk.ResponseType.CANCEL)
        box.show_all()
        cancel.grab_focus()
        response = box.run()
        answer = None
        if response == Gtk.ResponseType.OK and action.get_sensitive():
            answer = tuple(item for check, item in options if check.get_active())
        box.destroy()
        return answer

    def notify(self, title, body, warning=False):
        box = self.dialog(title)
        area = stack(10)
        area.set_border_width(12)
        self.paragraph(area, title, "subheading")
        self.paragraph(area, body, selectable=warning)
        self.content(box, area)
        box.add_button("Fermer", Gtk.ResponseType.CLOSE)
        box.show_all()
        box.run()
        box.destroy()

    def about(self, *_):
        self.notify(TITLE + "  ·  2.0.0",
                    "Sélectionnez une application, choisissez le mode puis cliquez sur "
                    "« Désinstaller… ». Vous pourrez annuler après avoir lu le récapitulatif.\n\n"
                    "Le mode simple utilise la procédure habituelle. Le mode en profondeur "
                    "peut aussi retirer des réglages ou des données, selon le format.\n\n"
                    "La source « Tous les paquets APT » inclut des composants techniques. "
                    "Une partie des paquets système est protégée.\n\n"
                    "Les tailles connues sont indicatives. La date provient des journaux dpkg. "
                    "L’équipe de maintenance peut apparaître à la place de l’éditeur. "
                    "Un tiret indique une information indisponible.\n\n"
                    "Ctrl+F pour chercher  ·  Ctrl+1 et Ctrl+2 pour changer de vue  ·  F5 pour actualiser.")
