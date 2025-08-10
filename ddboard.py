# -*- coding: utf-8 -*-
import keyboard
import time
import pyperclip
import json
import os
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
from PIL import Image, ImageTk 
from pystray import Icon as TrayIcon, MenuItem as item
import threading
import screeninfo 

# --- Konfiguráció ---
APP_NAME = "ddboard"
CONFIG_FILE = "config.json"
ICON_FILE = "icon.ico" # Ajánlott .ico fájlt használni az ablak ikonjához!
keyword_prefix = "##" # Alapértelmezett érték indításkor, ami a configból töltődik be

# --- Globális változók ---
shortcuts = {} 
current_input_buffer = "" 
app_running = True 
shortcut_listbox = None 
editing_widget = None 
settings_window_ref = None 
search_entry_var = None 
prefix_entry_var = None 

# --- Súgó ablak globális változói ---
autocomplete_window = None 
autocomplete_listbox = None 
last_display_update_time = 0 

# --- Segédfüggvények a beállítások kezeléséhez ---
def load_shortcuts():
    """Betölti a billentyűparancsokat és a prefixet a konfigurációs fájlból."""
    global shortcuts, keyword_prefix 
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                config_data = json.load(f)
                shortcuts = config_data.get('shortcuts', {})
                keyword_prefix = config_data.get('prefix', "##") 
        except json.JSONDecodeError:
            if settings_window_ref and settings_window_ref.winfo_exists():
                messagebox.showerror("Hiba", f"Hiba a konfigurációs fájl ({CONFIG_FILE}) olvasása során. Üres beállításokkal indul.", parent=settings_window_ref)
            else:
                print(f"{APP_NAME}: Hiba a konfigurációs fájl ({CONFIG_FILE}) olvasása során. Üres beállításokkal indul.")
            shortcuts = {}
            keyword_prefix = "##" 
        except Exception as e:
            if settings_window_ref and settings_window_ref.winfo_exists():
                messagebox.showerror("Hiba", f"Ismeretlen hiba a konfigurációs fájl betöltésekor: {e}", parent=settings_window_ref)
            else:
                print(f"{APP_NAME}: Ismeretlen hiba a konfigurációs fájl betöltésekor: {e}")
            shortcuts = {}
            keyword_prefix = "##" 
    else:
        shortcuts = {
            "##thx": "Köszönettel, Árpi",
            "##date": time.strftime("%Y.%m.%d."),
            "##hello": "Szia, hogy vagy!",
            "##multi": "Ez egy több soros\nszöveg, amit a\nddboard be tud írni.",
            "##test": "Ez egy teszt."
        }
        keyword_prefix = "##" 
    # Az update_shortcut_list() hívás a GUI megnyitásakor történik meg
    # Itt csak a prefix_entry_var-t frissítjük, ha már létezik
    if prefix_entry_var: 
        prefix_entry_var.set(keyword_prefix)


def save_shortcuts():
    """Elmenti a billentyűparancsokat és a prefixet a konfigurációs fájlba."""
    config_data = {
        'shortcuts': shortcuts,
        'prefix': keyword_prefix
    }
    with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
        json.dump(config_data, f, indent=4, ensure_ascii=False)
    print(f"{APP_NAME}: Beállítások elmentve ide: {CONFIG_FILE}")

def update_keyword_prefix(new_prefix):
    """Módosítja a globális prefixet és frissíti az összes kulcsszót."""
    global keyword_prefix, shortcuts
    
    new_prefix = new_prefix.strip()
    if not new_prefix:
        messagebox.showwarning("Érvénytelen előtag", "Az előtag nem lehet üres.", parent=settings_window_ref)
        if prefix_entry_var:
            prefix_entry_var.set(keyword_prefix) 
        return

    old_prefix = keyword_prefix
    if old_prefix == new_prefix:
        print(f"{APP_NAME}: Az előtag nem változott.")
        return 

    temp_shortcuts = {}
    for key, value in shortcuts.items():
        if key.startswith(old_prefix):
            base_key = key[len(old_prefix):]
            temp_shortcuts[new_prefix + base_key] = value
        else:
            temp_shortcuts[key] = value

    shortcuts = temp_shortcuts
    keyword_prefix = new_prefix
    save_shortcuts()
    update_shortcut_list(search_entry_var.get()) 
    # Frissítjük az info_label szövegét is az új prefixszel
    if settings_window_ref and hasattr(settings_window_ref, 'info_label'):
        settings_window_ref.info_label.config(text=f"Minden kulcsszó automatikusan a fenti előtaggal ({keyword_prefix}) kezdődik.")
    messagebox.showinfo("Előtag módosítva", f"Az előtag sikeresen módosítva lett '{new_prefix}'-re.\nAz összes meglévő kulcsszó frissült.", parent=settings_window_ref)


# --- Billentyűzetfigyelés logikája ---
def on_key_event(event):
    """Ez a funkció fut le minden billentyűleütéskor."""
    global current_input_buffer, shortcuts, last_display_update_time, keyword_prefix

    if event.event_type == keyboard.KEY_DOWN:
        if event.name == 'backspace':
            current_input_buffer = current_input_buffer[:-1]
        elif event.name == 'space':
            current_input_buffer += ' '
        elif len(event.name) == 1:
            current_input_buffer += event.name
        else:
            current_input_buffer = ""
            hide_autocomplete_window()
            return 

        max_buffer_len = 0
        if shortcuts:
            max_buffer_len = max(len(s) for s in shortcuts.keys()) + len(keyword_prefix) + 5 
        else:
            max_buffer_len = len(keyword_prefix) + 10 
        
        if len(current_input_buffer) > max_buffer_len:
            current_input_buffer = current_input_buffer[-max_buffer_len:]

        # --- Súgó logika ---
        # Súgóablak csak akkor jöjjön elő, ha az aktuális beállított prefix-szel kezdődik a gépelés
        if current_input_buffer.startswith(keyword_prefix):
            if time.time() - last_display_update_time > 0.05:
                update_autocomplete_list(current_input_buffer) 
                show_autocomplete_window()
                last_display_update_time = time.time()
        else:
            hide_autocomplete_window() 

        # --- Shortcut aktiválási logika ---
        # A shortcut aktiválásához továbbra is szükség van az aktuális prefix-re
        if current_input_buffer.startswith(keyword_prefix):
            for shortcut_key, full_text in shortcuts.items():
                if current_input_buffer.endswith(shortcut_key):
                    print(f"{APP_NAME}: Kulcsszó észlelve: {shortcut_key}")
                    
                    for _ in range(len(shortcut_key)):
                        keyboard.send('backspace')
                        time.sleep(0.01) 
                    
                    time.sleep(0.05) 

                    pyperclip.copy(full_text)
                    print(f"{APP_NAME}: Szöveg másolva a vágólapra: {full_text}")

                    keyboard.send('ctrl+v')
                    print(f"{APP_NAME}: Szöveg beillesztve.")
                    
                    time.sleep(0.05) 
                    
                    current_input_buffer = "" 
                    hide_autocomplete_window()
                    break 

# --- GUI logika (Tkinter) ---

def update_shortcut_list(search_term=""):
    """Frissíti a shortcutok listáját a GUI-n, figyelembe véve a keresési kifejezést."""
    if shortcut_listbox:
        for i in shortcut_listbox.get_children():
            shortcut_listbox.delete(i)
        
        search_term_lower = search_term.lower()

        for key, value in shortcuts.items():
            display_value = value.split('\n')[0]
            if '\n' in value:
                display_value += " [...]"

            if search_term_lower in key.lower() or search_term_lower in value.lower():
                shortcut_listbox.insert('', 'end', values=(key, display_value))

def ask_multiline_string(title, prompt, initialvalue="", parent=None):
    """Egy egyedi párbeszédablak több soros szöveg beviteléhez."""
    dialog = tk.Toplevel(parent)
    dialog.title(title)
    dialog.transient(parent) 
    dialog.grab_set() 
    dialog.geometry("400x300")
    
    if os.path.exists(ICON_FILE):
        try:
            dialog.iconbitmap(ICON_FILE) 
        except Exception:
            pass

    result = None

    def on_ok():
        nonlocal result
        result = text_widget.get("1.0", "end-1c") 
        dialog.destroy()

    def on_cancel():
        nonlocal result
        result = None
        dialog.destroy()

    tk.Label(dialog, text=prompt).pack(padx=10, pady=5, anchor='w')

    text_frame = ttk.Frame(dialog)
    text_frame.pack(padx=10, pady=5, fill='both', expand=True)

    text_widget = tk.Text(text_frame, wrap='word', height=8)
    text_widget.pack(side='left', fill='both', expand=True)
    text_widget.insert("1.0", initialvalue)

    text_scrollbar = ttk.Scrollbar(text_frame, command=text_widget.yview)
    text_scrollbar.pack(side='right', fill='y')
    text_widget.config(yscrollcommand=text_scrollbar.set)

    button_frame = ttk.Frame(dialog)
    button_frame.pack(pady=10)

    ttk.Button(button_frame, text="OK", command=on_ok).pack(side='left', padx=5)
    ttk.Button(button_frame, text="Mégsem", command=on_cancel).pack(side='left', padx=5)

    dialog.wait_window(dialog) 
    return result

def add_shortcut():
    """Új shortcut hozzáadása."""
    key = simpledialog.askstring("Új parancs", f"Adja meg a kulcsszót (automatikusan hozzáadódik a '{keyword_prefix}' előtag):") 
    if key is None: 
        return

    if not key.startswith(keyword_prefix):
        key = keyword_prefix + key

    text = ask_multiline_string("Új parancs", f"Adja meg a szöveget a '{key}' kulcsszóhoz:", parent=settings_window_ref)
    if text is None:
        return

    if key and text is not None: 
        if key in shortcuts:
            messagebox.showwarning("Duplikált kulcsszó", f"A '{key}' kulcsszó már létezik. Kérjük, válasszon másikat.", parent=settings_window_ref)
            return
        shortcuts[key] = text
        save_shortcuts()
        update_shortcut_list(search_entry_var.get()) 
    else:
        if not key:
            messagebox.showwarning("Hiányzó adatok", "A kulcsszó nem lehet üres.", parent=settings_window_ref)

def delete_shortcut():
    """Shortcut(ok) törlése."""
    selected_items = shortcut_listbox.selection() # selected_items, többes számban!
    if not selected_items:
        messagebox.showwarning("Nincs kiválasztva", "Válasszon ki legalább egy sort a törléshez.", parent=settings_window_ref)
        return

    # Összegyűjtjük a törölni kívánt kulcsszavakat
    keys_to_delete = []
    for item_id in selected_items:
        key = shortcut_listbox.item(item_id, 'values')[0]
        keys_to_delete.append(key)

    if messagebox.askyesno("Törlés megerősítése", f"Biztosan törli a kijelölt ({len(keys_to_delete)} db) parancsot/parancsokat?", parent=settings_window_ref):
        for key in keys_to_delete:
            if key in shortcuts:
                del shortcuts[key]
        save_shortcuts()
        update_shortcut_list(search_entry_var.get()) 

# --- Inline szerkesztéshez tartozó függvények ---
def start_inline_edit(event):
    """Elindítja a kijelölt cella helyben szerkesztését."""
    global editing_widget

    if editing_widget: 
        # Befejezi az előző szerkesztést, ha van, a megfelelő mentési logikával
        if isinstance(editing_widget, ttk.Entry):
             finish_inline_edit_keyword(shortcut_listbox.focus(), 0, editing_widget.get())
        elif isinstance(editing_widget, tk.Text):
             finish_inline_edit(shortcut_listbox.focus(), 1, editing_widget.get("1.0", "end-1c"))
        else: # Ha ismeretlen widget maradt, csak destroy
            editing_widget.destroy()
        editing_widget = None # Beállítjuk None-ra, hogy új szerkesztés kezdődhessen

    item = shortcut_listbox.focus()
    if not item: return 

    column_id = shortcut_listbox.identify_column(event.x)
    column_index = int(column_id.replace('#', '')) - 1 

    if column_index not in [0, 1]: 
        return

    x, y, width, height = shortcut_listbox.bbox(item, column_id)
    if x is None: return 

    current_key = shortcut_listbox.item(item, 'values')[0]
    
    if column_index == 1:
        width = max(width, 300) 
        height = max(height, 100) 

    if column_index == 0: # Kulcsszót szerkesztünk
        current_value = current_key
        editing_widget = ttk.Entry(shortcut_listbox) 
        editing_widget.insert(0, current_value)
        editing_widget.place(x=x, y=y, width=width, height=height, anchor='nw')
        editing_widget.focus_set()
        editing_widget.selection_range(0, tk.END)
        editing_widget.bind("<Return>", lambda e: finish_inline_edit_keyword(item, column_index, editing_widget.get())) 
        editing_widget.bind("<FocusOut>", lambda e: finish_inline_edit_keyword(item, column_index, editing_widget.get())) 
        editing_widget.bind("<Escape>", lambda e: cancel_inline_edit())

    elif column_index == 1: # Szöveget szerkesztünk
        current_value = shortcuts.get(current_key, "") 
        editing_widget = tk.Text(shortcut_listbox, wrap='word', undo=True) 
        editing_widget.place(x=x, y=y, width=width, height=height, anchor='nw')
        editing_widget.insert("1.0", current_value)
        
        text_scroll = ttk.Scrollbar(editing_widget, command=editing_widget.yview)
        text_scroll.pack(side='right', fill='y')
        editing_widget.config(yscrollcommand=text_scroll.set)

        editing_widget.focus_set()
        editing_widget.mark_set("insert", "1.0") 
        editing_widget.tag_add("sel", "1.0", "end-1c")

        editing_widget.bind("<FocusOut>", lambda e: finish_inline_edit(item, column_index, editing_widget.get("1.0", "end-1c")))
        editing_widget.bind("<Escape>", lambda e: cancel_inline_edit())

def finish_inline_edit_keyword(item_id=None, column_index=None, new_value=None):
    """Befejezi a kulcsszó helyben szerkesztését és frissíti az adatokat."""
    global editing_widget, keyword_prefix 

    if not editing_widget: return

    try:
        if item_id is None or new_value is None:
            return 

        old_values = list(shortcut_listbox.item(item_id, 'values'))
        old_key = old_values[0]

        # Kulcsszó előtag kényszerítése
        if not new_value.startswith(keyword_prefix):
            new_value = keyword_prefix + new_value

        if not new_value.strip():
            messagebox.showwarning("Érvénytelen kulcsszó", "A kulcsszó nem lehet üres.", parent=settings_window_ref)
            new_value = old_values[0]
        elif new_value != old_key and new_value in shortcuts:
            messagebox.showwarning("Duplikált kulcsszó", f"A '{new_value}' kulcsszó már létezik.", parent=settings_window_ref)
            new_value = old_values[0]
        
        if new_value != old_key: 
            text_value = shortcuts.get(old_key, "") 
            del shortcuts[old_key]
            shortcuts[new_value] = text_value
            old_values[0] = new_value 
            save_shortcuts()

        shortcut_listbox.item(item_id, values=tuple(old_values)) 

    finally:
        if editing_widget:
            editing_widget.destroy()
            editing_widget = None
            if search_entry_var: 
                update_shortcut_list(search_entry_var.get())


def finish_inline_edit(item_id=None, column_index=None, new_value=None):
    """Befejezi a helyben szerkesztést és frissíti az adatokat."""
    global editing_widget
    if not editing_widget: return

    try:
        if item_id is None or new_value is None:
            return 

        old_values = list(shortcut_listbox.item(item_id, 'values'))
        old_key = old_values[0]

        if column_index == 1: 
            shortcuts[old_key] = new_value
            display_value = new_value.split('\n')[0]
            if '\n' in new_value:
                display_value += " [...]"
            old_values[1] = display_value

        shortcut_listbox.item(item_id, values=tuple(old_values))
        save_shortcuts()

    finally:
        if editing_widget:
            editing_widget.destroy()
            editing_widget = None
            if search_entry_var: 
                update_shortcut_list(search_entry_var.get())


def cancel_inline_edit():
    """Mégsem funkció a helyben szerkesztésnél."""
    global editing_widget
    if editing_widget:
        editing_widget.destroy()
        editing_widget = None
        if search_entry_var: 
            update_shortcut_list(search_entry_var.get())


def open_settings_window():
    """Megnyitja a beállítások ablakot."""
    global settings_window_ref, shortcut_listbox, search_entry_var, prefix_entry_var, keyword_prefix

    if settings_window_ref and settings_window_ref.winfo_exists():
        settings_window_ref.focus_force()
        return
    
    settings_window_ref = tk.Toplevel(root) 
    settings_window_ref.title(f"{APP_NAME} Beállítások") 
    settings_window_ref.geometry("600x500") 
    settings_window_ref.protocol("WM_DELETE_WINDOW", lambda: settings_window_ref.destroy())
    
    if os.path.exists(ICON_FILE):
        try:
            settings_window_ref.iconbitmap(ICON_FILE) 
        except Exception as e:
            print(f"Hiba az ablak ikon beállításakor (lehet, hogy nem .ico): {e}")

    frame = ttk.Frame(settings_window_ref, padding="10")
    frame.pack(fill='both', expand=True)

    # --- Keresőmező ---
    search_frame = ttk.Frame(frame)
    search_frame.pack(fill='x', pady=(0, 10))

    ttk.Label(search_frame, text="Keresés:").pack(side='left', padx=(0, 5))
    search_entry_var = tk.StringVar() 
    search_entry_var.trace_add("write", lambda name, index, mode: update_shortcut_list(search_entry_var.get())) 
    
    search_entry = ttk.Entry(search_frame, textvariable=search_entry_var)
    search_entry.pack(side='left', fill='x', expand=True)
    # --- Keresőmező vége ---

    # --- Kulcsszó előtag beállítása ---
    prefix_frame = ttk.Frame(frame)
    prefix_frame.pack(fill='x', pady=(5, 10))

    ttk.Label(prefix_frame, text="Kulcsszó előtag:").pack(side='left', padx=(0, 5))
    prefix_entry_var = tk.StringVar(value=keyword_prefix) 
    
    prefix_entry = ttk.Entry(prefix_frame, textvariable=prefix_entry_var, width=10)
    prefix_entry.pack(side='left', padx=(0, 5))
    ttk.Button(prefix_frame, text="Alkalmaz", command=lambda: update_keyword_prefix(prefix_entry_var.get())).pack(side='left')
    prefix_entry.bind("<Return>", lambda e: update_keyword_prefix(prefix_entry_var.get()))
    prefix_entry.bind("<FocusOut>", lambda e: update_keyword_prefix(prefix_entry_var.get()))

    # --- Figyelmeztetés a kulcsszó előtagról ---
    info_text = f"Minden kulcsszó automatikusan a fenti előtaggal ({keyword_prefix}) kezdődik."
    info_label = ttk.Label(frame, text=info_text, foreground="blue", font=("", 9, "italic"))
    info_label.pack(fill='x', pady=(0, 5), anchor='w')
    settings_window_ref.info_label = info_label # Referencia tárolása frissítéshez
    # --- Figyelmeztetés vége ---

    # Treeview (lista) a shortcutok megjelenítéséhez
    shortcut_listbox = ttk.Treeview(frame, columns=('Kulcsszó', 'Szöveg'), show='headings')
    shortcut_listbox.heading('Kulcsszó', text='Kulcsszó', anchor='w')
    shortcut_listbox.heading('Szöveg', text='Szöveg', anchor='w')
    shortcut_listbox.column('Kulcsszó', width=150, minwidth=100)
    shortcut_listbox.column('Szöveg', width=400, minwidth=200)
    
    shortcut_listbox.pack(side='top', fill='both', expand=True, pady=10)

    # Eseménykezelő dupla kattintásra az inline szerkesztéshez
    shortcut_listbox.bind("<Double-1>", start_inline_edit)

    # Scrollbar a listboxhoz
    scrollbar = ttk.Scrollbar(frame, orient="vertical", command=shortcut_listbox.yview)
    scrollbar.pack(side='right', fill='y')
    shortcut_listbox.config(yscrollcommand=scrollbar.set)

    # Gombok a műveletekhez
    button_frame = ttk.Frame(frame)
    button_frame.pack(side='bottom', pady=5)

    add_btn = ttk.Button(button_frame, text="Új hozzáadása", command=add_shortcut)
    add_btn.pack(side='left', padx=5)

    delete_btn = ttk.Button(button_frame, text="Törlés", command=delete_shortcut)
    delete_btn.pack(side='left', padx=5)

    save_btn = ttk.Button(button_frame, text="Mentés", command=save_shortcuts)
    save_btn.pack(side='left', padx=5)

    # Fontos javítás: Betöltjük az adatokat a listába a GUI megnyitásakor
    update_shortcut_list(search_entry_var.get())

# --- Súgó ablak logikája ---
def create_autocomplete_window():
    """Létrehozza a fókuszálatlan, átlátszó súgóablakot."""
    global autocomplete_window, autocomplete_listbox
    
    if autocomplete_window and autocomplete_window.winfo_exists():
        return 

    autocomplete_window = tk.Toplevel(root)
    autocomplete_window.title("") 
    autocomplete_window.overrideredirect(True) 
    autocomplete_window.attributes("-alpha", 0.95) 
    autocomplete_window.attributes("-topmost", True) 
    autocomplete_window.wm_attributes("-disabled", True) 

    try:
        screen_width = root.winfo_screenwidth()
        screen_height = root.winfo_screenheight()
    except Exception as e:
        print(f"{APP_NAME}: Hiba a képernyőméret lekérésében: {e}. Alapértelmezett értékek használata.")
        screen_width = 1920 
        screen_height = 1080

    window_width = 300 
    window_height = 150 
    
    x_pos = screen_width - window_width - 20 
    y_pos = screen_height - window_height - 20 

    autocomplete_window.geometry(f"{window_width}x{window_height}+{int(x_pos)}+{int(y_pos)}")

    # Súgó ablak Treeview oszlopok
    autocomplete_listbox = ttk.Treeview(autocomplete_window, columns=('Keyword', 'TextPreview'), show='headings')
    autocomplete_listbox.heading('Keyword', text='Kulcsszó', anchor='w')
    autocomplete_listbox.heading('TextPreview', text='Szöveg előnézet', anchor='w')
    autocomplete_listbox.column('Keyword', width=100, minwidth=100, stretch=tk.NO) # Fix szélesség
    autocomplete_listbox.column('TextPreview', width=200, minwidth=200) 
    autocomplete_listbox.pack(fill='both', expand=True)
    
    autocomplete_window.withdraw()

def update_autocomplete_list(current_text_buffer):
    """Frissíti a súgóablak listáját a releváns shortcutokkal."""
    global autocomplete_listbox, keyword_prefix 

    if not autocomplete_listbox:
        create_autocomplete_window()

    for i in autocomplete_listbox.get_children():
        autocomplete_listbox.delete(i)
    
    # A súgóablak csak akkor aktív, ha az aktuális prefix-szel kezdődik a buffer
    if not current_text_buffer.startswith(keyword_prefix): 
        hide_autocomplete_window()
        return

    # A keresendő rész most már a prefix utáni rész!
    search_term_for_autocomplete = current_text_buffer[len(keyword_prefix):].lower()

    found_matches = []
    for key, value in shortcuts.items(): 
        # Csak azokat a kulcsszavakat keressük, amik az AKTÍV prefix-szel kezdődnek
        if key.startswith(keyword_prefix):
            # Ha a kulcsszó fennmaradó része tartalmazza a gépelt szöveget
            if search_term_for_autocomplete in key[len(keyword_prefix):].lower():
                found_matches.append((key, value)) # Kulcsszó és teljes szöveg
            # VAGY ha a szöveg tartalmazza a gépelt szöveget (prefix utáni rész)
            elif search_term_for_autocomplete and search_term_for_autocomplete in value.lower():
                 found_matches.append((key, value)) # Kulcsszó és teljes szöveg

    max_display_items = 10
    # Rendezés a kulcsszavak alapján
    for key, value in sorted(found_matches, key=lambda x: x[0])[:max_display_items]: 
        display_text_preview = value.split('\n')[0]
        if '\n' in value:
            display_text_preview += " [...]"
        autocomplete_listbox.insert('', 'end', values=(key, display_text_preview))
    
    if found_matches:
        show_autocomplete_window()
    else:
        hide_autocomplete_window()


def show_autocomplete_window():
    """Megjeleníti a súgóablakot."""
    global autocomplete_window
    if autocomplete_window and not autocomplete_window.winfo_ismapped():
        autocomplete_window.deiconify() 


def hide_autocomplete_window():
    """Elrejti a súgóablakot."""
    global autocomplete_window
    if autocomplete_window and autocomplete_window.winfo_ismapped():
        autocomplete_window.withdraw() 


# --- Tálca ikon logika (pystray) ---
tray_icon = None

def setup_tray_icon():
    """Beállítja a tálca ikont és a menüjét."""
    global tray_icon

    try:
        image = Image.open(ICON_FILE)
    except FileNotFoundError:
        print(f"{APP_NAME}: {ICON_FILE} nem található. Generált alapértelmezett ikont.")
        image = Image.new('RGB', (64, 64), (255, 255, 255)) 

    menu = (
        item('Beállítások', open_settings_window),
        item('Kilépés', quit_application)
    )

    tray_icon = TrayIcon(APP_NAME, image, f'{APP_NAME} Alkalmazás', menu)
    tray_icon.run() 

def quit_application():
    """Leállítja az alkalmazást."""
    global app_running
    app_running = False 
    keyboard.unhook_all()
    
    if root.winfo_exists():
        root.quit()
        root.destroy()
    
    if tray_icon:
        tray_icon.stop()
    
    hide_autocomplete_window()

    print(f"{APP_NAME}: Alkalmazás leállítva.")
    os._exit(0) 

# --- Fő alkalmazás indítása ---
if __name__ == '__main__':
    root = tk.Tk()
    root.withdraw() 

    create_autocomplete_window() 

    load_shortcuts() # Most ez tölti be a prefixet is

    keyboard_thread = threading.Thread(target=lambda: keyboard.hook(on_key_event), daemon=True)
    keyboard_thread.start()

    tray_thread = threading.Thread(target=setup_tray_icon, daemon=True)
    tray_thread.start()

    root.mainloop()