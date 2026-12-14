"""Offline, native Chinese UI for the Gunfire Reborn save editor.

The UI owns no save-format logic.  SaveDocument validates and writes every edit;
the catalogue supplies names, compatibility and numerical limits.  Importing this
module does not open a window, load a save, or contact any network service.
"""
from __future__ import annotations

import math
from pathlib import Path
import sys
import tkinter as tk
from tkinter import font as tkfont
from tkinter import filedialog, messagebox, ttk
from typing import Any, Callable


APP_TITLE = "枪火重生 · 存档编辑器 1.2.1"
FONT = "Microsoft YaHei UI"
COLORS = {
    "bg": "#F1F4F7", "panel": "#FFFFFF", "ink": "#203247",
    "muted": "#64758A", "line": "#D9E1E9", "accent": "#187A75",
    "accent_hover": "#126760", "selection": "#DDF1EC", "warning": "#9A620D",
}


def application_directory() -> Path:
    return Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent


def _identifier(value: Any) -> int:
    return int(value)


def _number_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        return format(value, ".12g")
    return str(value)


def _entries(value: Any) -> list[dict[str, Any]]:
    """Permit dictionaries as a convenience when injecting a catalogue in tests."""
    if isinstance(value, dict):
        return [dict(item, id=item.get("id", key)) for key, item in value.items() if isinstance(item, dict)]
    return [dict(item) for item in (value or []) if isinstance(item, dict)]


class CatalogView:
    QUALITY_ORDER = {"双子": 0, "橙色": 1, "蓝色": 2, "绿色": 3}
    QUALITY_NAMES = {
        "normal": "普通", "common": "普通", "green": "绿色", "blue": "蓝色",
        "rare": "蓝色", "orange": "橙色", "gold": "橙色", "legendary": "橙色",
        "exclusive": "专属", "gemini": "双子", "purple": "双子",
    }

    def __init__(self, raw: dict[str, Any]):
        self.raw = raw
        self.weapons = {_identifier(x["id"]): x for x in _entries(raw.get("weapons"))}
        self.inscriptions = {_identifier(x["id"]): x for x in _entries(raw.get("inscriptions"))}
        self.prefixes = {_identifier(x["id"]): x for x in _entries(raw.get("prefixes"))}
        # Stable sorting retains the original picker's catalogue order within each quality.
        ordered_ids = sorted(self.inscriptions, key=lambda iid: self.QUALITY_ORDER.get(self.quality(iid), 4))
        self.inscription_rank = {iid: index for index, iid in enumerate(ordered_ids)}

    def sorted_inscriptions(self, ids: list[int]) -> list[int]:
        return sorted(ids, key=lambda iid: self.inscription_rank.get(iid, len(self.inscription_rank)))

    @staticmethod
    def name(record: dict[str, Any], fallback: str) -> str:
        return str(record.get("name") or record.get("display_name") or record.get("description") or fallback)

    def weapon_name(self, weapon_id: int) -> str:
        return self.name(self.weapons.get(weapon_id, {}), f"未知武器 #{weapon_id}")

    def inscription_name(self, inscription_id: int) -> str:
        return self.name(self.inscriptions.get(inscription_id, {}), f"未知词条 #{inscription_id}")

    def description(self, inscription_id: int) -> str:
        item = self.inscriptions.get(inscription_id, {})
        return str(item.get("description") or item.get("name") or f"未收录的词条 #{inscription_id}；保留原有数据。")

    def quality(self, inscription_id: int) -> str:
        item = self.inscriptions.get(inscription_id, {})
        quality = str(item.get("quality", item.get("rarity", "")))
        return self.QUALITY_NAMES.get(quality.lower(), quality or "未收录")

    def is_gemini(self, inscription_id: int) -> bool:
        item = self.inscriptions.get(inscription_id, {})
        return bool(item.get("is_gemini")) or self.quality(inscription_id) == "双子"

    def compatible(self, weapon_id: int, inscription_id: int) -> bool:
        item = self.inscriptions.get(inscription_id, {})
        if not item:
            return True  # Unknown existing IDs must not disappear from a save.
        if item.get("available") is False:
            return False
        for key in ("weapon_ids", "compatible_weapon_ids", "allowed_weapon_ids"):
            allowed = item.get(key)
            if allowed is not None:
                return weapon_id in {_identifier(x) for x in allowed}
        weapon = self.weapons.get(weapon_id, {})
        for key in ("inscription_ids", "compatible_inscription_ids", "allowed_inscription_ids"):
            allowed = weapon.get(key)
            if allowed is not None:
                return inscription_id in {_identifier(x) for x in allowed}
        return True

    def prefix_name(self, prefix_id: int) -> str:
        if not prefix_id:
            return "无前缀"
        return self.name(self.prefixes.get(prefix_id, {}), f"未知前缀 #{prefix_id}")


class ItemPicker(tk.Toplevel):
    """Searchable catalogue picker shared by weapon and inscription dialogs."""

    def __init__(self, parent: tk.Misc, title: str, rows: list[tuple[int, str, str, str]],
                 explanation: str, predicate: Callable[[int], bool] | None = None,
                 qualities: bool = False):
        super().__init__(parent)
        self.withdraw()
        self.title(title)
        self.transient(parent)
        self.result: int | None = None
        self.rows = rows
        self.show_effects = qualities
        self.predicate = predicate
        self.search = tk.StringVar()
        self.adapted = tk.BooleanVar(value=True)
        self.quality_filter = tk.StringVar(value="全部品质")
        self.configure(bg=COLORS["bg"])
        self.geometry("820x590")
        self.minsize(650, 450)
        container = ttk.Frame(self, padding=20)
        container.pack(fill="both", expand=True)
        ttk.Label(container, text=title, style="Section.TLabel").pack(anchor="w")
        ttk.Label(container, text=explanation, style="Muted.TLabel", wraplength=750).pack(anchor="w", pady=(5, 16))
        controls = ttk.Frame(container)
        controls.pack(fill="x", pady=(0, 12))
        self.search_entry = ttk.Entry(controls, textvariable=self.search)
        self.search_entry.pack(side="left", fill="x", expand=True)
        if qualities:
            options = ["全部品质", *dict.fromkeys(r[2] for r in rows)]
            combo = ttk.Combobox(controls, textvariable=self.quality_filter, values=options, state="readonly", width=11)
            combo.pack(side="left", padx=(10, 0))
        if predicate:
            ttk.Checkbutton(controls, text="只显示适配词条", variable=self.adapted).pack(side="left", padx=(12, 0))
        table_frame = ttk.Frame(container)
        self.tree = ttk.Treeview(table_frame, columns=("quality", "name", "id"), show="headings", selectmode="browse")
        self.tree.heading("quality", text="品质" if qualities else "分类")
        self.tree.heading("name", text="词条效果" if qualities else "武器")
        self.tree.heading("id", text="ID")
        self.tree.column("quality", width=85, stretch=False)
        self.tree.column("name", width=525, minwidth=260)
        self.tree.column("id", width=80, stretch=False, anchor="e")
        scroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        footer = ttk.Frame(container)
        footer.pack(side="bottom", fill="x", pady=(12, 0))
        self.detail = tk.StringVar(value="输入名称、词条描述或 ID 搜索。")
        detail_label = ttk.Label(footer, textvariable=self.detail, style="Muted.TLabel", wraplength=750)
        detail_label.pack(fill="x", pady=(0, 10))
        footer.bind("<Configure>", lambda event: detail_label.configure(wraplength=max(260, event.width)))
        bottom = ttk.Frame(footer)
        bottom.pack(fill="x")
        self.count = ttk.Label(bottom, style="Muted.TLabel")
        self.count.pack(side="left")
        ttk.Button(bottom, text="取消", command=self.destroy).pack(side="right")
        ttk.Button(bottom, text="选择", style="Accent.TButton", command=self._accept).pack(side="right", padx=(0, 10))
        # The list receives only the space left after the detail and action area.
        # This keeps selection/cancel reachable at the dialog's default size.
        table_frame.pack(fill="both", expand=True)
        for variable in (self.search, self.adapted, self.quality_filter):
            variable.trace_add("write", lambda *_: self._refresh())
        self.tree.bind("<<TreeviewSelect>>", self._detail)
        self.tree.bind("<Double-1>", lambda _: self._accept())
        self.bind("<Return>", lambda _: self._accept())
        self.bind("<Escape>", lambda _: self.destroy())
        self._refresh()
        self.update_idletasks()
        x = parent.winfo_rootx() + max(0, (parent.winfo_width() - self.winfo_width()) // 2)
        y = parent.winfo_rooty() + max(0, (parent.winfo_height() - self.winfo_height()) // 2)
        self.geometry(f"+{x}+{y}")
        self.deiconify()
        self.grab_set()
        self.search_entry.focus_set()
        self.wait_window()

    def _refresh(self) -> None:
        selected = self.tree.selection()
        old = selected[0] if selected else None
        self.tree.delete(*self.tree.get_children())
        query = self.search.get().strip().casefold()
        for item_id, name, quality, description in self.rows:
            if query and query not in f"{item_id} {name} {description}".casefold():
                continue
            if self.quality_filter.get() != "全部品质" and quality != self.quality_filter.get():
                continue
            if self.predicate and self.adapted.get() and not self.predicate(item_id):
                continue
            label = description if self.show_effects and description else name
            if self.predicate and not self.predicate(item_id):
                label = f"[不适配] {label}"
            self.tree.insert("", "end", iid=str(item_id), values=(quality, label.replace("\n", " "), item_id))
        children = self.tree.get_children()
        self.count.configure(text=f"找到 {len(children)} 项")
        if children:
            self.tree.selection_set(old if old in children else children[0])
        else:
            self.detail.set("没有匹配项。可以调整搜索条件或适配筛选。")

    def _detail(self, _event: Any = None) -> None:
        selection = self.tree.selection()
        if selection:
            item_id = int(selection[0])
            row = next((r for r in self.rows if r[0] == item_id), None)
            if row:
                detail = row[3] or row[1]
                if self.predicate and not self.predicate(item_id):
                    detail += "\n此词条不适配当前武器，游戏会过滤；可以浏览，但不能添加。"
                self.detail.set(detail)

    def _accept(self) -> None:
        selection = self.tree.selection()
        if selection:
            item_id = int(selection[0])
            if self.predicate and not self.predicate(item_id):
                messagebox.showwarning("词条不适配", "这条词条不适配当前武器，游戏会过滤。请另选一条适配的词条。", parent=self)
                return
            self.result = item_id
            self.destroy()


class EditorApp(tk.Tk):
    def __init__(self, document_class: Any = None, catalog: dict[str, Any] | None = None):
        super().__init__()
        self.title(APP_TITLE)
        max_width, max_height = self.maxsize()
        self.minsize(min(1060, max_width), min(800, max_height))
        self.configure(bg=COLORS["bg"])
        self.option_add("*Font", (FONT, 10))
        self._document_class = document_class
        self._catalog_error: str | None = None
        if catalog is None:
            try:
                from catalog import load_catalog
                catalog = load_catalog()
            except Exception as error:
                catalog = {}
                self._catalog_error = str(error)
        self.catalog = CatalogView(catalog)
        self.document: Any = None
        self._source_path: Path | None = None
        self._changed = False
        self._loading = False
        self._current_slot: int | None = None
        self._weapon_id: int | None = None
        self._inscriptions: list[int] = []
        self._prefix_ids: dict[str, int] = {}
        self._retained_prefix: tuple[int, float | None] = (0, None)
        self._original_form: tuple[Any, ...] | None = None
        self._weapon_records: dict[int, dict[str, Any]] = {}
        self._status = tk.StringVar(value="打开自己的 user_*.dat 存档开始编辑。")
        self._source_text = tk.StringVar(value="尚未打开存档")
        self._change_text = tk.StringVar(value="未打开")
        self._soul = tk.StringVar()
        self._search = tk.StringVar()
        self._weapon_name = tk.StringVar(value="选择一个宝库槽位")
        # The archive's weapon entries do not contain an enhancement-level field.
        # Retain a fixed zero only for the SaveDocument call contract.
        self._level = tk.StringVar(value="0")
        self._prefix = tk.StringVar(value="无前缀")
        self._prefix_value = tk.StringVar()
        self._prefix_hint = tk.StringVar(value="")
        self._slot_title = tk.StringVar(value="武器详情")
        self._detail_text = tk.StringVar(value="选中一条词条查看完整说明。")
        self._setup_styles()
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.bind("<Control-o>", lambda _: self.open_document())
        self.bind("<Control-Shift-S>", lambda _: self.export_document())
        self.bind("<Control-s>", lambda _: self.export_document())
        self._search.trace_add("write", self._filter_weapons)
        for variable in (self._soul, self._level, self._prefix, self._prefix_value):
            variable.trace_add("write", self._form_changed)
        self._set_editor_enabled(False)
        self._refresh_weapons()
        self.update_idletasks()
        width = min(max_width, max(1220, self.winfo_reqwidth()))
        height = min(max_height, max(840, self.winfo_reqheight()))
        self.geometry(f"{width}x{height}")
        if self._catalog_error:
            self._status.set("资料库加载失败。请检查程序文件是否完整。")

    def _setup_styles(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(".", font=(FONT, 10), background=COLORS["bg"], foreground=COLORS["ink"])
        style.configure("TFrame", background=COLORS["bg"])
        style.configure("Card.TFrame", background=COLORS["panel"])
        style.configure("TLabel", background=COLORS["bg"])
        style.configure("Card.TLabel", background=COLORS["panel"])
        style.configure("Muted.TLabel", foreground=COLORS["muted"])
        style.configure("CardMuted.TLabel", background=COLORS["panel"], foreground=COLORS["muted"])
        style.configure("Title.TLabel", font=(FONT, 21, "bold"))
        style.configure("Section.TLabel", font=(FONT, 13, "bold"))
        style.configure("CardTitle.TLabel", font=(FONT, 13, "bold"), background=COLORS["panel"])
        style.configure("Stat.TLabel", font=(FONT, 21, "bold"), background=COLORS["panel"])
        style.configure("TButton", padding=(13, 8), borderwidth=1, bordercolor=COLORS["line"], background=COLORS["panel"])
        style.map("TButton", background=[("active", "#E9EEF3")])
        style.configure("Accent.TButton", foreground="white", background=COLORS["accent"], bordercolor=COLORS["accent"], font=(FONT, 10, "bold"))
        style.map("Accent.TButton", background=[("disabled", "#A2BAB7"), ("active", COLORS["accent_hover"])], foreground=[("disabled", "#F4F7F6")])
        style.configure("Small.TButton", padding=(10, 5))
        style.configure("TEntry", padding=7, fieldbackground=COLORS["panel"], bordercolor=COLORS["line"])
        style.configure("TCombobox", padding=6, fieldbackground=COLORS["panel"], bordercolor=COLORS["line"])
        style.map("TCombobox", fieldbackground=[("readonly", COLORS["panel"])])
        style.configure("TSpinbox", padding=6, fieldbackground=COLORS["panel"])
        style.configure("TNotebook", borderwidth=0, background=COLORS["bg"])
        style.configure("TNotebook.Tab", padding=(21, 10), background="#E5EBF0")
        style.map("TNotebook.Tab", background=[("selected", COLORS["panel"])], foreground=[("selected", COLORS["accent"])])
        style.configure("Treeview", background=COLORS["panel"], fieldbackground=COLORS["panel"], rowheight=34, borderwidth=0)
        slot_font = tkfont.Font(root=self, family=FONT, size=10)
        style.configure("Vault.Treeview", rowheight=max(23, slot_font.metrics("linespace") + 4))
        style.configure("Treeview.Heading", font=(FONT, 10, "bold"), padding=(8, 8), background="#E9EEF3", relief="flat")
        style.map("Treeview", background=[("selected", COLORS["selection"])], foreground=[("selected", COLORS["ink"])])
        style.configure("TCheckbutton", background=COLORS["bg"])

    def _build(self) -> None:
        outer = ttk.Frame(self, padding=(25, 16, 25, 12))
        outer.pack(fill="both", expand=True)
        top = ttk.Frame(outer)
        top.pack(fill="x")
        title = ttk.Frame(top)
        title.pack(side="left", fill="x", expand=True)
        ttk.Label(title, text="枪火重生", style="Title.TLabel").pack(anchor="w")
        ttk.Label(title, text="本地存档编辑器  /  离线编辑 · 另存为保存", style="Muted.TLabel").pack(anchor="w", pady=(3, 0))
        ttk.Button(top, text="打开存档", command=self.open_document).pack(side="left", padx=(15, 10))
        self.export_button = ttk.Button(top, text="另存为…", style="Accent.TButton", command=self.export_document, state="disabled")
        self.export_button.pack(side="left")
        path_line = ttk.Frame(outer, padding=(0, 14, 0, 14))
        path_line.pack(fill="x")
        ttk.Label(path_line, textvariable=self._source_text, style="Muted.TLabel").pack(side="left", fill="x", expand=True)
        ttk.Label(path_line, textvariable=self._change_text, foreground=COLORS["accent"]).pack(side="right", padx=(10, 0))
        # Reserve footer space before the expanding notebook.  Packing it after
        # the notebook lets the latter consume the entire height on small screens.
        footer = ttk.Frame(outer)
        footer.pack(side="bottom", fill="x")
        ttk.Separator(footer).pack(fill="x", pady=(12, 8))
        self.status_label = ttk.Label(footer, textvariable=self._status, style="Muted.TLabel", wraplength=1120)
        self.status_label.pack(fill="x")
        footer.bind("<Configure>", lambda event: self.status_label.configure(wraplength=max(300, event.width)))
        self.tabs = ttk.Notebook(outer)
        self.tabs.pack(fill="both", expand=True)
        self.base_tab = ttk.Frame(self.tabs, padding=16)
        self.armory_tab = ttk.Frame(self.tabs, padding=(0, 14, 0, 0))
        self.tabs.add(self.base_tab, text="基本信息")
        self.tabs.add(self.armory_tab, text="神兵宝库")
        self._build_summary()
        self._build_armory()

    def _build_summary(self) -> None:
        ttk.Label(self.base_tab, text="存档概览", style="Section.TLabel").pack(anchor="w", pady=(0, 12))
        cards = ttk.Frame(self.base_tab)
        cards.pack(fill="x")
        self._summary_values: dict[str, tk.StringVar] = {}
        for column, (key, label) in enumerate((("name", "存档名称"), ("level", "等级"), ("armory", "宝库武器"))):
            cards.columnconfigure(column, weight=1, uniform="summary")
            card = ttk.Frame(cards, style="Card.TFrame", padding=16)
            card.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 8, 8 if column < 2 else 0))
            ttk.Label(card, text=label, style="CardMuted.TLabel").pack(anchor="w")
            value = tk.StringVar(value="—")
            self._summary_values[key] = value
            ttk.Label(card, textvariable=value, style="Stat.TLabel", wraplength=280).pack(anchor="w", pady=(10, 2))
        soul_card = ttk.Frame(self.base_tab, style="Card.TFrame", padding=16)
        soul_card.pack(fill="x", pady=(16, 0))
        ttk.Label(soul_card, text="灵玉 / 精魄", style="CardTitle.TLabel").pack(anchor="w")
        ttk.Label(soul_card, text="输入要写入存档的数量。游戏可能按自身规则调整超出上限的数值。", style="CardMuted.TLabel", wraplength=950).pack(anchor="w", pady=(6, 12))
        row = ttk.Frame(soul_card, style="Card.TFrame")
        row.pack(fill="x")
        self.soul_entry = ttk.Entry(row, textvariable=self._soul, width=24)
        self.soul_entry.pack(side="left")
        self.soul_button = ttk.Button(row, text="应用数量", command=self._apply_soul)
        self.soul_button.pack(side="left", padx=(12, 0))
        help_card = ttk.Frame(self.base_tab, style="Card.TFrame", padding=16)
        help_card.pack(fill="both", expand=True, pady=(16, 0))
        ttk.Label(help_card, text="使用方式", style="CardTitle.TLabel").pack(anchor="w")
        guidance = (
            "1   打开你自己的 user_*.dat 存档。\n"
            "2   修改灵玉，或切换到「神兵宝库」配置武器。\n"
            "3   点击「另存为…」选择保存位置，可以覆盖已有存档。"
        )
        ttk.Label(help_card, text=guidance, style="Card.TLabel", justify="left", wraplength=950).pack(anchor="w", pady=(10, 0))

    def _build_armory(self) -> None:
        self.armory_tab.columnconfigure(0, weight=0, minsize=290)
        self.armory_tab.columnconfigure(1, weight=1)
        self.armory_tab.rowconfigure(0, weight=1)
        left = ttk.Frame(self.armory_tab, style="Card.TFrame", padding=16)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 15))
        ttk.Label(left, text="宝库槽位", style="CardTitle.TLabel").pack(anchor="w")
        self.search_entry = ttk.Entry(left, textvariable=self._search)
        self.search_entry.pack(fill="x", pady=(13, 5))
        ttk.Label(left, text="搜索武器名称、ID 或槽位", style="CardMuted.TLabel").pack(anchor="w", pady=(0, 12))
        listing = ttk.Frame(left, style="Card.TFrame")
        self.weapon_tree = ttk.Treeview(listing, columns=("slot", "name"), show="headings",
                                       style="Vault.Treeview", selectmode="browse", height=16)
        self.weapon_tree.heading("slot", text="槽位")
        self.weapon_tree.heading("name", text="武器")
        heading_font = tkfont.Font(root=self, family=FONT, size=10, weight="bold")
        slot_width = max(54, heading_font.measure("槽位") + 24)
        self.weapon_tree.column("slot", width=slot_width, stretch=False, anchor="center")
        self.weapon_tree.column("name", width=190, minwidth=140)
        scroll = ttk.Scrollbar(listing, orient="vertical", command=self.weapon_tree.yview)
        self.weapon_tree.configure(yscrollcommand=scroll.set)
        self.weapon_tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.weapon_tree.bind("<<TreeviewSelect>>", self._on_weapon_selected)
        self.weapon_tree.bind("<Double-1>", self._open_empty_slot)
        self.weapon_tree.tag_configure("empty", foreground=COLORS["muted"])
        list_footer = ttk.Frame(left, style="Card.TFrame")
        list_footer.pack(side="bottom", fill="x", pady=(10, 0))
        self.weapon_count = ttk.Label(list_footer, text="尚未打开存档", style="CardMuted.TLabel")
        self.weapon_count.pack(anchor="w", pady=(0, 10))
        actions = ttk.Frame(list_footer, style="Card.TFrame")
        actions.pack(fill="x")
        self.add_button = ttk.Button(actions, text="添加", style="Small.TButton", command=self._add_weapon)
        self.copy_button = ttk.Button(actions, text="复制", style="Small.TButton", command=self._copy_weapon)
        self.delete_button = ttk.Button(actions, text="删除", style="Small.TButton", command=self._delete_weapon)
        for button in (self.add_button, self.copy_button, self.delete_button):
            button.configure(width=5)
            button.pack(side="left", expand=True, fill="x", padx=2)
        listing.pack(fill="both", expand=True)
        right = ttk.Frame(self.armory_tab, style="Card.TFrame", padding=(18, 16))
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(4, weight=1)
        title = ttk.Frame(right, style="Card.TFrame")
        title.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        ttk.Label(title, textvariable=self._slot_title, style="CardTitle.TLabel").pack(side="left")
        self.apply_button = ttk.Button(title, text="应用武器修改", style="Accent.TButton", command=self._apply_weapon_clicked)
        self.apply_button.pack(side="right")
        weapon_row = ttk.Frame(right, style="Card.TFrame")
        weapon_row.grid(row=1, column=0, sticky="ew", pady=(0, 16))
        weapon_row.columnconfigure(0, weight=1)
        ttk.Label(weapon_row, text="武器", style="CardMuted.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 5))
        self.weapon_name_label = ttk.Label(weapon_row, textvariable=self._weapon_name, style="Card.TLabel", wraplength=400)
        self.weapon_name_label.grid(row=1, column=0, sticky="w")
        self.replace_button = ttk.Button(weapon_row, text="更换…", style="Small.TButton", command=self._replace_weapon)
        self.replace_button.grid(row=1, column=1, padx=(10, 0))
        prefix_row = ttk.Frame(right, style="Card.TFrame")
        prefix_row.grid(row=2, column=0, sticky="ew", pady=(0, 13))
        prefix_row.columnconfigure(0, weight=1)
        ttk.Label(prefix_row, text="武器前缀", style="CardMuted.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 5))
        ttk.Label(prefix_row, text="前缀数值", style="CardMuted.TLabel").grid(row=0, column=1, sticky="w", padx=(14, 0), pady=(0, 5))
        self.prefix_combo = ttk.Combobox(prefix_row, textvariable=self._prefix, state="readonly", width=20)
        self.prefix_combo.grid(row=1, column=0, sticky="w")
        self.prefix_combo.bind("<<ComboboxSelected>>", self._prefix_selected)
        self.prefix_entry = ttk.Spinbox(prefix_row, from_=-999999, to=999999, increment=0.01, textvariable=self._prefix_value, width=13)
        self.prefix_entry.grid(row=1, column=1, sticky="w", padx=(14, 0))
        self.prefix_hint_label = ttk.Label(prefix_row, textvariable=self._prefix_hint, style="CardMuted.TLabel", wraplength=620)
        self.prefix_hint_label.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        ins_title = ttk.Frame(right, style="Card.TFrame")
        ins_title.grid(row=3, column=0, sticky="ew", pady=(3, 9))
        self.inscription_count = ttk.Label(ins_title, text="武器词条  0 / 6", style="CardTitle.TLabel")
        self.inscription_count.pack(side="left")
        self.remove_ins_button = ttk.Button(ins_title, text="移除选中", style="Small.TButton", command=self._remove_inscription)
        self.remove_ins_button.pack(side="right")
        self.add_ins_button = ttk.Button(ins_title, text="添加词条…", style="Small.TButton", command=self._add_inscription)
        self.add_ins_button.pack(side="right", padx=(0, 8))
        inscription_frame = ttk.Frame(right, style="Card.TFrame")
        inscription_frame.grid(row=4, column=0, sticky="nsew")
        self.inscription_tree = ttk.Treeview(inscription_frame, columns=("quality", "description"), show="headings", selectmode="browse", height=6)
        self.inscription_tree.heading("quality", text="品质")
        self.inscription_tree.heading("description", text="词条效果")
        self.inscription_tree.column("quality", width=112, stretch=False)
        self.inscription_tree.tag_configure("incompatible", foreground=COLORS["warning"])
        self.inscription_tree.column("description", width=480, minwidth=240)
        ins_scroll = ttk.Scrollbar(inscription_frame, orient="vertical", command=self.inscription_tree.yview)
        self.inscription_tree.configure(yscrollcommand=ins_scroll.set)
        self.inscription_tree.pack(side="left", fill="both", expand=True)
        ins_scroll.pack(side="right", fill="y")
        self.inscription_tree.bind("<<TreeviewSelect>>", self._inscription_selected)
        self.inscription_tree.bind("<Delete>", lambda _: self._remove_inscription())
        self.inscription_detail_label = ttk.Label(right, textvariable=self._detail_text, style="CardMuted.TLabel", wraplength=620, justify="left")
        self.inscription_detail_label.grid(row=5, column=0, sticky="ew", pady=(10, 0))
        right.bind("<Configure>", self._resize_details)

    def _resize_details(self, event: Any) -> None:
        usable_width = max(240, event.width - 36)
        self.inscription_detail_label.configure(wraplength=usable_width)
        self.prefix_hint_label.configure(wraplength=usable_width)
        self.weapon_name_label.configure(wraplength=max(180, usable_width - 110))

    def _form_changed(self, *_args: Any) -> None:
        if self._loading:
            return
        if self.document is not None:
            pending = self._weapon_pending() or self._soul.get().strip() != str(self.document.get_soul())
            self._change_text.set("有待应用修改" if pending else "有未保存修改" if self._changed else "已打开 · 未修改")

    def _signature(self) -> tuple[Any, ...]:
        return (self._weapon_id, self._level.get(), tuple(self._inscriptions), self._prefix.get(), self._prefix_value.get())

    def _weapon_pending(self) -> bool:
        return self._current_slot is not None and self._original_form is not None and self._signature() != self._original_form

    def _set_editor_enabled(self, enabled: bool) -> None:
        state = "normal" if enabled else "disabled"
        for widget in (self.soul_entry, self.soul_button, self.export_button, self.add_button, self.search_entry):
            widget.configure(state=state)
        has_slot = enabled and self._current_slot is not None
        has_weapon = has_slot and self._weapon_id is not None
        self.replace_button.configure(text="更换…" if has_weapon else "选择武器…",
                                      state="normal" if has_slot else "disabled")
        for widget in (self.copy_button, self.delete_button, self.apply_button,
                       self.add_ins_button, self.remove_ins_button):
            widget.configure(state="normal" if has_weapon else "disabled")
        self.prefix_combo.configure(state="readonly" if has_weapon else "disabled")
        prefix_id = self._prefix_ids.get(self._prefix.get(), 0)
        prefix_record = self.catalog.prefixes.get(prefix_id)
        editable_prefix = bool(prefix_record) and prefix_record.get("mapping_verified") is not False
        self.prefix_entry.configure(state="normal" if has_weapon and editable_prefix else "disabled")

    def _show_error(self, title: str, error: Exception | str) -> None:
        messagebox.showerror(title, str(error), parent=self)

    def open_document(self, path: str | Path | None = None) -> None:
        if self._catalog_error:
            self._show_error("资料库无法加载", self._catalog_error)
            return
        if not self._confirm_abandon():
            return
        if path is None:
            path = filedialog.askopenfilename(parent=self, title="打开枪火重生存档", filetypes=[("枪火重生存档", "*.dat"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            if self._document_class is None:
                from save_document import SaveDocument
                self._document_class = SaveDocument
            new_document = self._document_class.load(Path(path), self.catalog.raw)
            new_document.summary()
        except Exception as error:
            self._show_error("无法打开存档", error)
            return
        self.document = new_document
        self._source_path = Path(path).resolve()
        self._changed = False
        self._current_slot = None
        self._original_form = None
        self._loading = True
        self._soul.set(str(new_document.get_soul()))
        self._search.set("")
        self._source_text.set(str(self._source_path))
        self._loading = False
        self._update_summary()
        self._load_weapon(1)
        self._refresh_weapons(1)
        self._set_editor_enabled(True)
        self._change_text.set("已打开 · 未修改")
        self._status.set("存档已读取。切换宝库槽位或保存时，会先校验并应用当前编辑。")
        self.tabs.select(self.base_tab)

    def _update_summary(self) -> None:
        if self.document is None:
            return
        info = self.document.summary()
        self._summary_values["name"].set(str(info.get("name") or "未命名"))
        self._summary_values["level"].set(str(info.get("level", "—")))
        count, capacity = info.get("weapon_count", len(self.document.list_weapons())), info.get("capacity")
        self._summary_values["armory"].set(f"{count} / {capacity}" if capacity is not None else str(count))

    def _refresh_weapons(self, select_slot: int | None = None) -> None:
        prior = self._loading
        self._loading = True
        weapons = self.document.list_weapons() if self.document else []
        self._weapon_records = {int(w["slot"]): w for w in weapons}
        self.weapon_tree.delete(*self.weapon_tree.get_children())
        query = self._search.get().strip().casefold()
        capacity = (self.document.capacity if self.document else None) or 16
        slots = sorted(set(range(1, capacity + 1)).union(self._weapon_records))
        empty_label = "空槽位" if self.document else "—"
        for slot in slots:
            weapon = self._weapon_records.get(slot)
            name = weapon["name"] if weapon else empty_label
            wid = weapon["weapon_id"] if weapon else ""
            if query and query not in f"{slot:02d} {wid} {name}".casefold():
                continue
            self.weapon_tree.insert("", "end", iid=str(slot), values=(f"{slot:02d}", name),
                                    tags=() if weapon else ("empty",))
        if select_slot is not None and self.weapon_tree.exists(str(select_slot)):
            self.weapon_tree.selection_set(str(select_slot))
            self.weapon_tree.focus(str(select_slot))
            self.weapon_tree.see(str(select_slot))
        count = f"已占用 {len(weapons)} / {len(slots)} 个槽位"
        if query:
            count += f"  ·  匹配 {len(self.weapon_tree.get_children())} 个"
        self.weapon_count.configure(text=count if self.document else "尚未打开存档")
        self._loading = prior

    def _filter_weapons(self, *_args: Any) -> None:
        if self._loading or self.document is None:
            return
        self._refresh_weapons(self._current_slot)
        if self.weapon_tree.selection():
            return
        if not self._apply_weapon(refresh=False):
            self._search.set("")
            self._refresh_weapons(self._current_slot)
            return
        matches = self.weapon_tree.get_children()
        if matches:
            first = int(matches[0])
            self._load_weapon(first)
            self._refresh_weapons(first)
        else:
            self._clear_weapon()

    def _open_empty_slot(self, event: Any) -> None:
        row = self.weapon_tree.identify_row(event.y)
        if row == str(self._current_slot) and self._weapon_id is None:
            self._add_weapon()

    def _on_weapon_selected(self, _event: Any = None) -> None:
        if self._loading or self.document is None:
            return
        selection = self.weapon_tree.selection()
        if not selection:
            return
        slot = int(selection[0])
        if slot == self._current_slot:
            return
        if not self._apply_weapon(refresh=False):
            if self._current_slot is not None and self.weapon_tree.exists(str(self._current_slot)):
                self.weapon_tree.selection_set(str(self._current_slot))
            return
        self._load_weapon(slot)
        self._refresh_weapons(slot)

    def _load_weapon(self, slot: int) -> None:
        weapon = next((w for w in self.document.list_weapons() if int(w["slot"]) == slot), None)
        if weapon is None:
            self._clear_weapon(slot)
            return
        self._loading = True
        self._current_slot = slot
        self._weapon_id = int(weapon["weapon_id"])
        self._slot_title.set(f"槽位 {slot:02d}  ·  武器详情")
        self._weapon_name.set(f"{weapon.get('name') or self.catalog.weapon_name(self._weapon_id)}  ·  #{self._weapon_id}")
        self._level.set("0")
        self._inscriptions = self.catalog.sorted_inscriptions([int(x) for x in weapon.get("inscriptions", [])])
        prefix_id = int(weapon.get("prefix_id") or 0)
        self._retained_prefix = (prefix_id, weapon.get("prefix_value"))
        self._build_prefix_options(prefix_id)
        self._prefix.set(next(label for label, pid in self._prefix_ids.items() if pid == prefix_id))
        self._prefix_value.set(_number_text(weapon.get("prefix_value")))
        self._prefix_selected(reset_value=False)
        self._refresh_inscriptions()
        self._original_form = self._signature()
        self._loading = False
        self._set_editor_enabled(True)
        self._form_changed()

    def _clear_weapon(self, slot: int | None = None) -> None:
        self._loading = True
        self._current_slot = slot
        self._weapon_id = None
        self._original_form = None
        self._retained_prefix = (0, None)
        self._inscriptions = []
        self._slot_title.set(f"槽位 {slot:02d}  ·  空槽位" if slot is not None else "武器详情")
        self._weapon_name.set("点击「选择武器…」放入武器" if slot is not None else "从左侧选择一个宝库槽位")
        self._level.set("0")
        self._prefix.set("无前缀")
        self._prefix_value.set("")
        self._prefix_hint.set("")
        self._refresh_inscriptions()
        self._loading = False
        self._set_editor_enabled(self.document is not None)

    def _build_prefix_options(self, current: int) -> None:
        self._prefix_ids = {"无前缀": 0}
        for pid, entry in self.catalog.prefixes.items():
            if pid:
                if entry.get("mapping_verified") is False and pid != current:
                    continue
                allowed = entry.get("weapon_ids")
                if allowed is not None and self._weapon_id not in {int(x) for x in allowed} and pid != current:
                    continue
                self._prefix_ids[f"{self.catalog.prefix_name(pid)}  ·  #{pid}"] = pid
        if current and current not in self.catalog.prefixes:
            self._prefix_ids[f"未知前缀 #{current}"] = current
        self.prefix_combo.configure(values=list(self._prefix_ids))

    def _prefix_selected(self, _event: Any = None, reset_value: bool = True) -> None:
        pid = self._prefix_ids.get(self._prefix.get(), 0)
        if not pid:
            self.prefix_entry.configure(state="disabled")
            self._prefix_hint.set("当前武器不附加前缀")
            if reset_value:
                self._prefix_value.set("")
            return
        record = self.catalog.prefixes.get(pid, {})
        if not record or record.get("mapping_verified") is False:
            self.prefix_entry.configure(state="disabled")
            self._prefix_hint.set("保留原存档中的前缀数值")
            return
        minimum = record.get("min", record.get("min_value"))
        maximum = record.get("max", record.get("max_value"))
        step = record.get("step", 0.01)
        self.prefix_entry.configure(state="normal", from_=minimum if minimum is not None else -999999,
                                    to=maximum if maximum is not None else 999999, increment=step)
        if minimum is not None and maximum is not None:
            unit = str(record.get("unit", ""))
            hint = f"范围 {_number_text(minimum)}–{_number_text(maximum)}"
            if unit:
                hint += f" {unit}"
            self._prefix_hint.set(hint)
        else:
            self._prefix_hint.set("未收录的前缀；保留当前数值")
        if reset_value:
            self._prefix_value.set(_number_text(record.get("default", maximum if maximum is not None else minimum)))
        self._form_changed()

    def _refresh_inscriptions(self) -> None:
        self.inscription_tree.delete(*self.inscription_tree.get_children())
        for index, inscription_id in enumerate(self._inscriptions):
            description = self.catalog.description(inscription_id)
            quality = self.catalog.quality(inscription_id)
            incompatible = self._weapon_id is not None and not self.catalog.compatible(self._weapon_id, inscription_id)
            if incompatible:
                quality += "·不适配"
                description = f"[不适配] {description}"
            self.inscription_tree.insert("", "end", iid=str(index), values=(quality, description),
                                         tags=("incompatible",) if incompatible else ())
        self.inscription_count.configure(text=f"武器词条  {len(self._inscriptions)} / 6")
        self._detail_text.set("选中一条词条查看完整说明。" if self._inscriptions else "尚无词条。添加时可以按武器适配和品质筛选。")

    def _inscription_selected(self, _event: Any = None) -> None:
        selected = self.inscription_tree.selection()
        if selected:
            index = int(selected[0])
            if 0 <= index < len(self._inscriptions):
                iid = self._inscriptions[index]
                suffix = ""
                if self._weapon_id is not None and not self.catalog.compatible(self._weapon_id, iid):
                    suffix = "\n此词条不适配当前武器，游戏会过滤。请手动移除或替换，编辑器不会自动删除。"
                self._detail_text.set(f"#{iid}  {self.catalog.description(iid)}{suffix}")

    def _pick_weapon(self, title: str) -> int | None:
        rows = [(wid, self.catalog.weapon_name(wid), str(w.get("category", w.get("type_name", w.get("type", "武器")))),
                 str(w.get("description") or self.catalog.weapon_name(wid))) for wid, w in self.catalog.weapons.items()]
        explanation = "输入武器名称或 ID 搜索。添加后可以配置词条与前缀。"
        if title == "更换武器":
            explanation = "选择不同武器会清空当前词条和前缀。选择同一武器会保留当前配置。"
        picker = ItemPicker(self, title, rows, explanation)
        return picker.result

    def _replace_weapon(self) -> None:
        if self._current_slot is None:
            return
        if self._weapon_id is None:
            self._add_weapon()
            return
        weapon_id = self._pick_weapon("更换武器")
        if weapon_id is None or weapon_id == self._weapon_id:
            return
        self._loading = True
        self._weapon_id = weapon_id
        self._weapon_name.set(f"{self.catalog.weapon_name(weapon_id)}  ·  #{weapon_id}")
        self._inscriptions = []
        self._retained_prefix = (0, None)
        self._build_prefix_options(0)
        self._prefix.set("无前缀")
        self._prefix_value.set("")
        self._prefix_selected(reset_value=False)
        self._refresh_inscriptions()
        self._loading = False
        self._form_changed()
        self._status.set("已更换武器并清空词条、前缀。配置完成后点击「应用武器修改」。")

    def _add_weapon(self) -> None:
        if self.document is None or not self._apply_weapon():
            return
        try:
            slot = self._current_slot
            if slot is None or self._weapon_id is not None:
                slot = int(self.document.new_slot())
        except Exception as error:
            self._show_error("无法添加武器", error)
            return
        weapon_id = self._pick_weapon(f"在槽位 {slot:02d} 添加武器")
        if weapon_id is None:
            return
        try:
            self.document.upsert_weapon(slot, weapon_id, 0, [], 0, None)
        except Exception as error:
            self._show_error("无法添加武器", error)
            return
        self._finish_slot_edit(slot)
        self._status.set(f"已在槽位 {slot} 添加武器，可继续配置词条与前缀。")

    def _copy_weapon(self) -> None:
        if self._weapon_id is None or self._current_slot is None or not self._apply_weapon():
            return
        try:
            slot = int(self.document.duplicate_weapon(self._current_slot))
        except Exception as error:
            self._show_error("无法复制武器", error)
            return
        self._finish_slot_edit(slot)
        self._status.set(f"已复制到槽位 {slot}。")

    def _delete_weapon(self) -> None:
        slot = self._current_slot
        if slot is None or self._weapon_id is None:
            return
        if not messagebox.askyesno("移除宝库武器", f"从当前存档中移除槽位 {slot} 的武器？", parent=self):
            return
        try:
            self.document.delete_weapon(slot)
        except Exception as error:
            self._show_error("无法移除武器", error)
            return
        self._finish_slot_edit(slot)
        self._status.set(f"已移除槽位 {slot} 的武器。")

    def _finish_slot_edit(self, slot: int) -> None:
        self._changed = True
        self._load_weapon(slot)
        if self._search.get():
            self._search.set("")
        self._refresh_weapons(slot)
        self._update_summary()
        self._form_changed()

    def _add_inscription(self) -> None:
        if self._current_slot is None or self._weapon_id is None:
            return
        if len(self._inscriptions) >= 6:
            messagebox.showinfo("词条已满", "一把武器最多配置 6 条词条，请先移除一条。", parent=self)
            return
        existing = set(self._inscriptions)
        has_gemini = any(self.catalog.is_gemini(x) for x in self._inscriptions)
        rows = [(iid, self.catalog.inscription_name(iid), self.catalog.quality(iid), self.catalog.description(iid))
                for iid in self.catalog.inscription_rank
                if iid not in existing and not (has_gemini and self.catalog.is_gemini(iid))]
        picker = ItemPicker(self, "添加武器词条", rows,
                            "最多 6 条词条，其中双子词条最多 1 条。关闭适配筛选可浏览全部词条，但只能添加适配项。",
                            predicate=lambda iid: self.catalog.compatible(int(self._weapon_id), iid), qualities=True)
        if picker.result is not None:
            if not self.catalog.compatible(self._weapon_id, picker.result):
                messagebox.showwarning("词条不适配", "这条词条不适配当前武器，游戏会过滤。请另选一条适配的词条。", parent=self)
                return
            self._inscriptions.append(picker.result)
            self._inscriptions = self.catalog.sorted_inscriptions(self._inscriptions)
            self._refresh_inscriptions()
            row = str(self._inscriptions.index(picker.result))
            self.inscription_tree.selection_set(row)
            self.inscription_tree.see(row)
            self._form_changed()

    def _remove_inscription(self) -> None:
        selected = self.inscription_tree.selection()
        if not selected:
            return
        index = int(selected[0])
        if 0 <= index < len(self._inscriptions):
            del self._inscriptions[index]
            self._refresh_inscriptions()
            if self._inscriptions:
                self.inscription_tree.selection_set(str(min(index, len(self._inscriptions) - 1)))
            self._form_changed()

    def _weapon_payload(self) -> tuple[Any, ...]:
        if self._current_slot is None or self._weapon_id is None:
            raise ValueError("请先选择一把武器。")
        level = 0
        if len(self._inscriptions) > 6:
            raise ValueError("一把武器最多配置 6 条词条。")
        if sum(self.catalog.is_gemini(x) for x in self._inscriptions) > 1:
            raise ValueError("一把武器最多配置 1 条双子词条。")
        prefix_id = self._prefix_ids.get(self._prefix.get())
        if prefix_id is None:
            raise ValueError("请选择有效的武器前缀。")
        inscriptions = list(self._inscriptions)
        existing = self._weapon_records.get(self._current_slot)
        if existing and existing["weapon_id"] == self._weapon_id:
            previous = existing["inscriptions"]
            if inscriptions == self.catalog.sorted_inscriptions(previous):
                # A display-only reorder must not rewrite a legacy save during a prefix edit.
                inscriptions = list(previous)
        value: float | None = None
        if prefix_id:
            if not self._prefix_value.get().strip() and self._retained_prefix == (prefix_id, None):
                return self._current_slot, self._weapon_id, level, inscriptions, prefix_id, None
            try:
                value = float(self._prefix_value.get().strip())
            except ValueError:
                raise ValueError("请填写前缀数值。") from None
            if not math.isfinite(value):
                raise ValueError("前缀数值必须是有限数字。")
        return self._current_slot, self._weapon_id, level, inscriptions, prefix_id, value

    def _apply_weapon(self, refresh: bool = True) -> bool:
        if self.document is None or not self._weapon_pending():
            return True
        try:
            payload = self._weapon_payload()
            self.document.validate_weapon(*payload)
            self.document.upsert_weapon(*payload)
        except Exception as error:
            self._show_error("武器修改尚未应用", error)
            return False
        self._changed = True
        self._original_form = self._signature()
        if refresh:
            self._refresh_weapons(self._current_slot)
        self._update_summary()
        self._form_changed()
        return True

    def _apply_weapon_clicked(self) -> None:
        if self._apply_weapon():
            self._status.set("当前武器修改已应用。点击「另存为…」保存文件。")

    def _apply_soul(self, notify: bool = True) -> bool:
        if self.document is None:
            return True
        try:
            amount = int(self._soul.get().strip())
            if amount < 0:
                raise ValueError("灵玉数量不能为负数。")
            if amount != self.document.get_soul():
                self.document.set_soul(amount)
                self._changed = True
            self._loading = True
            self._soul.set(str(self.document.get_soul()))
            self._loading = False
        except Exception as error:
            self._loading = False
            self._show_error("灵玉修改尚未应用", error)
            return False
        self._form_changed()
        if notify:
            self._status.set(f"灵玉已设为 {self.document.get_soul():,}，保存后写入文件。")
        return True

    def export_document(self) -> bool:
        if self.document is None:
            return False
        if not self._apply_soul(notify=False) or not self._apply_weapon():
            return False
        name = self.document.summary().get("source_name") or (self._source_path.name if self._source_path else "user_1.dat")
        result = filedialog.asksaveasfilename(parent=self, title="另存为", initialdir=str(application_directory()),
                                            initialfile=str(name), defaultextension=".dat",
                                            filetypes=[("枪火重生存档", "*.dat"), ("所有文件", "*.*")])
        if not result:
            return False
        target = Path(result).resolve()
        try:
            self.document.save_as(target)
        except Exception as error:
            self._show_error("保存失败", error)
            return False
        self._changed = False
        self._change_text.set("已保存")
        self._status.set(f"已保存：{target}")
        messagebox.showinfo("存档已保存", f"保存位置：\n{target}", parent=self)
        return True

    def _confirm_abandon(self) -> bool:
        if self.document is None:
            return True
        pending = self._changed or self._weapon_pending() or self._soul.get().strip() != str(self.document.get_soul())
        if not pending:
            return True
        answer = messagebox.askyesnocancel("还有未保存的修改", "先保存当前修改吗？\n\n选择“否”会放弃本次未保存的修改。", parent=self)
        if answer is None:
            return False
        return self.export_document() if answer else True

    def _close(self) -> None:
        if self._confirm_abandon():
            self.destroy()


def run_app(initial_path: str | Path | None = None) -> None:
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    app = EditorApp()
    if initial_path:
        path = Path(initial_path)
        app.after(100, lambda: app.open_document(path))
    app.mainloop()


def main() -> None:
    run_app(sys.argv[1] if len(sys.argv) > 1 else None)


if __name__ == "__main__":
    main()
