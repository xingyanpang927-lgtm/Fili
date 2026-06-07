import os
import json
import shutil
import subprocess
import tempfile
import time
import re
import ollama
from contextlib import contextmanager

# ================= 1. Paths & config =================
print("🟢 Active: [Stage 1] Sorting Agent — AI vision")

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
RAW_DROP_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, "../../00_Raw_Drop"))
MATERIALS_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, "../../03_Materials"))
CONFIG_PATH = os.path.abspath(os.path.join(SCRIPT_DIR, "../../config.json"))

# ================= Slot system — read active slot from config.json =================
try:
    with open(CONFIG_PATH, 'r') as f:
        config = json.load(f)
    CURRENT_SLOT = config.get("active_slot", "Slot_A")
    PROJECT_NAME = config.get("slots", {}).get(CURRENT_SLOT, CURRENT_SLOT)
except Exception as e:
    print(f"⚠️ Could not read config.json, using default Slot_A: {e}")
    CURRENT_SLOT = "Slot_A"
    PROJECT_NAME = "Project"

print(f"🎯 Active slot: {CURRENT_SLOT}  →  project: {PROJECT_NAME}")
print("💡 To switch projects, change active_slot in the control panel.\n")

# Target category folder mapping
# SecondaryResearch and Unsorted are flat (no slot subfolder)
SLOTTED_FOLDERS = {
    "PrimaryResearch":   "01_PrimaryResearch",
    "Workshops":         "02_Workshops",
    "SecondaryResearch": "03_SecondaryResearch",
    "Process":           "04_Process",
}
FLAT_FOLDERS = {
    "Unsorted": "05_Unsorted",
}
TARGET_FOLDERS = {**SLOTTED_FOLDERS, **FLAT_FOLDERS}

# Auto-create required category folders (with slot subfolders)
if not os.path.exists(RAW_DROP_DIR):
    os.makedirs(RAW_DROP_DIR)
    print("🚨 00_Raw_Drop not found — created automatically.")
    print("👉 Drop your images into 00_Raw_Drop, then re-run this script.")
    exit()

for folder_name in SLOTTED_FOLDERS.values():
    os.makedirs(os.path.join(MATERIALS_DIR, folder_name, CURRENT_SLOT), exist_ok=True)
for folder_name in FLAT_FOLDERS.values():
    os.makedirs(os.path.join(MATERIALS_DIR, folder_name), exist_ok=True)

# ================= 2. Sorting prompt =================
SORTING_PROMPT = """
[Role]: You are a precise image sorting algorithm for a graphic design student's project archive.
[Task]: Categorize this image into EXACTLY ONE of the following four categories based solely on its visual appearance.

[Category Definitions]:

1. PrimaryResearch
   Visual signature: spider diagrams, mind maps, concept maps.
   Recognise by: circular or rectangular nodes connected by lines or arrows; branching tree structure; text labels at each node; non-linear layout of ideas on a page or whiteboard.
   This category is ONLY for mind maps and concept diagrams. Nothing else.

2. Workshops
   Visual signature: candid real-world photography.
   Recognise by: photos taken in physical spaces — people, hands, rooms, streets, objects on tables; natural or indoor lighting; the snapshot quality of a phone camera; physical activities, group work, or field visits being documented.
   If it looks like it was shot on an iPhone in the real world, it is Workshops.

3. SecondaryResearch
   Visual signature: downloaded or saved images from the internet.
   Recognise by: polished professional photography; product images on clean white backgrounds; existing brand or competitor UI screenshots; posters or artworks by other people; stock imagery; web pages saved as screenshots; any image that looks published or professionally produced rather than personally photographed.

4. Process
   Visual signature: the student's own design work in progress.
   Recognise by: design software interfaces on screen (Figma, InDesign, Illustrator, Blender, Rhino, Photoshop); hand-drawn sketches or wireframes on paper; physical models or prototypes being built; high-quality 3D renders of original designs; digital artworks mid-creation.

[Decision rules]:
- A screenshot of YOUR OWN design software = Process.
- A screenshot of SOMEONE ELSE'S product or website = SecondaryResearch.
- A photo taken in the real world = Workshops.
- A node-and-line diagram = PrimaryResearch.

[CRITICAL CONSTRAINTS]:
1. Output ONLY the exact category name. No explanation, no punctuation, no brackets.
2. Your output MUST be one of these four exact strings: PrimaryResearch, Workshops, SecondaryResearch, Process.
"""

# ── Canonical casing map — fixes .capitalize() mangling multi-word names ──
CATEGORY_MAP = {
    "primaryresearch":   "PrimaryResearch",
    "workshops":         "Workshops",
    "secondaryresearch": "SecondaryResearch",
    "process":           "Process",
}

# ================= Ollama Image Converter =================
_OLLAMA_NATIVE = {'.jpg', '.jpeg', '.png', '.webp'}

@contextmanager
def ollama_safe_image(img_path):
    """Yield an Ollama-compatible image path.

    llama3.2-vision natively decodes JPEG, PNG, WebP only.
    .heic / .dng / .psd / .gif → converted to a temp JPEG via sips (macOS built-in,
    zero extra dependencies). Temp file deleted on context exit regardless of exceptions.
    """
    ext = os.path.splitext(img_path)[1].lower()
    if ext in _OLLAMA_NATIVE:
        yield img_path
        return
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as tmp:
            tmp_path = tmp.name
        result = subprocess.run(
            ['sips', '-s', 'format', 'jpeg', img_path, '--out', tmp_path],
            capture_output=True, timeout=30
        )
        if result.returncode == 0 and os.path.getsize(tmp_path) > 0:
            yield tmp_path
        else:
            yield img_path
    except Exception:
        yield img_path
    finally:
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except Exception:
                pass

# ================= 3. Sorting brain =================
def get_macro_category(img_path):
    try:
        with ollama_safe_image(img_path) as img_ref:
            response = ollama.chat(
                model='llama3.2-vision',
                messages=[{'role': 'user', 'content': SORTING_PROMPT, 'images': [img_ref]}],
                options={
                    'temperature': 0.0,   # deterministic output
                    'num_predict': 15     # max one word
                }
            )
        res_text = response['message']['content'].strip()
        
        # Extract one of the four valid category words, map to canonical casing
        match = re.search(r'(PrimaryResearch|Workshops|SecondaryResearch|Process)', res_text, re.IGNORECASE)
        if match:
            return CATEGORY_MAP[match.group(1).lower()]
            
    except Exception as e:
        print(f"⚠️ AI sorting error: {e}")
        
    return "Unsorted"  # any error → fallback

# ================= 4. Sorting pipeline =================
def run_sorting_pipeline():
    valid_exts = ('.jpg', '.jpeg', '.png', '.webp', '.heic', '.dng', '.psd', '.gif',
                  '.JPG', '.JPEG', '.PNG', '.WEBP', '.HEIC', '.DNG', '.PSD', '.GIF')
    raw_images = [img for img in os.listdir(RAW_DROP_DIR) if img.endswith(valid_exts) and not img.startswith('.')]
    
    if not raw_images:
        print(f"📭 {RAW_DROP_DIR} is empty — no images to sort.")
        return

    print(f"\n🚀 Starting sort pipeline — found {len(raw_images)} image(s) to process...\n")
    
    success_count = 0
    for img_name in raw_images:
        source_path = os.path.join(RAW_DROP_DIR, img_name)
        
        # 1. Ask AI to classify
        category_key = get_macro_category(source_path)
        
        target_folder = TARGET_FOLDERS.get(category_key, "05_Unsorted")

        # 2. Rename with timestamp (avoids collisions)
        try:
            timestamp = time.strftime("%Y%m%d_%H%M%S", time.localtime(os.path.getctime(source_path)))
        except:
            timestamp = "Unknown"

        # e.g. Process_20260515_143022_original.png
        clean_name = img_name.replace(" ", "_")
        new_name = f"{category_key}_{timestamp}_{clean_name}"

        # Slot routing: PrimaryResearch / Workshops / Process → slot subfolder
        # SecondaryResearch / Unsorted → flat, no slot subfolder
        if category_key in SLOTTED_FOLDERS:
            target_path = os.path.join(MATERIALS_DIR, target_folder, CURRENT_SLOT, new_name)
        else:
            target_path = os.path.join(MATERIALS_DIR, target_folder, new_name)
        
        # 3. Move and rename (clears 00_Raw_Drop)
        shutil.move(source_path, target_path)
        
        status_icon = "⚠️" if target_folder == "05_Unsorted" else "✅"
        print(f"{status_icon} Sorted: {img_name}\n    └─ moved → {target_folder}/{new_name}")
        success_count += 1
        
    print(f"\n✨ Sorting complete! Processed {success_count} image(s).")
    print("👉 Next: click Generate Book in the control panel.")

if __name__ == "__main__":
    run_sorting_pipeline()