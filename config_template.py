"""
RetroAchievements Matcher Configuration Template
Copy this to config.py and fill in your credentials
"""

# STEP 1: Get your RetroAchievements API credentials
# Go to: https://retroachievements.org/controlpanel.php
# Copy your API key and username below

# RetroAchievements API Credentials
RA_API_KEY = "YOUR_API_KEY_HERE"    # Replace with your actual API key
RA_API_USER = "YOUR_USERNAME_HERE"   # Replace with your RA username

# STEP 2: (Optional) Customize global settings

# Global settings
DEFAULT_MAX_WORKERS = 4              # Number of parallel downloads

# Base download directory - platforms will be subdirectories under this path
BASE_DOWNLOAD_DIR = "./roms"  # Base path for ROM downloads

# No-Intro platform settings
NOINTRO_EXTRACT_TO_SUBFOLDERS = False  # Set to True to extract each ROM to its own subfolder

# API Rate Limiting
DEFAULT_API_DELAY = 2.0              # Seconds between RetroAchievements API calls (increase if you get 429 errors)
RETRY_DELAY_MULTIPLIER = 3           # Multiplier for retry delays when rate limited

# Debug settings
DEBUG_MODE = False                   # Enable debug output
VERBOSE_MATCHING = False             # Show detailed matching process

# Download behavior
AUTO_DOWNLOAD_DAT = True             # Auto-download DAT files if missing
SHOW_MATCH_PREVIEW = True            # Show preview of matches before download

# STEP 3: Save this file as 'config.py' (remove '_template' from filename)
# STEP 4: Run: ./ra_matcher.py ps2
