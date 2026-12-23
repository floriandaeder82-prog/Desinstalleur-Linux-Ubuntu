"""First-run language chooser and language preference dialog."""
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
import i18n


STYLE = b"""
.language-title {font-size: 160%; font-weight: bold;}
.language-item {padding: 8px 12px; min-height: 25px; border-radius: 9px;}
.language-item:checked {
  background-image: none;
  background-color: alpha(@theme_selected_bg_color, 0.12);
  border: 2px solid @theme_selected_bg_color;
  box-shadow: none;
  color: @theme_fg_color;
  padding: 7px 11px;
  text-shadow: none;
}
.language-item:checked image {color: @theme_selected_bg_color;}
.language-code {font-size: 85%; font-weight: bold;}
.language-next {font-weight: bold; padding: 5px 20px;}
"""


def direction(code):
    return Gtk.TextDirection.RTL if code == "ar" else Gtk.TextDirection.LTR


class LanguageDialog(Gtk.Dialog):
    def __init__(self, parent, logo, setting=None):
        super().__init__(title="Soft Uninstaller", modal=True, resizable=False,
                         transient_for=parent, use_header_bar=False)
        self.first = setting is None
        self.choices = {}
        self.marks = {}
        self.setting = setting or i18n.SYSTEM
        header = Gtk.HeaderBar(title="Soft Uninstaller", show_close_button=True)
        self.set_titlebar(header)
        self.set_icon(logo)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        body.set_border_width(22)
        self.get_content_area().pack_start(body, True, True, 0)
        heading = Gtk.Box(spacing=14)
        heading.add(Gtk.Image.new_from_pixbuf(logo))
        labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3, valign=Gtk.Align.CENTER)
        self.title_label = Gtk.Label(xalign=0)
        self.title_label.get_style_context().add_class("language-title")
        self.note = Gtk.Label(xalign=0, wrap=True, max_width_chars=44)
        self.note.get_style_context().add_class("dim-label")
        labels.add(self.title_label)
        labels.add(self.note)
        heading.pack_start(labels, True, True, 0)
        body.add(heading)
        self.system_text = Gtk.Label(xalign=0)
        system = self.make_choice(i18n.SYSTEM, self.system_text)
        body.pack_start(system, False, False, 0)
        grid = Gtk.Grid(column_homogeneous=True, column_spacing=10, row_spacing=8)
        for index, (code, (name, _locale)) in enumerate(i18n.LANGUAGES.items()):
            option = self.make_choice(code, Gtk.Label(label=name, xalign=0))
            grid.attach(option, index % 2, index // 2, 1, 1)
        body.add(grid)
        self.problem = Gtk.Label(wrap=True, max_width_chars=48)
        self.problem.get_style_context().add_class("error")
        self.problem.set_no_show_all(True)
        body.add(self.problem)
        footer = Gtk.Box(spacing=8)
        self.cancel = Gtk.Button()
        self.cancel.connect("clicked", lambda *_: self.response(Gtk.ResponseType.CANCEL))
        self.accept = Gtk.Button(can_default=True)
        self.accept.get_style_context().add_class("suggested-action")
        self.accept.get_style_context().add_class("language-next")
        self.accept.connect("clicked", self.save)
        footer.pack_end(self.accept, False, False, 0)
        footer.pack_end(self.cancel, False, False, 0)
        body.add(footer)
        self.choices[self.setting].set_active(True)
        for code, option in self.choices.items():
            option.connect("toggled", self.preview, code)
        self.preview(self.choices[self.setting], self.setting)
        self.accept.grab_default()
        self.choices[self.setting].grab_focus()

    def make_choice(self, code, text):
        option = Gtk.RadioButton.new_from_widget(self.choices.get(i18n.SYSTEM))
        option.set_mode(False)
        option.get_style_context().add_class("language-item")
        option.set_size_request(218, -1)
        row = Gtk.Box(spacing=10)
        if code == i18n.SYSTEM:
            row.add(Gtk.Image.new_from_icon_name("preferences-desktop-locale-symbolic",
                                                Gtk.IconSize.BUTTON))
        else:
            tag = Gtk.Label(label=code.upper(), width_chars=3)
            for cls in ("dim-label", "language-code"):
                tag.get_style_context().add_class(cls)
            row.add(tag)
            option.get_accessible().set_name(text.get_text())
        row.pack_start(text, True, True, 0)
        mark = Gtk.Image.new_from_icon_name("object-select-symbolic", Gtk.IconSize.BUTTON)
        self.marks[code] = mark
        row.pack_end(mark, False, False, 0)
        option.add(row)
        self.choices[code] = option
        return option

    def preview(self, radio, code):
        if not radio.get_active():
            return
        self.setting = code
        language = i18n.resolve(code)
        strings = i18n.messages(language)
        self.title_label.set_text(strings["choose"])
        self.note.set_text(strings["later"])
        name = i18n.LANGUAGES[i18n.system_language()][0]
        self.system_text.set_text(strings["follow"] + "  ·  " + name)
        self.choices[i18n.SYSTEM].get_accessible().set_name(self.system_text.get_text())
        self.accept.set_label(strings["continue" if self.first else "apply"])
        self.cancel.set_label(strings["cancel"])
        self.problem.hide()
        for key, mark in self.marks.items():
            mark.set_opacity(1.0 if code == key else 0.0)

        def orient(widget):
            widget.set_direction(direction(language))
            if isinstance(widget, Gtk.Container):
                for child in widget.get_children():
                    orient(child)
        orient(self.get_content_area())

    def save(self, *_):
        try:
            i18n.save(self.setting)
        except OSError as exc:
            self.problem.set_text(i18n.messages(i18n.resolve(self.setting))["save_error"]
                                  + "\n" + str(exc))
            self.problem.show()
            return
        self.response(Gtk.ResponseType.OK)

