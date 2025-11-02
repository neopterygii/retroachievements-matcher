"""
Nintendo DS platform configuration for RetroAchievements matcher.
Uses No-Intro ROM sets from Myrient (temporary workaround).
"""

from typing import Dict, Any

# Import shared No-Intro settings from main config
try:
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import BASE_DOWNLOAD_DIR, NOINTRO_EXTRACT_TO_SUBFOLDERS
except ImportError:
    # Fallback if config doesn't exist
    BASE_DOWNLOAD_DIR = "./roms"
    NOINTRO_EXTRACT_TO_SUBFOLDERS = False

# Platform identification
PLATFORM_ID = "nds"  # RomM standard platform ID
PLATFORM_NAME = "Nintendo DS"
RETROACHIEVEMENTS_CONSOLE_ID = 18
ROMM_PLATFORM_FOLDER = "nds"  # RomM standard folder name

# Download and storage paths (ROMM structure)
DEFAULT_DOWNLOAD_DIR = f"{BASE_DOWNLOAD_DIR}/{ROMM_PLATFORM_FOLDER}"
CACHE_SUBDIR = "cache"

# NoIntro platforms don't use traditional DAT files, but create a placeholder
DEFAULT_DAT_FILENAME = "nds_nointro_info.json"

# Internet Archive collections (empty since we use Myrient)
IA_COLLECTIONS = []

# No-Intro specific settings - using Myrient as source
NOINTRO_ARCHIVE = "Nintendo%20-%20Nintendo%20DS%20(Decrypted).zip"  # Not actually used for Myrient
NOINTRO_EXTRACT_DIR = "nointro_nds_roms"

# Myrient-specific settings (temporary)
MYRIENT_BASE_URL = "https://myrient.erista.me/files/No-Intro/Nintendo%20-%20Nintendo%20DS%20(Decrypted)/"

# File format preferences
SUPPORTED_FORMATS = [".nds", ".zip"]
CONVERT_TO_CHD = False  # NoIntro platforms don't use CHD

# Subfolder extraction (uses shared No-Intro setting from config.py)
EXTRACT_TO_SUBFOLDERS = NOINTRO_EXTRACT_TO_SUBFOLDERS

# ROM validation settings
ROM_CONFIG = {
    'hash_algorithm': 'md5',
    'zip_support': True,
    'allow_duplicates': False,
    'verify_integrity': True
}

# Platform configuration dict for the matcher
CONFIG: Dict[str, Any] = {
    'platform_id': PLATFORM_ID,
    'platform_name': PLATFORM_NAME,
    'retroachievements_console_id': RETROACHIEVEMENTS_CONSOLE_ID,
    'default_download_dir': DEFAULT_DOWNLOAD_DIR,
    'cache_subdir': CACHE_SUBDIR,
    'default_dat_filename': DEFAULT_DAT_FILENAME,
    'ia_collections': IA_COLLECTIONS,
    'nointro_archive': NOINTRO_ARCHIVE,
    'nointro_extract_dir': NOINTRO_EXTRACT_DIR,
    'myrient_base_url': MYRIENT_BASE_URL,
    'supported_formats': SUPPORTED_FORMATS,
    'convert_to_chd': CONVERT_TO_CHD,
    'extract_to_subfolders': EXTRACT_TO_SUBFOLDERS,
    'rom_config': ROM_CONFIG,
}
