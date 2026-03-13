import json
import shutil
from datetime import datetime
from pathlib import Path
from PIL import Image
from pymediainfo import MediaInfo
import sys


# ─── Supported File Types ────────────────────────────────────────
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi"}
# ────────────────────────────────────────────────────────────────


def get_image_metadata(file: Path) -> dict:
    try:
        with Image.open(file) as img:
            return {
                "width"      : img.width,
                "height"     : img.height,
                "resolution" : f"{img.width}x{img.height}",
                "color_mode" : img.mode,
                "format"     : img.format,
            }
    except Exception as e:
        return {"error": str(e)}


def get_video_metadata(file: Path) -> dict:
    try:
        media_info = MediaInfo.parse(file)
        for track in media_info.tracks:
            if track.track_type == "Video":
                return {
                    "width"      : track.width,
                    "height"     : track.height,
                    "resolution" : f"{track.width}x{track.height}",
                    "fps"        : track.frame_rate,
                    "codec"      : track.codec_id,
                    "duration_s" : round(float(track.duration or 0) / 1000, 2),
                    "bitrate"    : track.bit_rate,
                }
        return {"error": "No video track found"}
    except Exception as e:
        return {"error": str(e)}


def build_metadata(file: Path, dest: Path) -> dict:
    stat       = file.stat()
    mod_dt     = datetime.fromtimestamp(stat.st_mtime)
    created_dt = datetime.fromtimestamp(stat.st_ctime)
    ext        = file.suffix.lower()

    meta = {
        "file_name"       : file.name,
        "file_path"       : str(dest.resolve()),
        "original_path"   : str(file.resolve()),
        "extension"       : ext,
        "file_type"       : ext.replace(".", "").upper(),
        "file_size_bytes" : stat.st_size,
        "file_size_kb"    : round(stat.st_size / 1024, 2),
        "file_size_mb"    : round(stat.st_size / (1024 * 1024), 4),
        "modified_date"   : mod_dt.strftime("%Y-%m-%d"),
        "modified_time"   : mod_dt.strftime("%H:%M:%S"),
        "modified_at"     : mod_dt.strftime("%Y-%m-%dT%H:%M:%S"),
        "created_at"      : created_dt.strftime("%Y-%m-%dT%H:%M:%S"),
        "indexed_at"      : datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
    }

    if ext in IMAGE_EXTENSIONS:
        meta["media_type"]     = "image"
        meta["image_metadata"] = get_image_metadata(file)
    elif ext in VIDEO_EXTENSIONS:
        meta["media_type"]     = "video"
        meta["video_metadata"] = get_video_metadata(file)
    else:
        meta["media_type"] = "other"

    return meta


def save_json_for_file(meta: dict, media_file: Path):
    """
    Save JSON with EXACT same filename as the media file.
    e.g.  _SPI4494.jpg  →  _SPI4494.json
    """
    json_path = media_file.parent / f"{media_file.stem}.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=4, ensure_ascii=False)
    return json_path


def sort_and_group_files_by_month(root_folder, dry_run=True):
    root = Path(root_folder)

    if not root.exists():
        print(f"[ERROR] Folder not found: {root}")
        return

    # Collect only supported files — skip any .json files
    supported = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS
    all_files = [
        f for f in root.rglob("*")
        if f.is_file() and f.suffix.lower() in supported
    ]

    if not all_files:
        print("[WARN] No supported files found (JPG, PNG, WEBP, MP4, MOV, AVI).")
        return

    # Group files by modified month
    grouped = {}
    for file in all_files:
        mod_month = datetime.fromtimestamp(file.stat().st_mtime).strftime("%Y-%m")
        grouped.setdefault(mod_month, []).append(file)

    print(f"\nRoot folder : {root}")
    print(f"Total files : {len(all_files)}")
    print(f"Month groups: {len(grouped)}\n")
    print("-" * 75)

    moved_count   = 0
    json_count    = 0
    skipped_count = 0

    for month in sorted(grouped.keys()):
        files        = sorted(grouped[month], key=lambda f: f.stat().st_mtime)
        month_folder = root / month

        print(f"\n{month}/  ({len(files)} file(s))")

        for file in files:
            mod_time = datetime.fromtimestamp(file.stat().st_mtime)
            size_kb  = round(file.stat().st_size / 1024, 2)
            ext      = file.suffix.lower()
            icon     = "[IMG]" if ext in IMAGE_EXTENSIONS else "[VID]"
            dest     = month_folder / file.name

            # Handle duplicate filenames
            final_dest = dest
            if not dry_run and final_dest.exists():
                counter = 1
                while final_dest.exists():
                    final_dest = month_folder / f"{file.stem}_{counter}{file.suffix}"
                    counter += 1

            # Expected JSON filename
            json_name = f"{final_dest.stem}.json"

            print(f"\n   {icon}  Media : {file.name}")
            print(f"        JSON  : {json_name}")
            print(f"        Size  : {size_kb} KB")
            print(f"        Date  : {mod_time.strftime('%Y-%m-%d %H:%M:%S')}")
            print(f"        To    : {month}/")

            if not dry_run:
                # Build metadata BEFORE moving
                meta = build_metadata(file, final_dest)

                # Move media file
                month_folder.mkdir(parents=True, exist_ok=True)
                shutil.move(str(file), str(final_dest))
                moved_count += 1

                # Save JSON with exact same filename next to media file
                json_path = save_json_for_file(meta, final_dest)
                json_count += 1

                print(f"        [OK] {final_dest.name}  +  {json_path.name}")
            else:
                skipped_count += 1

    print("\n" + "-" * 75)

    if dry_run:
        print(f"\n[DRY RUN] {skipped_count} file(s) previewed, nothing moved.")
        print("   Run with --apply to move files and generate individual JSON files.\n")
    else:
        print(f"\n[OK] {moved_count} media file(s) moved!")
        print(f"[OK] {json_count} individual JSON file(s) created!")
        print(f"   Each JSON is named exactly after its media file.\n")

        # Remove empty leftover folders
        for folder in sorted(root.rglob("*"), reverse=True):
            if folder.is_dir():
                try:
                    folder.rmdir()
                    print(f"   [CLEAN] Removed empty folder: {folder.name}")
                except OSError:
                    pass
        print()


# ─── Run ────────────────────────────────────────────────────────
if len(sys.argv) < 2:
    print("Usage:")
    print('  python sort_files.py "D:\\sample_data"          <- preview')
    print('  python sort_files.py "D:\\sample_data" --apply  <- sort + generate JSON')
    sys.exit(1)

folder = sys.argv[1]
apply  = "--apply" in sys.argv

sort_and_group_files_by_month(folder, dry_run=not apply)
