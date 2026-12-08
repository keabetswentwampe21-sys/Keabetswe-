"""Network Asset Manager desktop application.

Uses only Python's standard library: tkinter, sqlite3, csv, and ipaddress.
"""

from __future__ import annotations

import csv
import ipaddress
import sqlite3
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

DB_PATH = Path(__file__).with_name("network_assets.db")
STATUSES = ("Active", "Maintenance", "Retired", "Planned")
ASSET_TYPES = ("Router", "Switch", "Firewall", "Server", "Access Point", "Printer", "Other")


class AssetDatabase:
    def __init__(self, path: Path = DB_PATH):
        self.connection = sqlite3.connect(path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS assets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                asset_type TEXT NOT NULL,
                ip_address TEXT NOT NULL,
                mac_address TEXT,
                vendor TEXT,
                model TEXT,
                location TEXT,
                status TEXT NOT NULL,
                owner TEXT,
                notes TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )"""
        )
        self.connection.commit()

    def list_assets(self, search: str = "", status: str = "All"):
        pattern = f"%{search.strip()}%"
        query = """SELECT * FROM assets
                   WHERE (name LIKE ? OR asset_type LIKE ? OR ip_address LIKE ?
                     OR mac_address LIKE ? OR vendor LIKE ? OR model LIKE ?
                     OR location LIKE ? OR owner LIKE ? OR notes LIKE ?)"""
        params = [pattern] * 9
        if status != "All":
            query += " AND status = ?"
            params.append(status)
        query += " ORDER BY name COLLATE NOCASE"
        return self.connection.execute(query, params).fetchall()

    def add(self, data: dict) -> int:
        columns = ", ".join(data)
        placeholders = ", ".join("?" for _ in data)
        cursor = self.connection.execute(
            f"INSERT INTO assets ({columns}) VALUES ({placeholders})", tuple(data.values())
        )
        self.connection.commit()
        return int(cursor.lastrowid)

    def update(self, asset_id: int, data: dict) -> None:
        assignments = ", ".join(f"{key} = ?" for key in data)
        self.connection.execute(
            f"UPDATE assets SET {assignments}, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (*data.values(), asset_id),
        )
        self.connection.commit()

    def delete(self, asset_id: int) -> None:
        self.connection.execute("DELETE FROM assets WHERE id = ?", (asset_id,))
        self.connection.commit()

    def close(self) -> None:
        self.connection.close()


class AssetDialog(tk.Toplevel):
    def __init__(self, parent, asset=None):
        super().__init__(parent)
        self.result = None
        self.title("Edit Asset" if asset else "Add Asset")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        self.vars = {key: tk.StringVar() for key in (
            "name", "asset_type", "ip_address", "mac_address", "vendor", "model",
            "location", "status", "owner", "notes"
        )}
        fields = [
            ("Hostname / name", "name", "entry"), ("Asset type", "asset_type", "combo"),
            ("IP address", "ip_address", "entry"), ("MAC address", "mac_address", "entry"),
            ("Vendor", "vendor", "entry"), ("Model", "model", "entry"),
            ("Location", "location", "entry"), ("Status", "status", "status"),
            ("Owner / team", "owner", "entry"), ("Notes", "notes", "entry"),
        ]
        form = ttk.Frame(self, padding=16)
        form.grid(row=0, column=0, sticky="nsew")
        for row, (label, key, kind) in enumerate(fields):
            ttk.Label(form, text=label).grid(row=row, column=0, sticky="w", padx=(0, 10), pady=4)
            if kind == "combo":
                widget = ttk.Combobox(form, textvariable=self.vars[key], values=ASSET_TYPES, state="readonly", width=27)
            elif kind == "status":
                widget = ttk.Combobox(form, textvariable=self.vars[key], values=STATUSES, state="readonly", width=27)
            else:
                widget = ttk.Entry(form, textvariable=self.vars[key], width=30)
            widget.grid(row=row, column=1, sticky="ew", pady=4)
        buttons = ttk.Frame(form)
        buttons.grid(row=len(fields), column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right", padx=(8, 0))
        ttk.Button(buttons, text="Save", command=self.save).pack(side="right")
        if asset:
            for key in self.vars:
                self.vars[key].set(asset[key] or "")
        else:
            self.vars["asset_type"].set(ASSET_TYPES[0])
            self.vars["status"].set(STATUSES[0])
        self.focus_force()

    def save(self):
        data = {key: value.get().strip() for key, value in self.vars.items()}
        if not data["name"] or not data["ip_address"]:
            messagebox.showerror("Validation", "Hostname/name and IP address are required.", parent=self)
            return
        try:
            ipaddress.ip_address(data["ip_address"])
        except ValueError:
            messagebox.showerror("Validation", "Enter a valid IPv4 or IPv6 address.", parent=self)
            return
        if data["mac_address"] and len(data["mac_address"].replace(":", "").replace("-", "")) != 12:
            messagebox.showerror("Validation", "MAC address should contain 12 hexadecimal characters.", parent=self)
            return
        self.result = data
        self.destroy()


class NetworkAssetManager(tk.Tk):
    columns = ("id", "name", "asset_type", "ip_address", "mac_address", "vendor", "model", "location", "status", "owner")
    headings = {"id": "ID", "name": "Name", "asset_type": "Type", "ip_address": "IP address", "mac_address": "MAC address", "vendor": "Vendor", "model": "Model", "location": "Location", "status": "Status", "owner": "Owner"}

    def __init__(self):
        super().__init__()
        self.title("Network Asset Manager")
        self.geometry("1180x620")
        self.minsize(850, 450)
        self.db = AssetDatabase()
        self.search_var = tk.StringVar()
        self.status_var = tk.StringVar(value="All")
        self.build_ui()
        self.refresh()
        self.protocol("WM_DELETE_WINDOW", self.close)

    def build_ui(self):
        toolbar = ttk.Frame(self, padding=10)
        toolbar.pack(fill="x")
        ttk.Label(toolbar, text="Search:").pack(side="left")
        search = ttk.Entry(toolbar, textvariable=self.search_var, width=30)
        search.pack(side="left", padx=(6, 12))
        search.bind("<KeyRelease>", lambda _event: self.refresh())
        ttk.Label(toolbar, text="Status:").pack(side="left")
        status = ttk.Combobox(toolbar, textvariable=self.status_var, values=("All", *STATUSES), state="readonly", width=16)
        status.pack(side="left", padx=(6, 12))
        status.bind("<<ComboboxSelected>>", lambda _event: self.refresh())
        ttk.Button(toolbar, text="Add Asset", command=self.add_asset).pack(side="left", padx=3)
        ttk.Button(toolbar, text="Edit", command=self.edit_asset).pack(side="left", padx=3)
        ttk.Button(toolbar, text="Delete", command=self.delete_asset).pack(side="left", padx=3)
        ttk.Button(toolbar, text="Export CSV", command=self.export_csv).pack(side="right")

        frame = ttk.Frame(self, padding=(10, 0, 10, 10))
        frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(frame, columns=self.columns, show="headings", selectmode="browse")
        widths = {"id": 45, "name": 150, "asset_type": 100, "ip_address": 125, "mac_address": 125, "vendor": 100, "model": 100, "location": 110, "status": 100, "owner": 120}
        for column in self.columns:
            self.tree.heading(column, text=self.headings[column])
            self.tree.column(column, width=widths[column], minwidth=45, anchor="w")
        yscroll = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        xscroll = ttk.Scrollbar(frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        self.tree.bind("<Double-1>", lambda _event: self.edit_asset())
        self.count_label = ttk.Label(self, text="", padding=(10, 0, 10, 8))
        self.count_label.pack(anchor="w")

    def refresh(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        rows = self.db.list_assets(self.search_var.get(), self.status_var.get())
        for row in rows:
            self.tree.insert("", "end", iid=str(row["id"]), values=tuple(row[column] or "" for column in self.columns))
        self.count_label.config(text=f"{len(rows)} asset(s)")

    def selected_asset(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showinfo("Select an asset", "Select an asset first.")
            return None
        return self.db.connection.execute("SELECT * FROM assets WHERE id = ?", (int(selected[0]),)).fetchone()

    def add_asset(self):
        dialog = AssetDialog(self)
        self.wait_window(dialog)
        if dialog.result:
            self.db.add(dialog.result)
            self.refresh()

    def edit_asset(self):
        asset = self.selected_asset()
        if asset:
            dialog = AssetDialog(self, asset)
            self.wait_window(dialog)
            if dialog.result:
                self.db.update(asset["id"], dialog.result)
                self.refresh()

    def delete_asset(self):
        asset = self.selected_asset()
        if asset and messagebox.askyesno("Delete asset", f"Delete '{asset['name']}'? This cannot be undone."):
            self.db.delete(asset["id"])
            self.refresh()

    def export_csv(self):
        rows = self.db.list_assets(self.search_var.get(), self.status_var.get())
        if not rows:
            messagebox.showinfo("Export CSV", "There are no assets to export.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=(("CSV files", "*.csv"), ("All files", "*.*")))
        if path:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=self.columns)
                writer.writeheader()
                writer.writerows({column: row[column] for column in self.columns} for row in rows)
            messagebox.showinfo("Export CSV", f"Exported {len(rows)} asset(s).")

    def close(self):
        self.db.close()
        self.destroy()


if __name__ == "__main__":
    NetworkAssetManager().mainloop()
