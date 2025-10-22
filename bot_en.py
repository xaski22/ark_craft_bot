import pydirectinput
import time
import pygetwindow as gw
import logging
import sys
import os
import tkinter as tk
import threading
import configparser
from tkinter import ttk, font, messagebox
from logging.handlers import RotatingFileHandler
from pynput import keyboard, mouse

# --- SETTINGS ---
if getattr(sys, "frozen", False):
    base_dir = os.path.dirname(sys.executable)
else:
    base_dir = os.path.dirname(os.path.abspath(__file__))
config_path = os.path.join(base_dir, 'config.ini')
log_file_path = os.path.join(base_dir, 'automation.log')

# Disable pydirectinput fail-safe
pydirectinput.FAILSAFE = False

def get_default_config():
    default_config = configparser.ConfigParser()
    default_config['DEFAULT'] = {
        'game_process_name': 'ShooterGame.exe',
        'game_window_title': 'ARK: Survival Evolved',
        'craft_pause': '3',
        'enable_logging': 'false',
        'cloud_wait_delay': '0.5'
    }
    default_config['hotkeys'] = {'start': 'f5', 'pause': 'f6', 'stop': 'f7'}
    default_config['features'] = {
        'enable_sparkpowder_craft': 'true',
        'enable_gunpowder_craft': 'true',
        'enable_ammo_craft': 'true',
        'enable_anti_kick': 'true',
        'enable_cloud_craft': 'false'
    }
    default_config['crafting_settings'] = {'sparkpowder_cycles': '3', 'gunpowder_cycles': '3', 'ammo_cycles': '3'}
    default_config['rotation_settings'] = {'pixels_for_chemistry': '500', 'pixels_for_ammo_station': '600', 'ammo_turn_multiplier': '1', 'turn_direction': '1'}
    default_config['coordinates'] = {'sparkpowder_engram': '(0, 0)', 'gunpowder_engram': '(0, 0)', 'bull_folder': '(0, 0)', 'ammo_engram': '(0, 0)', 'cloud_button': '(0, 0)'}
    return default_config

def load_config():
    """Loads the configuration, creating or restoring it if needed."""
    config = get_default_config()

    if not os.path.exists(config_path):
        logging.warning("config.ini not found. Creating default one.")
        with open(config_path, 'w', encoding='utf-8') as configfile:
            config.write(configfile)
    else:
        config.read(config_path, encoding='utf-8')
        needs_resave = False
        default_config = get_default_config()
        for key, value in default_config.items('DEFAULT'):
            if not config.has_option('DEFAULT', key):
                config.set('DEFAULT', key, value)
                needs_resave = True

        for section in default_config.sections():
            if not config.has_section(section):
                config.add_section(section)
                needs_resave = True
            for key, value in default_config.items(section):
                if not config.has_option(section, key):
                    config.set(section, key, value)
                    needs_resave = True
        if needs_resave:
            logging.warning("Incomplete config.ini found. Restoring missing fields.")
            with open(config_path, 'w', encoding='utf-8') as configfile:
                config.write(configfile)

    logging.info("Configuration loaded successfully.")
    return config

config = load_config()

if config.getboolean('DEFAULT', 'enable_logging', fallback=True):
    handler = RotatingFileHandler(log_file_path, maxBytes=10*1024*1024, backupCount=5)
    formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    handler.setFormatter(formatter)
    logging.getLogger().addHandler(handler)
    logging.getLogger().setLevel(logging.INFO)
else:
    logging.getLogger().addHandler(logging.NullHandler())

logging.info("Starting the script...")

class GameController:
    def __init__(self, sleeper):
        self.config = config
        self.sleep = sleeper

    @property
    def game_process_name(self):
        return self.config.get("DEFAULT", "game_process_name")

    @property
    def game_window_title(self):
        return self.config.get("DEFAULT", "game_window_title")

    def is_game_window_active(self) -> bool:
        active_window = gw.getActiveWindow()
        return bool(active_window and self.game_window_title in active_window.title)

    def open_inventory(self):
        pydirectinput.press("f")
        self.sleep(1)

    def close_inventory(self):
        pydirectinput.press("esc")
        self.sleep(0.5)

class CameraController:
    def __init__(self, sleeper):
        self.sleep = sleeper

    def rotate_camera(self, pixels: int, direction: str = "right"):
        logging.info(f"Rotating camera by {pixels} pixels to the {direction}.")
        pixel_offset = pixels if direction.lower() == "right" else -pixels
        pydirectinput.move(pixel_offset, 0, relative=True)
        self.sleep(0.3)

    def anti_kick_move(self):
        """Performs a short forward-backward movement to prevent AFK kick."""
        logging.info("Performing anti-kick action...")
        pydirectinput.keyDown('w')
        self.sleep(0.05)
        pydirectinput.keyUp('w')
        self.sleep(0.1)
        pydirectinput.keyDown('s')
        self.sleep(0.05)
        pydirectinput.keyUp('s')
        self.sleep(0.2)
        pydirectinput.press('1')
        self.sleep(0.15)
        pydirectinput.press('2')

class ClickController:
    def __init__(self, sleeper):
        self.sleep = sleeper

    def click(self, x: int, y: int, double_click: bool = False):
        logging.info(f"Clicking at coordinates ({x}, {y})")
        pydirectinput.moveTo(x, y)
        pydirectinput.click(clicks=2 if double_click else 1)
        self.sleep(0.2)

class CraftingEngine:
    def __init__(self, click_controller: ClickController, sleeper):
        self.click_controller = click_controller
        self.sleep = sleeper

    def execute_craft_action(self, coords, action_key: str):
        self.click_controller.click(*coords)
        self.sleep(0.2)

        # Cloud Crafting Logic
        if config.getboolean("features", "enable_cloud_craft"):
            logging.info("Using cloud feature...")
            cloud_coords = tuple(map(int, config.get("coordinates", "cloud_button").strip("()").split(',')))
            cloud_delay = config.getfloat("DEFAULT", "cloud_wait_delay")

            self.click_controller.click(*cloud_coords)
            self.sleep(cloud_delay)
            self.click_controller.click(*coords)
            self.sleep(0.2)

        pydirectinput.press(action_key, presses=10)
        self.sleep(0.5)

class ChemistryCrafter:
    def __init__(self, crafting_engine, game_controller, camera_controller, sleeper, sparkpowder_coords, gunpowder_coords):
        self.crafting_engine = crafting_engine
        self.game_controller = game_controller
        self.camera_controller = camera_controller
        self.sleep = sleeper
        self.sparkpowder_coords = sparkpowder_coords
        self.gunpowder_coords = gunpowder_coords

    def craft_cycle(self, sparkpowder_enabled: bool, gunpowder_enabled: bool, sparkpowder_cycles: int, gunpowder_cycles: int, rotation_pixels: int, direction: str):
        total_stations = max(sparkpowder_cycles if sparkpowder_enabled else 0, gunpowder_cycles if gunpowder_enabled else 0)
        if total_stations == 0:
            return
        logging.info(f"Starting Chemistry Bench Phase for {total_stations} stations.")
        for i in range(total_stations):
            self.game_controller.open_inventory()
            if sparkpowder_enabled and i < sparkpowder_cycles:
                self.crafting_engine.execute_craft_action(self.sparkpowder_coords(), "a")
            if gunpowder_enabled and i < gunpowder_cycles:
                self.crafting_engine.execute_craft_action(self.gunpowder_coords(), "a")
            self.game_controller.close_inventory()
            if i < total_stations - 1:
                self.camera_controller.rotate_camera(rotation_pixels, direction)
            self.sleep(1)
        logging.info("Chemistry Bench Phase completed.")

class AmmoCrafter:
    def __init__(self, crafting_engine, game_controller, camera_controller, sleeper, ammo_coords, folder_coords):
        self.crafting_engine = crafting_engine
        self.game_controller = game_controller
        self.camera_controller = camera_controller
        self.sleep = sleeper
        self.ammo_coords = ammo_coords
        self.folder_coords = folder_coords

    def craft_cycle(self, cycles: int, rotation_pixels: int, direction: str):
        logging.info(f"Starting ammo crafting cycle ({cycles} iterations)")
        for i in range(cycles):
            self.game_controller.open_inventory()
            self.crafting_engine.click_controller.click(*self.folder_coords(), double_click=True)
            self.crafting_engine.execute_craft_action(self.ammo_coords(), "a")
            self.game_controller.close_inventory()
            if i < cycles - 1:
                self.camera_controller.rotate_camera(rotation_pixels, direction)
            self.sleep(0.6)

class AutomationBot:
    def __init__(self, config):
        self.config = config
        self.running = False
        self.paused = False
        self.terminated = False
        self.turn_counter = 0

        self.game_controller = GameController(self.smart_sleep)
        self.camera_controller = CameraController(self.smart_sleep)
        click_controller = ClickController(self.smart_sleep)
        crafting_engine = CraftingEngine(click_controller, self.smart_sleep)

        crafter_args = {"crafting_engine": crafting_engine, "game_controller": self.game_controller, "camera_controller": self.camera_controller, "sleeper": self.smart_sleep}

        self.chemistry_crafter = ChemistryCrafter(**crafter_args, sparkpowder_coords=lambda: self.get_coord("coordinates", "sparkpowder_engram"), gunpowder_coords=lambda: self.get_coord("coordinates", "gunpowder_engram"))
        self.ammo_crafter = AmmoCrafter(**crafter_args, ammo_coords=lambda: self.get_coord("coordinates", "ammo_engram"), folder_coords=lambda: self.get_coord("coordinates", "bull_folder"))

        self.hotkeys = dict(self.config.items("hotkeys"))
        self.root = None
        self.gui_vars = {}
        self.setup_hotkeys()

    def get_coord(self, section, key):
        return tuple(map(int, self.config.get(section, key).strip("()").split(',')))

    def save_config(self):
        try:
            for section, fields in self.gui_vars.items():
                for key, var in fields.items():
                    value = var.get()
                    if isinstance(var, tk.BooleanVar):
                        value = str(value).lower()
                    if "(Right)" in str(value) or "(Left)" in str(value):
                        value = value.split(" ")[0]
                    self.config.set(section, key, value)
            with open(config_path, 'w', encoding='utf-8') as f:
                self.config.write(f)
            messagebox.showinfo("Success", "Settings saved!")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to save settings:\n{e}")

    def capture_coord(self, coord_key):
        messagebox.showinfo("Waiting for click", f"Click on '{coord_key}'.")
        self.root.iconify()
        threading.Thread(target=self._run_listener, args=(coord_key,)).start()

    def _run_listener(self, coord_key):
        def on_click(x, y, button, pressed):
            if pressed and button == mouse.Button.left:
                self.root.after(0, self.handle_captured_coord, coord_key, x, y)
                return False
        with mouse.Listener(on_click=on_click) as listener:
            listener.join()

    def handle_captured_coord(self, key, x, y):
        self.gui_vars["coordinates"][key].set(f"({x}, {y})")
        self.root.deiconify()

    def smart_sleep(self, duration):
        """Smart sleep that monitors bot and game state."""
        end_time = time.perf_counter() + duration
        while time.perf_counter() < end_time:
            if self.terminated:
                sys.exit()
            while not self.game_controller.is_game_window_active():
                if self.terminated:
                    sys.exit()
                time.sleep(0.5)
            while self.paused:
                if self.terminated:
                    sys.exit()
                time.sleep(0.1)
            time.sleep(0.01)

    def check_status(self):
        if self.terminated:
            sys.exit()
        while not self.game_controller.is_game_window_active():
            self.smart_sleep(2)

    def execute_full_craft_sequence(self):
        self.check_status()
        enable_sparkpowder = self.config.getboolean("features", "enable_sparkpowder_craft")
        enable_gunpowder = self.config.getboolean("features", "enable_gunpowder_craft")
        enable_ammo = self.config.getboolean("features", "enable_ammo_craft")

        if not any([enable_sparkpowder, enable_gunpowder, enable_ammo]):
            self.smart_sleep(2)
            return

        sparkpowder_cycles = self.config.getint("crafting_settings", "sparkpowder_cycles")
        gunpowder_cycles = self.config.getint("crafting_settings", "gunpowder_cycles")
        ammo_cycles = self.config.getint("crafting_settings", "ammo_cycles")
        pixels_for_chemistry = self.config.getint("rotation_settings", "pixels_for_chemistry")
        pixels_for_ammo_station = self.config.getint("rotation_settings", "pixels_for_ammo_station")
        ammo_turn_multiplier = self.config.getfloat("rotation_settings", "ammo_turn_multiplier")

        direction_val = self.config.get("rotation_settings", "turn_direction")
        main_direction = "right" if direction_val == "1" else "left"
        reset_direction = "left" if main_direction == "right" else "right"

        total_turn_pixels = 0

        if enable_sparkpowder or enable_gunpowder:
            chem_bench_cycles = max(sparkpowder_cycles if enable_sparkpowder else 0, gunpowder_cycles if enable_gunpowder else 0)
            self.chemistry_crafter.craft_cycle(enable_sparkpowder, enable_gunpowder, sparkpowder_cycles, gunpowder_cycles, pixels_for_chemistry, main_direction)
            total_turn_pixels += (max(0, chem_bench_cycles - 1) * pixels_for_chemistry)
            self.check_status()

        if enable_ammo:
            if enable_gunpowder or enable_sparkpowder:
                logging.info("Repositioning camera for ammo crafting...")
                actual_pixels_for_ammo_station = int(pixels_for_ammo_station * ammo_turn_multiplier)
                self.camera_controller.rotate_camera(actual_pixels_for_ammo_station, main_direction)
                total_turn_pixels += actual_pixels_for_ammo_station

            self.ammo_crafter.craft_cycle(cycles=ammo_cycles, rotation_pixels=actual_pixels_for_ammo_station, direction=main_direction)
            ammo_turns = max(0, ammo_cycles - 1)
            total_turn_pixels += (ammo_turns * actual_pixels_for_ammo_station)
            self.check_status()

        if total_turn_pixels > 0:
            logging.info(f"Calculated reset pixels: {total_turn_pixels}. Returning to initial position...")
            self.camera_controller.rotate_camera(total_turn_pixels, reset_direction)

    def craft_loop(self):
        cycle_counter = 0
        while self.running and not self.terminated:
            self.check_status()
            cycle_counter += 1
            logging.info(f"Starting crafting cycle #{cycle_counter}.")
            self.execute_full_craft_sequence()
            logging.info(f"Cycle #{cycle_counter} completed.")
            if self.config.getboolean("features", "enable_anti_kick") and cycle_counter % 12 == 0:
                self.camera_controller.anti_kick_move()
                logging.info(f"Anti-kick performed on cycle {cycle_counter}.")
            logging.info("Waiting for next cycle...")
            self.smart_sleep(self.config.getint("DEFAULT", "craft_pause"))

    def create_gui(self):
        self.root = tk.Tk()
        self.root.title("ARK Crafting Bot by Xaski")
        self.root.geometry("400x600")

        notebook = ttk.Notebook(self.root)
        notebook.pack(expand=True, fill="both", padx=5, pady=5)

        control_frame = ttk.Frame(notebook, padding="5")
        notebook.add(control_frame, text="Control")
        control_frame.columnconfigure(0, weight=1)
        for i in range(3):
            control_frame.rowconfigure(i, weight=1)

        hotkeys = dict(config.items('hotkeys'))
        start_hotkey = hotkeys.get('start', '').upper()
        pause_hotkey = hotkeys.get('pause', '').upper()
        stop_hotkey = hotkeys.get('stop', '').upper()

        ttk.Button(control_frame, text=f"Start ({start_hotkey})", command=self.start_automation).grid(row=0, sticky="nsew", pady=5)
        ttk.Button(control_frame, text=f"Pause/Resume ({pause_hotkey})", command=self.toggle_pause).grid(row=1, sticky="nsew", pady=5)
        ttk.Button(control_frame, text=f"Stop ({stop_hotkey})", command=self.stop_bot).grid(row=2, sticky="nsew", pady=5)

        settings_frame = ttk.Frame(notebook, padding="5")
        notebook.add(settings_frame, text="Settings")
        settings_frame.columnconfigure(1, weight=1)

        self.gui_vars = {
            "DEFAULT": {"enable_logging": tk.BooleanVar(value=self.config.getboolean("DEFAULT", "enable_logging")), "cloud_wait_delay": tk.StringVar(value=self.config.get("DEFAULT", "cloud_wait_delay"))},
            "features": {"enable_sparkpowder_craft": tk.BooleanVar(value=self.config.getboolean("features", "enable_sparkpowder_craft")), "enable_gunpowder_craft": tk.BooleanVar(value=self.config.getboolean("features", "enable_gunpowder_craft")), "enable_ammo_craft": tk.BooleanVar(value=self.config.getboolean("features", "enable_ammo_craft")), "enable_anti_kick": tk.BooleanVar(value=self.config.getboolean("features", "enable_anti_kick")), "enable_cloud_craft": tk.BooleanVar(value=self.config.getboolean("features", "enable_cloud_craft"))},
            "crafting_settings": {"sparkpowder_cycles": tk.StringVar(value=self.config.get("crafting_settings", "sparkpowder_cycles")), "gunpowder_cycles": tk.StringVar(value=self.config.get("crafting_settings", "gunpowder_cycles")), "ammo_cycles": tk.StringVar(value=self.config.get("crafting_settings", "ammo_cycles"))},
            "rotation_settings": {"pixels_for_chemistry": tk.StringVar(value=self.config.get("rotation_settings", "pixels_for_chemistry")), "pixels_for_ammo_station": tk.StringVar(value=self.config.get("rotation_settings", "pixels_for_ammo_station")), "ammo_turn_multiplier": tk.StringVar(value=self.config.get("rotation_settings", "ammo_turn_multiplier")), "turn_direction": tk.StringVar(value=self.config.get("rotation_settings", "turn_direction"))},
            "coordinates": {"sparkpowder_engram": tk.StringVar(value=self.config.get("coordinates", "sparkpowder_engram")), "gunpowder_engram": tk.StringVar(value=self.config.get("coordinates", "gunpowder_engram")), "bull_folder": tk.StringVar(value=self.config.get("coordinates", "bull_folder")), "ammo_engram": tk.StringVar(value=self.config.get("coordinates", "ammo_engram")), 'cloud_button': tk.StringVar(value=self.config.get('coordinates', 'cloud_button'))}
        }

        def create_entry(parent, text, section, key):
            row = parent.grid_size()[1]  # auto next row
            ttk.Label(parent, text=text, anchor="e", width=28).grid(row=row, column=0, sticky="e", padx=5, pady=1)
            ttk.Entry(parent, textvariable=self.gui_vars[section][key], width=15).grid(row=row, column=1, sticky="w", pady=1)

        def create_combobox(parent, text, section, key, values):
            row = parent.grid_size()[1]
            ttk.Label(parent, text=text, anchor="e", width=28).grid(row=row, column=0, sticky="e", padx=5, pady=1)
            combo = ttk.Combobox(parent, textvariable=self.gui_vars[section][key], values=values, state="readonly", width=13)
            combo.grid(row=row, column=1, sticky="w", pady=1)

        general_frame = ttk.LabelFrame(settings_frame, text="General", padding=5)
        general_frame.grid(columnspan=2, sticky="ew", pady=5)
        ttk.Checkbutton(general_frame, text="Enable logging (requires restart)", variable=self.gui_vars["DEFAULT"]["enable_logging"]).grid(sticky="w", padx=5)

        features_frame = ttk.LabelFrame(settings_frame, text="Additional Options", padding=5)
        features_frame.grid(columnspan=2, sticky="ew", pady=5)
        ttk.Checkbutton(features_frame, text="Enable Anti-Kick + FOOD", variable=self.gui_vars["features"]["enable_anti_kick"]).pack(side="left", padx=10)
        ttk.Checkbutton(features_frame, text="Enable Cloud Craft", variable=self.gui_vars["features"]["enable_cloud_craft"]).pack(side="left", padx=10)

        craft_frame = ttk.LabelFrame(settings_frame, text="Recipes", padding=5)
        craft_frame.grid(columnspan=2, sticky="ew", pady=5)
        ttk.Checkbutton(craft_frame, text="Craft Sparkpowder", variable=self.gui_vars["features"]["enable_sparkpowder_craft"]).grid(row=0, column=0, sticky="w")
        ttk.Entry(craft_frame, textvariable=self.gui_vars["crafting_settings"]["sparkpowder_cycles"]).grid(row=0, column=1, sticky="ew")
        ttk.Checkbutton(craft_frame, text="Craft Gunpowder", variable=self.gui_vars["features"]["enable_gunpowder_craft"]).grid(row=1, column=0, sticky="w")
        ttk.Entry(craft_frame, textvariable=self.gui_vars["crafting_settings"]["gunpowder_cycles"]).grid(row=1, column=1, sticky="ew")
        ttk.Checkbutton(craft_frame, text="Craft Ammo", variable=self.gui_vars["features"]["enable_ammo_craft"]).grid(row=2, column=0, sticky="w")
        ttk.Entry(craft_frame, textvariable=self.gui_vars["crafting_settings"]["ammo_cycles"]).grid(row=2, column=1, sticky="ew")

        rot_frame = ttk.LabelFrame(settings_frame, text="Rotation", padding=5)
        rot_frame.grid(columnspan=2, sticky="ew", pady=5)
        create_entry(rot_frame, "Chemistry rotation (pixels):", "rotation_settings", "pixels_for_chemistry")
        create_entry(rot_frame, "Ammo station rotation (pixels):", "rotation_settings", "pixels_for_ammo_station")
        create_entry(rot_frame, "Ammo rotation multiplier:", "rotation_settings", "ammo_turn_multiplier")
        create_combobox(rot_frame, "Rotation direction:", "rotation_settings", "turn_direction", ["1 (Right)", "0 (Left)"])

        coords_frame = ttk.LabelFrame(settings_frame, text="Coordinates", padding=5)
        coords_frame.grid(columnspan=2, sticky="ew", pady=5)
        for i, (text, key) in enumerate([("Sparkpowder Engram:", "sparkpowder_engram"), ("Gunpowder Engram:", "gunpowder_engram"), ("Ammo Folder:", "bull_folder"), ("Ammo Engram:", "ammo_engram"), ("Cloud Button:", "cloud_button")]):
            ttk.Label(coords_frame, text=text).grid(row=i, column=0, sticky="w", pady=2)
            ttk.Label(coords_frame, textvariable=self.gui_vars["coordinates"][key]).grid(row=i, column=1, sticky="w", padx=5)
            ttk.Button(coords_frame, text="Set", command=lambda k=key: self.capture_coord(k)).grid(row=i, column=2, padx=5)

        ttk.Button(settings_frame, text="Save Settings", command=self.save_config).grid(columnspan=2, sticky="ew", pady=10)

        log_frame = ttk.Frame(notebook, padding="5")
        notebook.add(log_frame, text="Logs")
        log_frame.rowconfigure(0, weight=1)
        log_text = tk.Text(log_frame, state="disabled", wrap="word", height=10)
        log_text.grid(sticky="nsew")

        def update_logs():
            if self.root.winfo_exists():
                try:
                    with open(log_file_path, "r", encoding='utf-8') as f:
                        content = f.read()
                    log_text.config(state="normal")
                    log_text.delete(1.0, tk.END)
                    log_text.insert(tk.END, content)
                    log_text.see(tk.END)
                    log_text.config(state="disabled")
                except Exception:
                    pass
                self.root.after(2000, update_logs)

        update_logs()
        self.root.protocol("WM_DELETE_WINDOW", self.stop_bot)
        self.root.mainloop()

    def setup_hotkeys(self):
        def on_press(key):
            try:
                key_name = getattr(key, 'name', None)
                if key_name == self.hotkeys.get("start"):
                    self.start_automation()
                elif key_name == self.hotkeys.get("pause"):
                    self.toggle_pause()
                elif key_name == self.hotkeys.get("stop"):
                    self.stop_bot()
            except Exception:
                pass
        self.listener = keyboard.Listener(on_press=on_press)
        self.listener.start()

    def start_automation(self):
        if self.running:
            return
        self.running = True
        self.terminated = False
        self.craft_thread = threading.Thread(target=self.craft_loop, daemon=True)
        self.craft_thread.start()

    def toggle_pause(self):
        self.paused = not self.paused

    def stop_bot(self):
        self.running = False
        self.terminated = True
        if hasattr(self, 'listener') and self.listener:
            self.listener.stop()
        if self.root:
            try:
                self.root.destroy()
            except tk.TclError:
                pass
        sys.exit()

if __name__ == "__main__":
    bot = AutomationBot(config)
    bot.create_gui()
