import sys
import sqlite3
from datetime import datetime
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QTableWidget, QTableWidgetItem, QLineEdit, QLabel, QComboBox, QMessageBox
)
from PySide6.QtGui import QIntValidator
from PySide6.QtCore import Qt, QTimer
import os, time, shutil
# ---- DATABASE SETUP ----
# Common data directory so .py and .exe share the same DB and backups
APP_NAME = "ElectroLiberte"
APPDATA_DIR = os.environ.get("APPDATA")  # e.g., C:\Users\<user>\AppData\Roaming
if APPDATA_DIR:
    DATA_DIR = os.path.join(APPDATA_DIR, APP_NAME)
else:
    # Fallback for non-Windows or if APPDATA missing
    DATA_DIR = os.path.join(os.path.expanduser("~"), f".{APP_NAME}")

os.makedirs(DATA_DIR, exist_ok=True)
DB_PATH = os.path.join(DATA_DIR, "business.db")
BACKUP_DIR = os.path.join(DATA_DIR, "backups")
os.makedirs(BACKUP_DIR, exist_ok=True)

# One-time migration: if a legacy DB exists in current folder and no DB yet in DATA_DIR, copy it
LEGACY_DB = os.path.join(os.getcwd(), "business.db")
if os.path.isfile(LEGACY_DB) and not os.path.isfile(DB_PATH):
    try:
        shutil.copy2(LEGACY_DB, DB_PATH)
    except Exception:
        pass

conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()
# Recommended pragmas for desktop apps
cursor.execute("PRAGMA journal_mode=WAL;")
cursor.execute("PRAGMA synchronous=NORMAL;")
cursor.execute("PRAGMA foreign_keys=ON;")
cursor.execute("""
CREATE TABLE IF NOT EXISTS inventory (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    type TEXT,
    manufacturer TEXT,
    reference TEXT,
    quantity INTEGER,
    last_edited TEXT
)
""")

# Add finance table
cursor.execute("""
CREATE TABLE IF NOT EXISTS finances (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT,
    description TEXT,
    amount REAL,
    type TEXT CHECK(type IN ('income', 'expense')),
    category TEXT,
    notes TEXT,
    last_edited TEXT
)
""")

# Indexes + uniqueness to keep data clean and searches fast
cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_inventory_unique ON inventory(type COLLATE NOCASE, manufacturer COLLATE NOCASE, reference COLLATE NOCASE);")
cursor.execute("CREATE INDEX IF NOT EXISTS idx_inventory_type ON inventory(type COLLATE NOCASE)")
cursor.execute("CREATE INDEX IF NOT EXISTS idx_inventory_manufacturer ON inventory(manufacturer COLLATE NOCASE)")
cursor.execute("CREATE INDEX IF NOT EXISTS idx_inventory_reference ON inventory(reference COLLATE NOCASE)")

# Finance indexes
cursor.execute("CREATE INDEX IF NOT EXISTS idx_finances_date ON finances(date)")
cursor.execute("CREATE INDEX IF NOT EXISTS idx_finances_type ON finances(type)")
cursor.execute("CREATE INDEX IF NOT EXISTS idx_finances_category ON finances(category)")
conn.commit()

# ---- BACKUP/HEALTH HELPERS ----
def db_ok() -> bool:
    try:
        cursor.execute("PRAGMA quick_check;")
        return cursor.fetchone()[0] == "ok"
    except sqlite3.DatabaseError:
        return False

def backup_database(src_path: str = DB_PATH, backup_dir: str = BACKUP_DIR, max_backups: int = 10) -> str:
    """Create backup with automatic cleanup of old backups"""
    try:
        os.makedirs(backup_dir, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        dst_path = os.path.join(backup_dir, f"business_{stamp}.db")
        
        with sqlite3.connect(src_path) as src, sqlite3.connect(dst_path) as dst:
            src.backup(dst)
        
        # Clean up old backups
        cleanup_old_backups(backup_dir, max_backups)
        
        return dst_path
    except Exception as e:
        print(f"Backup failed: {e}")
        return ""

def cleanup_old_backups(backup_dir: str = BACKUP_DIR, max_backups: int = 10):
    """Remove old backups, keeping only the most recent ones"""
    try:
        if not os.path.isdir(backup_dir):
            return
        
        backup_files = []
        for f in os.listdir(backup_dir):
            if f.endswith(".db") and f.startswith("business_"):
                file_path = os.path.join(backup_dir, f)
                backup_files.append((file_path, os.path.getmtime(file_path)))
        
        backup_files.sort(key=lambda x: x[1], reverse=True)
        
        for file_path, _ in backup_files[max_backups:]:
            try:
                os.remove(file_path)
            except OSError as e:
                print(f"Failed to remove old backup {file_path}: {e}")
                
    except Exception as e:
        print(f"Backup cleanup failed: {e}")

def restore_latest_backup(dst_path: str = DB_PATH, backup_dir: str = BACKUP_DIR) -> bool:
    try:
        if not os.path.isdir(backup_dir):
            return False
        
        backups = sorted(
            (os.path.join(backup_dir, f) for f in os.listdir(backup_dir) if f.endswith(".db")),
            key=os.path.getmtime,
            reverse=True
        )
        if not backups:
            return False
        
        latest = backups[0]
        with sqlite3.connect(latest) as src, sqlite3.connect(dst_path) as dst:
            src.backup(dst)
        return True
    except Exception as e:
        print(f"Restore failed: {e}")
        return False

# ---- MAIN APP ----
class BusinessApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Electro liberte")
        self.setGeometry(500, 200, 800, 600)  # Larger window for better usability
        self.setStyleSheet("""
            QMainWindow {
                background-color: #f5f5f5;
            }
            QPushButton {
                background-color: #4CAF50;
                color: white;
                border: none;
                padding: 10px 20px;
                font-size: 14px;
                border-radius: 5px;
                margin: 5px;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
            QPushButton:pressed {
                background-color: #3d8b40;
            }
            QLabel {
                font-size: 16px;
                color: #333;
                margin: 10px;
            }
            QLineEdit {
                padding: 8px;
                border: 2px solid #ddd;
                border-radius: 4px;
                font-size: 12px;
            }
            QLineEdit:focus {
                border-color: #4CAF50;
            }
            QTableWidget {
                border: 1px solid #ddd;
                gridline-color: #ddd;
                background-color: white;
                alternate-background-color: #f8f9fa;
                selection-background-color: #e3f2fd;
                selection-color: #2c3e50;
            }
            QTableWidget::item:selected {
                background-color: #e3f2fd;
                color: #2c3e50;
            }
            QTableWidget::item {
                color: #2c3e50;
                padding: 4px;
                border: none;
            }
            QTableWidget::item:hover {
                background-color: #f0f8ff;
            }
            QTableWidget::item:focus {
                background-color: #e3f2fd;
                border: 1px solid #2196F3;
            }
            QHeaderView::section {
                background-color: #f8f9fa;
                padding: 8px;
                border: 1px solid #ddd;
                font-weight: bold;
                color: #2c3e50;
            }
            QComboBox {
                padding: 8px;
                border: 2px solid #ddd;
                border-radius: 4px;
                background-color: white;
            }
        """)
        
        self.main_widget = QWidget()
        self.layout = QVBoxLayout()
        self.layout.setSpacing(15)
        self.layout.setContentsMargins(20, 20, 20, 20)
        self.main_widget.setLayout(self.layout)
        self.setCentralWidget(self.main_widget)

        # Add status bar
        self.statusBar = self.statusBar()
        self.statusBar.showMessage("Ready")

        self.show_main_menu()

    # ---- MAIN MENU ----
    def show_main_menu(self):
        self.clear_layout()
        self.setWindowTitle("Electro liberte - Business Management System")
        self.statusBar.showMessage("Main Menu")

        # Title
        title_label = QLabel("🏢 Business Management System")
        title_label.setStyleSheet("font-size: 24px; font-weight: bold; color: #2c3e50; margin: 20px;")
        title_label.setAlignment(Qt.AlignCenter)
        self.layout.addWidget(title_label)

        subtitle_label = QLabel("Choose what to manage:")
        subtitle_label.setStyleSheet("font-size: 18px; color: #7f8c8d; margin: 10px;")
        subtitle_label.setAlignment(Qt.AlignCenter)
        self.layout.addWidget(subtitle_label)

        # Buttons container
        buttons_layout = QHBoxLayout()
        buttons_layout.setSpacing(30)
        buttons_layout.setAlignment(Qt.AlignCenter)

        # Inventory button
        inventory_button = QPushButton("📦 Inventory Management")
        inventory_button.setMinimumSize(200, 80)
        inventory_button.setStyleSheet("""
            QPushButton {
                background-color: #3498db;
                font-size: 16px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #2980b9;
            }
        """)
        inventory_button.clicked.connect(self.show_inventory)
        buttons_layout.addWidget(inventory_button)

        # Finance button
        finance_button = QPushButton("💰 Financial Management")
        finance_button.setMinimumSize(200, 80)
        finance_button.setStyleSheet("""
            QPushButton {
                background-color: #27ae60;
                font-size: 16px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #229954;
            }
        """)
        finance_button.clicked.connect(self.show_finances)
        buttons_layout.addWidget(finance_button)

        self.layout.addLayout(buttons_layout)

        # Keyboard shortcuts info
        shortcuts_label = QLabel("💡 Tip: Use Ctrl+I for Inventory, Ctrl+F for Finances")
        shortcuts_label.setStyleSheet("font-size: 12px; color: #95a5a6; margin: 20px;")
        shortcuts_label.setAlignment(Qt.AlignCenter)
        self.layout.addWidget(shortcuts_label)

        # Add keyboard shortcuts
        self.setup_shortcuts()

    def setup_shortcuts(self):
        """Setup keyboard shortcuts for quick navigation"""
        from PySide6.QtGui import QShortcut, QKeySequence
        
        # Inventory shortcut
        inventory_shortcut = QShortcut(QKeySequence("Ctrl+I"), self)
        inventory_shortcut.activated.connect(self.show_inventory)
        
        # Finance shortcut
        finance_shortcut = QShortcut(QKeySequence("Ctrl+F"), self)
        finance_shortcut.activated.connect(self.show_finances)
        
        # Main menu shortcut
        menu_shortcut = QShortcut(QKeySequence("Ctrl+M"), self)
        menu_shortcut.activated.connect(self.show_main_menu)

    # ---- INVENTORY ----
    def show_inventory(self):
        self.clear_layout()
        self.setWindowTitle("📦 Inventory Management")
        self.statusBar.showMessage("Inventory Management")

        # Header with back button
        header_layout = QHBoxLayout()
        back_button = QPushButton("⬅ Back to Main Menu")
        back_button.setStyleSheet("""
            QPushButton {
                background-color: #95a5a6;
                font-size: 12px;
                padding: 8px 16px;
            }
        """)
        back_button.clicked.connect(self.show_main_menu)
        header_layout.addWidget(back_button)
        
        title_label = QLabel("📦 Inventory Management")
        title_label.setStyleSheet("font-size: 20px; font-weight: bold; color: #2c3e50; margin: 10px;")
        title_label.setAlignment(Qt.AlignCenter)
        header_layout.addWidget(title_label)
        
        # Add some spacing
        header_layout.addStretch()
        self.layout.addLayout(header_layout)

        # Search bar
        search_layout = QHBoxLayout()
        search_label = QLabel("Search: ")
        self.search_input = QLineEdit()
        search_layout.addWidget(search_label)
        search_layout.addWidget(self.search_input)
        self.layout.addLayout(search_layout)

        # Debounce search to avoid reloading on every keystroke
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(250)
        self.search_input.textChanged.connect(lambda: self.search_timer.start())
        self.search_timer.timeout.connect(self.load_inventory)

        # Filter dropdowns
        filter_layout = QHBoxLayout()
        filter_layout.setSpacing(15)
        
        type_label = QLabel("📋 Filter Type:")
        type_label.setStyleSheet("font-weight: bold; color: #2c3e50;")
        self.type_filter = QComboBox()
        self.type_filter.setEditable(False)
        self.type_filter.addItem("All Types")
        self.type_filter.currentIndexChanged.connect(self.load_inventory)
        
        manufacturer_label = QLabel("🏭 Filter Manufacturer:")
        manufacturer_label.setStyleSheet("font-weight: bold; color: #2c3e50;")
        self.manufacturer_filter = QComboBox()
        self.manufacturer_filter.setEditable(False)
        self.manufacturer_filter.addItem("All Manufacturers")
        self.manufacturer_filter.currentIndexChanged.connect(self.load_inventory)
        
        filter_layout.addWidget(type_label)
        filter_layout.addWidget(self.type_filter)
        filter_layout.addWidget(manufacturer_label)
        filter_layout.addWidget(self.manufacturer_filter)
        filter_layout.addStretch()
        self.layout.addLayout(filter_layout)

        # Table
        self.table = QTableWidget()
        self.table.setSortingEnabled(True)
        self.table.itemChanged.connect(self.update_inventory)
        
        # Improve table editing experience
        self.table.setAlternatingRowColors(True)  # Alternate row colors for better readability
        self.table.setSelectionBehavior(QTableWidget.SelectRows)  # Select entire rows
        self.table.setEditTriggers(QTableWidget.EditKeyPressed)  # F2 key to edit
        
        # Enable double-click editing manually
        self.table.itemDoubleClicked.connect(self.on_item_double_clicked)
        
        self.layout.addWidget(self.table)
        delete_button = QPushButton("🗑 Delete Selected")
        delete_button.clicked.connect(self.delete_selected_items)
        self.layout.addWidget(delete_button)

        # Add new item form with better styling
        form_label = QLabel("➕ Add New Item")
        form_label.setStyleSheet("font-size: 16px; font-weight: bold; color: #2c3e50; margin: 10px 0;")
        self.layout.addWidget(form_label)
        
        form_layout = QHBoxLayout()
        form_layout.setSpacing(10)
        
        # Input fields with better styling
        self.type_input = QLineEdit()
        self.type_input.setPlaceholderText("Type (e.g., Resistor, Capacitor)")
        self.type_input.setMinimumWidth(150)
        
        self.manufacturer_input = QLineEdit()
        self.manufacturer_input.setPlaceholderText("Manufacturer")
        self.manufacturer_input.setMinimumWidth(150)
        
        self.reference_input = QLineEdit()
        self.reference_input.setPlaceholderText("Reference/Model")
        self.reference_input.setMinimumWidth(150)
        
        self.qty_input = QLineEdit()
        self.qty_input.setPlaceholderText("Quantity")
        self.qty_input.setMinimumWidth(100)
        self.qty_input.setValidator(QIntValidator(0, 1_000_000, self))
        
        add_button = QPushButton("➕ Add Item")
        add_button.setStyleSheet("""
            QPushButton {
                background-color: #27ae60;
                font-weight: bold;
                padding: 12px 20px;
            }
            QPushButton:hover {
                background-color: #229954;
            }
        """)
        add_button.clicked.connect(self.add_inventory)
        
        form_layout.addWidget(self.type_input)
        form_layout.addWidget(self.manufacturer_input)
        form_layout.addWidget(self.reference_input)
        form_layout.addWidget(self.qty_input)
        form_layout.addWidget(add_button)
        form_layout.addStretch()
        self.layout.addLayout(form_layout)

        # Load inventory and populate filter options
        self.load_inventory()
        self.populate_filters()

    def populate_filters(self):
        # Types (unique, case-insensitive, trimmed)
        cursor.execute("SELECT type FROM inventory WHERE type IS NOT NULL")
        raw_types = [(row[0] or "").strip() for row in cursor.fetchall()]
        seen_types = set()
        types = []
        for t in raw_types:
            key = t.casefold()
            if t and key not in seen_types:
                seen_types.add(key)
                types.append(t)
        types.sort(key=str.casefold)

        self.type_filter.blockSignals(True)
        self.type_filter.clear()
        self.type_filter.addItem("All Types")
        self.type_filter.addItems(types)
        self.type_filter.blockSignals(False)

        # Manufacturers (unique, case-insensitive, trimmed)
        cursor.execute("SELECT manufacturer FROM inventory WHERE manufacturer IS NOT NULL")
        raw_manu = [(row[0] or "").strip() for row in cursor.fetchall()]
        seen_manu = set()
        manufacturers = []
        for m in raw_manu:
            key = m.casefold()
            if m and key not in seen_manu:
                seen_manu.add(key)
                manufacturers.append(m)
        manufacturers.sort(key=str.casefold)

        self.manufacturer_filter.blockSignals(True)
        self.manufacturer_filter.clear()
        self.manufacturer_filter.addItem("All Manufacturers")
        self.manufacturer_filter.addItems(manufacturers)
        self.manufacturer_filter.blockSignals(False)

    def load_inventory(self):
        search_text = (self.search_input.text() if hasattr(self, "search_input") else "").lower()
        type_sel = self.type_filter.currentText()
        manufacturer_sel = self.manufacturer_filter.currentText()

        query = "SELECT id, type, manufacturer, reference, quantity, last_edited FROM inventory"
        cursor.execute(query)
        rows = cursor.fetchall()

        filtered = []
        for r in rows:
            if (type_sel == "All Types" or (r[1] or "").strip() == type_sel) and \
               (manufacturer_sel == "All Manufacturers" or (r[2] or "").strip() == manufacturer_sel):
                if (search_text in (r[1] or "").lower()) or (search_text in (r[2] or "").lower()) or (search_text in (r[3] or "").lower()):
                    filtered.append(r)

        self.table.blockSignals(True)
        self.table.setRowCount(len(filtered))
        self.table.setColumnCount(6)  # 6 columns total: ID (hidden) + 5 visible
        self.table.setHorizontalHeaderLabels(["ID", "Type", "Manufacturer", "Reference", "Quantity", "Last Edited"])
        
        for i, row in enumerate(filtered):
            # Column 0: ID (hidden but accessible)
            id_item = QTableWidgetItem(str(row[0]))
            id_item.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
            self.table.setItem(i, 0, id_item)
            
            # Columns 1-5: Visible data (Type, Manufacturer, Reference, Quantity, Last Edited)
            for j, val in enumerate(row[1:], start=1):
                item = QTableWidgetItem("" if val is None else str(val))
                if j == 5:  # Last Edited column not editable
                    item.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
                else:
                    # Make editable items have better text display
                    item.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled | Qt.ItemIsEditable)
                    item.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)  # Left-align text, center vertically
                self.table.setItem(i, j, item)
        
        # Hide the ID column (column 0) but keep it accessible for operations
        self.table.hideColumn(0)
        
        self.table.blockSignals(False)
        self.table.resizeColumnsToContents()
        
        # Fix row height to ensure text is fully visible during editing
        self.table.verticalHeader().setDefaultSectionSize(25)  # Increase row height
        self.table.setWordWrap(False)  # Prevent text wrapping which can cause display issues

    def on_item_double_clicked(self, item):
        """Handle double-click events to ensure proper text editing"""
        if item.column() in [0, 5]:  # ID and Last Edited columns are read-only
            return
        
        # Enable editing for this item and start editing
        item.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled | Qt.ItemIsEditable)
        self.table.editItem(item)

    def add_inventory(self):
        type_ = self.type_input.text().strip()
        manu = self.manufacturer_input.text().strip()
        ref = self.reference_input.text().strip()
        qty = self.qty_input.text().strip()

        if not (type_ and manu and ref and qty.isdigit()):
            QMessageBox.warning(self, "Missing Data", "Please fill in all fields. Quantity must be a number.")
            return
        
        qty_int = int(qty)
        if qty_int < 0:
            QMessageBox.warning(self, "Invalid Quantity", "Quantity cannot be negative.")
            return

        now = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            cursor.execute(
                "INSERT INTO inventory (type, manufacturer, reference, quantity, last_edited) VALUES (?, ?, ?, ?, ?)",
                (type_, manu, ref, qty_int, now)
            )
            conn.commit()
            
            # Clear inputs after successful addition
            self.type_input.clear()
            self.manufacturer_input.clear()
            self.reference_input.clear()
            self.qty_input.clear()
            
            # Refresh the display
            self.populate_filters()
            self.load_inventory()
            
            QMessageBox.information(self, "Success", "Item added successfully!")
            
        except sqlite3.IntegrityError:
            QMessageBox.warning(self, "Duplicate Item", "This product already exists in the inventory.")
        except Exception as e:
            QMessageBox.critical(self, "Database Error", f"Failed to add item: {str(e)}")
            conn.rollback()

    def closeEvent(self, event):
        try:
            self.statusBar.showMessage("Creating backup...")
            backup_path = backup_database()
            if backup_path:
                self.statusBar.showMessage(f"Backup created: {os.path.basename(backup_path)}")
            else:
                self.statusBar.showMessage("Backup failed")
        except Exception as e:
            self.statusBar.showMessage(f"Backup error: {str(e)}")
        
        super().closeEvent(event)

    def update_inventory(self, item):
        row = item.row()
        col = item.column()
        
        try:
            # Get the ID from the hidden first column (column 0)
            id_item = int(self.table.item(row, 0).text())
            new_value = item.text().strip()
            now = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")

            # Guard blanks for text fields (adjust indices since ID is in column 0)
            if col in (1, 2, 3) and not new_value:  # Type, Manufacturer, Reference (visible columns 1,2,3)
                QMessageBox.warning(self, "Invalid Input", "Text fields cannot be empty.")
                self.load_inventory()  # revert invalid input
                return

            # Validate and update based on column (adjust for hidden ID column)
            if col == 1:  # Type (visible column 1, data column 1)
                cursor.execute("UPDATE inventory SET type=?, last_edited=? WHERE id=?", (new_value, now, id_item))
            elif col == 2:  # Manufacturer (visible column 2, data column 2)
                cursor.execute("UPDATE inventory SET manufacturer=?, last_edited=? WHERE id=?", (new_value, now, id_item))
            elif col == 3:  # Reference (visible column 3, data column 3)
                cursor.execute("UPDATE inventory SET reference=?, last_edited=? WHERE id=?", (new_value, now, id_item))
            elif col == 4:  # Quantity (visible column 4, data column 4)
                if not new_value.isdigit():
                    QMessageBox.warning(self, "Invalid Quantity", "Quantity must be a number.")
                    self.load_inventory()
                    return
                
                qty_int = int(new_value)
                if qty_int < 0:
                    QMessageBox.warning(self, "Invalid Quantity", "Quantity cannot be negative.")
                    self.load_inventory()
                    return
                    
                cursor.execute("UPDATE inventory SET quantity=?, last_edited=? WHERE id=?", (qty_int, now, id_item))
            else:
                return

            conn.commit()
            
            # Refresh filters and display
            self.populate_filters()
            self.load_inventory()
            
        except sqlite3.IntegrityError:
            QMessageBox.warning(self, "Duplicate Item", "Update would create a duplicate product.")
            self.load_inventory()
        except Exception as e:
            QMessageBox.critical(self, "Database Error", f"Failed to update item: {str(e)}")
            conn.rollback()
            self.load_inventory()

    # ---- HELPER ----
    def clear_layout(self):
        while self.layout.count():
            child = self.layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
            elif child.layout():
                self.clear_sub_layout(child.layout())

    def clear_sub_layout(self, layout):
        while layout.count():
            child = layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
            elif child.layout():
                self.clear_sub_layout(child.layout())

    def delete_selected_items(self):
        selected = self.table.selectionModel().selectedRows()
        if not selected:
            QMessageBox.information(self, "No Selection", "Please select items to delete.")
            return
        
        confirm = QMessageBox.question(
            self, "Confirm Delete",
            f"Delete {len(selected)} selected item(s)?\nThis action cannot be undone.",
            QMessageBox.Yes | QMessageBox.No
        )
        if confirm != QMessageBox.Yes:
            return
        
        try:
            deleted_count = 0
            for index in selected:
                # Get ID from the hidden first column
                id_item = int(self.table.item(index.row(), 0).text())
                cursor.execute("DELETE FROM inventory WHERE id=?", (id_item,))
                deleted_count += 1
            
            conn.commit()
            self.populate_filters()
            self.load_inventory()
            
            QMessageBox.information(self, "Success", f"Successfully deleted {deleted_count} item(s).")
            
        except Exception as e:
            QMessageBox.critical(self, "Database Error", f"Failed to delete items: {str(e)}")
            conn.rollback()

    # ---- FINANCE MANAGEMENT ----
    def show_finances(self):
        self.clear_layout()
        self.setWindowTitle("💰 Financial Management")
        self.statusBar.showMessage("Financial Management")

        # Header with back button
        header_layout = QHBoxLayout()
        back_button = QPushButton("⬅ Back to Main Menu")
        back_button.setStyleSheet("""
            QPushButton {
                background-color: #95a5a6;
                font-size: 12px;
                padding: 8px 16px;
            }
        """)
        back_button.clicked.connect(self.show_main_menu)
        header_layout.addWidget(back_button)
        
        title_label = QLabel("💰 Financial Management")
        title_label.setStyleSheet("font-size: 20px; font-weight: bold; color: #2c3e50; margin: 10px;")
        title_label.setAlignment(Qt.AlignCenter)
        header_layout.addWidget(title_label)
        
        header_layout.addStretch()
        self.layout.addLayout(header_layout)

        # Summary section with better styling
        summary_layout = QHBoxLayout()
        summary_layout.setSpacing(20)
        
        # Style for summary labels
        summary_style = """
            QLabel {
                background-color: white;
                border: 2px solid #ddd;
                border-radius: 8px;
                padding: 15px;
                font-size: 14px;
                font-weight: bold;
                min-width: 150px;
            }
        """
        
        self.total_income_label = QLabel("Total Income: $0.00")
        self.total_income_label.setStyleSheet(summary_style + "border-color: #27ae60; color: #27ae60;")
        self.total_expense_label = QLabel("Total Expense: $0.00")
        self.total_expense_label.setStyleSheet(summary_style + "border-color: #e74c3c; color: #e74c3c;")
        self.balance_label = QLabel("Balance: $0.00")
        self.balance_label.setStyleSheet(summary_style + "border-color: #3498db; color: #3498db;")
        
        summary_layout.addWidget(self.total_income_label)
        summary_layout.addWidget(self.total_expense_label)
        summary_layout.addWidget(self.balance_label)
        self.layout.addLayout(summary_layout)

        # Search and filters
        search_layout = QHBoxLayout()
        search_label = QLabel("Search: ")
        self.finance_search_input = QLineEdit()
        self.finance_search_input.setPlaceholderText("Search descriptions, notes...")
        search_layout.addWidget(search_label)
        search_layout.addWidget(self.finance_search_input)
        self.layout.addLayout(search_layout)

        # Debounce search
        self.finance_search_timer = QTimer(self)
        self.finance_search_timer.setSingleShot(True)
        self.finance_search_timer.setInterval(250)
        self.finance_search_input.textChanged.connect(lambda: self.finance_search_timer.start())
        self.finance_search_timer.timeout.connect(self.load_finances)

        # Filter dropdowns
        filter_layout = QHBoxLayout()
        self.finance_type_filter = QComboBox()
        self.finance_type_filter.addItems(["All Types", "income", "expense"])
        self.finance_type_filter.currentIndexChanged.connect(self.load_finances)
        
        self.finance_category_filter = QComboBox()
        self.finance_category_filter.addItem("All Categories")
        self.finance_category_filter.currentIndexChanged.connect(self.load_finances)
        
        filter_layout.addWidget(QLabel("Type:"))
        filter_layout.addWidget(self.finance_type_filter)
        filter_layout.addWidget(QLabel("Category:"))
        filter_layout.addWidget(self.finance_category_filter)
        self.layout.addLayout(filter_layout)

        # Finance table
        self.finance_table = QTableWidget()
        self.finance_table.setSortingEnabled(True)
        self.finance_table.itemChanged.connect(self.update_finance)
        self.layout.addWidget(self.finance_table)

        # Delete button
        delete_finance_button = QPushButton("🗑 Delete Selected")
        delete_finance_button.clicked.connect(self.delete_selected_finances)
        self.layout.addWidget(delete_finance_button)

        # Add new finance entry
        form_layout = QHBoxLayout()
        self.date_input = QLineEdit()
        self.date_input.setPlaceholderText("YYYY-MM-DD")
        self.date_input.setText(datetime.now().strftime("%Y-%m-%d"))
        
        self.description_input = QLineEdit()
        self.description_input.setPlaceholderText("Description")
        
        self.amount_input = QLineEdit()
        self.amount_input.setPlaceholderText("Amount")
        self.amount_input.setValidator(QIntValidator(-999999, 999999, self))
        
        self.type_input = QComboBox()
        self.type_input.addItems(["income", "expense"])
        
        self.category_input = QLineEdit()
        self.category_input.setPlaceholderText("Category")
        
        self.notes_input = QLineEdit()
        self.notes_input.setPlaceholderText("Notes")
        
        add_finance_button = QPushButton("Add Entry")
        add_finance_button.clicked.connect(self.add_finance)
        
        form_layout.addWidget(self.date_input)
        form_layout.addWidget(self.description_input)
        form_layout.addWidget(self.amount_input)
        form_layout.addWidget(self.type_input)
        form_layout.addWidget(self.category_input)
        form_layout.addWidget(self.notes_input)
        form_layout.addWidget(add_finance_button)
        self.layout.addLayout(form_layout)

        # Load finances and populate filters
        self.load_finances()
        self.populate_finance_filters()

    def populate_finance_filters(self):
        # Categories (unique, case-insensitive)
        cursor.execute("SELECT DISTINCT category FROM finances WHERE category IS NOT NULL AND category != ''")
        categories = [row[0] for row in cursor.fetchall()]
        categories.sort(key=str.casefold)

        self.finance_category_filter.blockSignals(True)
        self.finance_category_filter.clear()
        self.finance_category_filter.addItem("All Categories")
        self.finance_category_filter.addItems(categories)
        self.finance_category_filter.blockSignals(False)

    def load_finances(self):
        search_text = (self.finance_search_input.text() if hasattr(self, "finance_search_input") else "").lower()
        type_sel = self.finance_type_filter.currentText()
        category_sel = self.finance_category_filter.currentText()

        query = "SELECT id, date, description, amount, type, category, notes, last_edited FROM finances"
        cursor.execute(query)
        rows = cursor.fetchall()

        filtered = []
        for r in rows:
            if (type_sel == "All Types" or r[4] == type_sel) and \
               (category_sel == "All Categories" or (r[5] or "").strip() == category_sel):
                if (search_text in (r[2] or "").lower()) or (search_text in (r[6] or "").lower()):
                    filtered.append(r)

        self.finance_table.blockSignals(True)
        self.finance_table.setRowCount(len(filtered))
        self.finance_table.setColumnCount(8)
        self.finance_table.setHorizontalHeaderLabels(["ID", "Date", "Description", "Amount", "Type", "Category", "Notes", "Last Edited"])
        
        for i, row in enumerate(filtered):
            for j, val in enumerate(row):
                item = QTableWidgetItem("" if val is None else str(val))
                if j == 0 or j == 7:  # ID and Last Edited not editable
                    item.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
                self.finance_table.setItem(i, j, item)
        
        self.finance_table.blockSignals(False)
        self.finance_table.resizeColumnsToContents()
        
        # Update summary
        self.update_finance_summary()

    def update_finance_summary(self):
        cursor.execute("SELECT type, SUM(amount) FROM finances GROUP BY type")
        totals = dict(cursor.fetchall())
        
        total_income = totals.get('income', 0)
        total_expense = totals.get('expense', 0)
        balance = total_income - total_expense
        
        self.total_income_label.setText(f"Total Income: ${total_income:.2f}")
        self.total_expense_label.setText(f"Total Expense: ${total_expense:.2f}")
        self.balance_label.setText(f"Balance: ${balance:.2f}")

    def add_finance(self):
        date = self.date_input.text().strip()
        description = self.description_input.text().strip()
        amount = self.amount_input.text().strip()
        type_ = self.type_input.currentText()
        category = self.category_input.text().strip()
        notes = self.notes_input.text().strip()

        if not (date and description and amount):
            QMessageBox.warning(self, "Missing Data", "Please fill in date, description, and amount.")
            return

        try:
            float(amount)
        except ValueError:
            QMessageBox.warning(self, "Invalid Amount", "Amount must be a valid number.")
            return

        now = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            cursor.execute(
                "INSERT INTO finances (date, description, amount, type, category, notes, last_edited) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (date, description, float(amount), type_, category, notes, now)
            )
            conn.commit()
        except Exception as e:
            QMessageBox.critical(self, "Database Error", f"Failed to add finance entry: {str(e)}")
            return

        # Clear inputs
        self.description_input.clear()
        self.amount_input.clear()
        self.category_input.clear()
        self.notes_input.clear()
        
        self.populate_finance_filters()
        self.load_finances()

    def update_finance(self, item):
        row = item.row()
        col = item.column()
        id_item = int(self.finance_table.item(row, 0).text())
        new_value = item.text().strip()
        now = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")

        # Guard blanks for required fields
        if col in (1, 2) and not new_value:  # Date and Description are required
            self.load_finances()
            return

        try:
            if col == 1:  # Date
                cursor.execute("UPDATE finances SET date=?, last_edited=? WHERE id=?", (new_value, now, id_item))
            elif col == 2:  # Description
                cursor.execute("UPDATE finances SET description=?, last_edited=? WHERE id=?", (new_value, now, id_item))
            elif col == 3:  # Amount
                try:
                    amount = float(new_value)
                    cursor.execute("UPDATE finances SET amount=?, last_edited=? WHERE id=?", (amount, now, id_item))
                except ValueError:
                    self.load_finances()
                    return
            elif col == 4:  # Type
                if new_value not in ['income', 'expense']:
                    self.load_finances()
                    return
                cursor.execute("UPDATE finances SET type=?, last_edited=? WHERE id=?", (new_value, now, id_item))
            elif col == 5:  # Category
                cursor.execute("UPDATE finances SET category=?, last_edited=? WHERE id=?", (new_value, now, id_item))
            elif col == 6:  # Notes
                cursor.execute("UPDATE finances SET notes=?, last_edited=? WHERE id=?", (new_value, now, id_item))
            else:
                return

            conn.commit()
        except Exception as e:
            QMessageBox.critical(self, "Database Error", f"Failed to update finance entry: {str(e)}")
            self.load_finances()
            return

        self.populate_finance_filters()
        self.load_finances()

    def delete_selected_finances(self):
        selected = self.finance_table.selectionModel().selectedRows()
        if not selected:
            return
        
        confirm = QMessageBox.question(
            self, "Confirm Delete",
            f"Delete {len(selected)} selected finance entry(ies)?",
            QMessageBox.Yes | QMessageBox.No
        )
        if confirm != QMessageBox.Yes:
            return
        
        for index in selected:
            id_item = int(self.finance_table.item(index.row(), 0).text())
            cursor.execute("DELETE FROM finances WHERE id=?", (id_item,))
        
        conn.commit()
        self.populate_finance_filters()
        self.load_finances()

    def closeEvent(self, event):
        try:
            backup_database()
        except Exception:
            pass
        super().closeEvent(event)


# ---- RUN APP ----
app = QApplication(sys.argv)
window = BusinessApp()
window.show()
# Example: backup on closeEvent
class BusinessApp(QMainWindow):
    # ...
    def closeEvent(self, event):
        try:
            backup_database()
        except Exception:
            pass
        super().closeEvent(event)
sys.exit(app.exec())