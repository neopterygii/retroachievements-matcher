import requests
import xml.etree.ElementTree as ET
import re
import time
import os
import json
import zipfile
import sys
from pathlib import Path
from typing import Set, Dict, List, Tuple
from datetime import datetime

current_dir = Path(__file__).parent
project_root = current_dir.parent.parent
sys.path.insert(0, str(project_root))

from platforms.common.downloader import IADownloader

try:
    import internetarchive as ia
    IA_AVAILABLE = True
except ImportError:
    IA_AVAILABLE = False

class NoIntroDatMatcher:
    """
    Matcher for platforms that use No-Intro DAT files with filename-based matching.
    
    This hybrid approach combines:
    - DAT-based matching (like Redump) for efficiency
    - No-Intro collections as ROM sources
    - Filename matching for platforms with custom hashes (like Nintendo DS)
    
    Perfect for platforms where RetroAchievements uses custom hashes that don't
    match standard ROM file hashes.
    """
    
    def __init__(self, api_key: str, api_user: str, cache_dir: str = "ra_cache", 
                 download_dir: str = "/data/roms/ds", collection_id: str = "ni-roms", 
                 max_workers: int = 4, console_id: int = 18, nointro_dat_url: str = ""):
        self.ra_base_url = "https://retroachievements.org"
        self.api_key = api_key
        self.api_user = api_user
        self.collection_id = collection_id
        self.console_id = console_id  # RetroAchievements console ID
        self.nointro_dat_url = nointro_dat_url  # Platform-specific No-Intro DAT URL
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'RA-NoIntroDat-Matcher/1.0'
        })
        
        # Cache setup - reuse Redump's caching approach
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(exist_ok=True)
        
        # Create platform-specific cache filename based on console ID
        console_names = {
            18: "ds_games.json",     # Nintendo DS
            78: "dsi_games.json",    # Nintendo DSi (placeholder ID)
        }
        
        # Platform display names for console output
        self.console_display_names = {
            18: "Nintendo DS",
            78: "Nintendo DSi",
        }
        
        cache_filename = console_names.get(console_id, f"console_{console_id}_games.json")
        self.games_cache_file = self.cache_dir / cache_filename
        
        self.hashes_cache_dir = self.cache_dir / "game_hashes"
        self.hashes_cache_dir.mkdir(exist_ok=True)
        
        # Download setup - No CHD conversion for cartridge platforms
        self.download_dir = Path(download_dir)
        self.download_dir.mkdir(parents=True, exist_ok=True)
        self.downloader = IADownloader(download_dir, default_collection=collection_id, 
                                     max_workers=max_workers, convert_to_chd=False)
        print(f"Download directory: {self.download_dir}")
        print(f"Internet Archive collection: {self.collection_id}")
        print(f"CHD conversion: Disabled (cartridge platform)")
    
    def download_nointro_dat(self, output_path: str = "nointro.dat") -> bool:
        """Download DAT file from No-Intro source"""
        
        # Check if the file already exists
        if Path(output_path).exists():
            print(f"DAT file already exists: {output_path}")
            return True
        
        if not self.nointro_dat_url:
            print(f"No DAT URL configured for this platform")
            return False
        
        print(f"Downloading No-Intro DAT file...")
        
        try:
            response = self.session.get(self.nointro_dat_url, stream=True)
            response.raise_for_status()
            
            # Check if it's a ZIP file or direct DAT
            content_type = response.headers.get('content-type', '').lower()
            is_zip = 'zip' in content_type or self.nointro_dat_url.lower().endswith('.zip')
            
            if is_zip:
                # Handle ZIP file (similar to Redump approach)
                zip_path = output_path + ".zip"
                
                total_size = int(response.headers.get('content-length', 0))
                downloaded = 0
                
                # Download the ZIP file
                with open(zip_path, 'wb') as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
                            downloaded += len(chunk)
                            if total_size > 0:
                                percent = (downloaded / total_size) * 100
                                print(f"\rDownloading... {percent:.1f}% ({downloaded}/{total_size} bytes)", end='')
                
                print(f"\nDownload complete. Extracting ZIP file...")
                
                # Extract the ZIP file
                try:
                    with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                        file_list = zip_ref.namelist()
                        print(f"ZIP contains: {file_list}")
                        
                        # Find the .dat file
                        dat_files = [f for f in file_list if f.lower().endswith('.dat')]
                        
                        if not dat_files:
                            print("Error: No .dat file found in ZIP archive")
                            return False
                        
                        dat_filename = dat_files[0]
                        
                        # Extract the dat file
                        with zip_ref.open(dat_filename) as source, open(output_path, 'wb') as target:
                            target.write(source.read())
                        
                        print(f"Extracted: {dat_filename} -> {output_path}")
                    
                    # Clean up the ZIP file
                    os.remove(zip_path)
                    print(f"Cleaned up temporary ZIP file")
                    
                except zipfile.BadZipFile:
                    print("Error: Downloaded file is not a valid ZIP archive")
                    if os.path.exists(zip_path):
                        os.remove(zip_path)
                    return False
            else:
                # Direct DAT file download
                with open(output_path, 'wb') as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
                
                print(f"Downloaded DAT file directly to: {output_path}")
            
            return True
            
        except Exception as e:
            print(f"Error downloading DAT file: {e}")
            return False
    
    # Reuse Redump's proven caching methods
    def is_cache_valid(self, cache_file: Path) -> bool:
        """Check if cache file exists (no automatic expiry, only refresh with force flag)"""
        return cache_file.exists()
    
    def save_games_cache(self, games: List[Dict]) -> None:
        """Save games list to cache"""
        cache_data = {
            'timestamp': datetime.now().isoformat(),
            'games': games
        }
        with open(self.games_cache_file, 'w', encoding='utf-8') as f:
            json.dump(cache_data, f, indent=2, ensure_ascii=False)
        print(f"Saved {len(games)} games to cache")
    
    def load_games_cache(self) -> List[Dict]:
        """Load games list from cache"""
        try:
            with open(self.games_cache_file, 'r', encoding='utf-8') as f:
                cache_data = json.load(f)
            games = cache_data.get('games', [])
            print(f"Loaded {len(games)} games from cache")
            return games
        except Exception as e:
            print(f"Error loading games cache: {e}")
            return []
    
    def save_game_hashes(self, game_id: int, hashes: Set[str]) -> None:
        """Save game hashes to cache immediately"""
        cache_file = self.hashes_cache_dir / f"{game_id}.json"
        cache_data = {
            'timestamp': datetime.now().isoformat(),
            'game_id': game_id,
            'hashes': list(hashes)
        }
        
        try:
            with open(cache_file, 'w', encoding='utf-8') as f:
                json.dump(cache_data, f, indent=2, ensure_ascii=False)
                # Immediately flush to disk while file is still open
                f.flush()
                os.fsync(f.fileno())
        except Exception as e:
            print(f"Error saving hash cache for game {game_id}: {e}")
    
    def load_game_hashes(self, game_id: int) -> Set[str]:
        """Load game hashes from cache"""
        cache_file = self.hashes_cache_dir / f"{game_id}.json"
        
        if not self.is_cache_valid(cache_file):
            return set()
        
        try:
            with open(cache_file, 'r', encoding='utf-8') as f:
                cache_data = json.load(f)
            hashes = set(cache_data.get('hashes', []))
            return hashes
        except Exception as e:
            print(f"Error loading hashes cache for game {game_id}: {e}")
            return set()
    
    # Reuse Redump's RA API methods
    def get_console_game_list(self, force_refresh: bool = False) -> List[Dict]:
        """Fetch the list of games from RetroAchievements for this console with caching"""
        
        # Try to load from cache first
        if not force_refresh and self.is_cache_valid(self.games_cache_file):
            print(f"Loading console games from cache...")
            games = self.load_games_cache()
            if games:
                return games
        
        print(f"Fetching games with achievements for console ID {self.console_id} from RetroAchievements API...")
        
        # Use dynamic console ID - use 'i' parameter for system
        # Add 'f=1' parameter to filter for games with achievements only
        # Add 'h=1' parameter to also return supported hashes for games
        url = f"{self.ra_base_url}/API/API_GetGameList.php?z={self.api_user}&y={self.api_key}&i={self.console_id}&f=1&h=1"
        
        try:
            response = self.session.get(url)
            response.raise_for_status()
            
            # Debug: Print raw response
            print(f"API Response Status: {response.status_code}")
            
            # Try to parse JSON
            try:
                games = response.json()
            except json.JSONDecodeError as e:
                print(f"JSON decode error: {e}")
                print(f"Raw response content: {response.text[:500]}...")
                return []
            
            # Debug: Print structure of response
            print(f"Response type: {type(games)}")
            if isinstance(games, dict):
                print(f"Response keys: {list(games.keys())}")
                # If it's a dict, it might contain the actual game list
                if 'data' in games:
                    games = games['data']
                elif len(games) == 1:
                    # Sometimes the response is wrapped in a single key
                    games = list(games.values())[0]
            
            if isinstance(games, list) and len(games) > 0:
                print(f"First game structure: {games[0] if games else 'No games'}")
                if games and isinstance(games[0], dict):
                    print(f"First game keys: {list(games[0].keys())}")
                    # Check if hashes are included in the response
                    if 'Hashes' in games[0]:
                        print(f"Hashes included in game list response!")
                        print(f"First game hashes: {games[0]['Hashes']}")
            
            platform_name = self.console_display_names.get(self.console_id, f"Console {self.console_id}")
            print(f"Found {len(games) if isinstance(games, list) else 'unknown'} {platform_name} games with achievements on RetroAchievements")
            
            # Ensure we return a list
            if not isinstance(games, list):
                print(f"Warning: Expected list but got {type(games)}")
                return []
            
            # Save to cache
            if games:
                self.save_games_cache(games)
                
            return games
        except Exception as e:
            print(f"Error fetching game list: {e}")
            # Try to return cached data even if expired
            if self.games_cache_file.exists():
                print("API failed, attempting to use cached data...")
                return self.load_games_cache()
            return []
    
    def get_game_hashes(self, game_id: int, game_data: Dict = None, force_refresh: bool = False, delay: float = 1.0) -> Set[str]:
        """Get supported file hashes/names for a specific game with caching (reuse Redump approach)"""
        
        # Try to load from cache first
        if not force_refresh:
            cached_hashes = self.load_game_hashes(game_id)
            if cached_hashes:
                return cached_hashes
        
        # Rate limiting for API calls
        time.sleep(delay)
        
        # Use the correct API endpoint for game hashes
        url = f"{self.ra_base_url}/API/API_GetGameHashes.php?z={self.api_user}&y={self.api_key}&i={game_id}"
        
        try:
            response = self.session.get(url)
            response.raise_for_status()
            hash_data = response.json()
            
            # Extract supported game files
            supported_files = set()
            
            # The API_GetGameHashes response structure might be different
            if isinstance(hash_data, dict):
                # Look for hash data in various possible formats
                data = None
                
                if 'Results' in hash_data:
                    data = hash_data['Results']
                elif 'Hashes' in hash_data:
                    data = hash_data['Hashes']
                elif 'Data' in hash_data:
                    data = hash_data['Data']
                else:
                    # The response might directly contain hash entries
                    data = hash_data
                
                if isinstance(data, list):
                    for entry in data:
                        if isinstance(entry, dict):
                            # Look for filename in various possible keys
                            filename = None
                            for key in ['Name', 'Filename', 'File', 'ROM']:
                                if key in entry and entry[key]:
                                    filename = entry[key]
                                    break
                            
                            if filename:
                                # Strip file extensions
                                filename_clean = self.strip_extensions(filename)
                                supported_files.add(filename_clean)
                
                elif isinstance(data, dict):
                    # Hash data might be a dict with hash as key and info as value
                    for hash_key, hash_info in data.items():
                        if isinstance(hash_info, dict):
                            filename = None
                            for key in ['Name', 'Filename', 'File', 'ROM']:
                                if key in hash_info and hash_info[key]:
                                    filename = hash_info[key]
                                    break
                            
                            if filename:
                                filename_clean = self.strip_extensions(filename)
                                supported_files.add(filename_clean)
                        elif isinstance(hash_info, str):
                            # The hash_info might directly be the filename
                            filename_clean = self.strip_extensions(hash_info)
                            supported_files.add(filename_clean)
            
            elif isinstance(hash_data, list):
                # Response is directly a list of hash entries
                for entry in hash_data:
                    if isinstance(entry, dict):
                        filename = None
                        for key in ['Name', 'Filename', 'File', 'ROM']:
                            if key in entry and entry[key]:
                                filename = entry[key]
                                break
                        
                        if filename:
                            filename_clean = self.strip_extensions(filename)
                            supported_files.add(filename_clean)
            
            # Save to cache immediately after retrieval (even if empty)
            self.save_game_hashes(game_id, supported_files)
            
            return supported_files
            
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 429:
                print(f"   ⚠️  Rate limited for game {game_id}, waiting longer...")
                time.sleep(delay * 3)  # Wait 3x longer for rate limit
                # Try once more after rate limit
                try:
                    response = self.session.get(url)
                    response.raise_for_status()
                    # Process response (simplified for brevity - would repeat above logic)
                except requests.exceptions.HTTPError as retry_e:
                    if retry_e.response.status_code == 429:
                        print(f"   ❌ Still rate limited for game {game_id}, skipping...")
                        return set()
            else:
                print(f"Error fetching hashes for game {game_id}: {e}")
                return set()
        except Exception as e:
            print(f"Error fetching hashes for game {game_id}: {e}")
            return set()
    
    # Reuse and adapt Redump's extension stripping (but for DS extensions)
    def strip_extensions(self, filename: str) -> str:
        """Strip common DS/DSi file extensions"""
        extensions = ['.nds', '.zip', '.7z', '.rar', '.dsi']
        filename_lower = filename.lower()
        
        for ext in extensions:
            if filename_lower.endswith(ext):
                return filename[:-len(ext)]
        
        return filename
    
    # Reuse Redump's normalize_name method exactly
    def normalize_name(self, name: str) -> str:
        """Normalize game names for exact matching - just strip extensions and normalize whitespace"""
        # Remove file extensions first
        name = self.strip_extensions(name)
        # Only normalize whitespace, don't remove any content
        name = re.sub(r'\s+', ' ', name)
        # Convert to lowercase for case-insensitive matching
        return name.strip().lower()
    
    def parse_nointro_dat(self, dat_file_path: str) -> Dict[str, str]:
        """Parse No-Intro DAT file and extract game names (similar to parse_redump_dat)"""
        print(f"Parsing No-Intro DAT file: {dat_file_path}")
        
        nointro_games = {}
        
        try:
            tree = ET.parse(dat_file_path)
            root = tree.getroot()
            
            for game in root.findall('.//game'):
                name_elem = game.get('name')
                if name_elem:
                    original_name = name_elem
                    # Use the original name as the key for exact matching
                    normalized_name = self.normalize_name(name_elem)
                    nointro_games[normalized_name] = original_name
            
            print(f"Parsed {len(nointro_games)} games from No-Intro DAT")
            return nointro_games
            
        except Exception as e:
            print(f"Error parsing DAT file: {e}")
            return {}
    
    # Reuse Redump's region selection methods
    def get_region_priority(self, filename):
        """Return priority for region preference: lower number = higher priority"""
        name_upper = filename.upper()
        if '(USA' in name_upper or '(US,' in name_upper or '(NTSC-U' in name_upper or ' USA' in name_upper:
            return 1  # USA highest priority
        elif '(EUROPE' in name_upper or '(PAL' in name_upper or '(EU,' in name_upper or ' EUROPE' in name_upper:
            return 2  # Europe second
        elif '(JAPAN' in name_upper or '(JP,' in name_upper or '(NTSC-J' in name_upper or ' JAPAN' in name_upper:
            return 3  # Japan third
        elif '(WORLD' in name_upper or ' WORLD' in name_upper:
            return 4  # World fourth
        else:
            return 5  # Other regions last
    
    def select_best_region_hashes(self, hashes: Set[str], game_title: str) -> Set[str]:
        """Select the best region variant and return ALL discs for that region (adapted from Redump)"""
        if len(hashes) <= 1:
            return hashes
        
        # Group hashes by region and base game name (without disc info)
        region_groups = {}
        hash_list = list(hashes)
        
        for hash_name in hash_list:
            # Extract region info (look for patterns like "(USA)", "(Europe)", etc.)
            region = "Unknown"
            if "(USA)" in hash_name:
                region = "USA"
            elif "(Europe)" in hash_name:
                region = "Europe" 
            elif "(Japan)" in hash_name:
                region = "Japan"
            elif "(World)" in hash_name:
                region = "World"
            elif "(Asia)" in hash_name:
                region = "Asia"
            elif "(Australia)" in hash_name:
                region = "Australia"
            elif "(Korea)" in hash_name:
                region = "Korea"
            elif "(Brazil)" in hash_name:
                region = "Brazil"
            
            if region not in region_groups:
                region_groups[region] = []
            region_groups[region].append(hash_name)
        
        # Sort regions by priority
        region_priorities = {
            "USA": 100, "Europe": 90, "Japan": 80, "World": 70,
            "Australia": 60, "Korea": 50, "Asia": 40, "Brazil": 30, "Unknown": 10
        }
        
        best_region = max(region_groups.keys(), key=lambda r: region_priorities.get(r, 0))
        selected_hashes = set(region_groups[best_region])
        
        # Show selection info
        print(f"RA Game '{game_title}' has {len(hashes)} file hashes:")
        if len(selected_hashes) == 1:
            print(f"  Selected: {list(selected_hashes)[0]}")
        else:
            print(f"  Selected {len(selected_hashes)} files from {best_region} region:")
            for i, hash_name in enumerate(sorted(selected_hashes), 1):
                print(f"    {i}: {hash_name}")
        
        # Show skipped regions/files
        skipped_hashes = hashes - selected_hashes
        if skipped_hashes:
            skipped_count = len(skipped_hashes)
            if skipped_count <= 3:
                print(f"  Skipped: {', '.join(sorted(skipped_hashes))}")
            else:
                print(f"  Skipped: {', '.join(sorted(list(skipped_hashes)[:3]))}... ({skipped_count} total)")
        
        return selected_hashes
    
    # Reuse Redump's find_matches method exactly
    def find_matches(self, ra_files: Set[str], nointro_games: Dict[str, str]) -> List[Tuple[str, str]]:
        """Find exact matches between RA files and No-Intro games"""
        matches = []
        
        for ra_file in ra_files:
            # Normalize the RA filename for comparison
            normalized_ra = self.normalize_name(ra_file)
            
            # Look for exact match in no-intro games
            if normalized_ra in nointro_games:
                matches.append((ra_file, nointro_games[normalized_ra]))
                # Debug output for verification
                if "007" in ra_file:
                    print(f"DEBUG: Exact match found - RA: '{ra_file}' -> No-Intro: '{nointro_games[normalized_ra]}'")
            else:
                # Debug output for missing matches
                if "007" in ra_file:
                    print(f"DEBUG: No exact match found for RA: '{ra_file}' (normalized: '{normalized_ra}')")
        
        return matches
    
    def clear_cache(self):
        """Clear all cached data"""
        if self.games_cache_file.exists():
            self.games_cache_file.unlink()
            print("Cleared games cache")
        
        for cache_file in self.hashes_cache_dir.glob("*.json"):
            cache_file.unlink()
        print("Cleared all hash caches")
    
    def download_files_with_ia(self, filenames: List[str], collection_ids: List[str] = None, use_threading: bool = True) -> None:
        """Download files using the internetarchive Python module"""
        if not IA_AVAILABLE:
            print("Error: internetarchive module not installed. Install with: pip install internetarchive")
            return
        
        # Use provided collections or fall back to default
        if collection_ids is None or len(collection_ids) == 0:
            collection_ids = [self.collection_id]
        
        # Use multi-collection method if multiple collections, single method otherwise
        if len(collection_ids) == 1:
            return self.downloader.download_files(filenames, collection_ids[0], use_threading=use_threading)
        else:
            return self.downloader.download_from_collections(filenames, collection_ids, use_threading=use_threading)

    def run_matching(self, dat_file_path: str, output_file: str = None, delay: float = 1.0, 
                    force_refresh: bool = False, file_extension: str = "zip", 
                    download_files: bool = False, use_threading: bool = True, 
                    collection_ids: list = None):
        """Main function to run the matching process (adapted from Redump)"""
        
        # Configuration check
        print(f"🔧 Configuration Check:")
        print(f"   - Looking for: .{file_extension} files in IA collection")
        print(f"   - CHD conversion: ❌ Disabled (cartridge platform)")
        print(f"   - Final format: .{file_extension}")
        print(f"   - Download threads: {self.downloader.max_workers}")
        print()
        
        # Parse No-Intro DAT file
        nointro_games = self.parse_nointro_dat(dat_file_path)
        if not nointro_games:
            print("No games found in DAT file. Exiting.")
            return
        
        # Get games from RetroAchievements
        ra_games = self.get_console_game_list(force_refresh=force_refresh)
        if not ra_games:
            print("No games found on RetroAchievements. Exiting.")
            return
        
        all_matches = []
        all_ra_files = set()
        cache_hits = 0
        api_calls = 0
        games_with_hashes = 0
        games_without_hashes = 0
        
        print(f"\nFetching supported files for {len(ra_games)} games...")
        print("(Hash data is saved immediately after each game to prevent data loss)")
        
        for i, game in enumerate(ra_games):
            # Handle different possible key formats
            game_id = None
            game_title = None
            
            if isinstance(game, dict):
                # Try common key variations
                game_id = game.get('ID') or game.get('id') or game.get('GameID')
                game_title = game.get('Title') or game.get('title') or game.get('GameTitle') or game.get('Name')
            else:
                print(f"Unexpected game format: {type(game)} - {game}")
                continue
            
            if not game_id or not game_title:
                print(f"Missing ID or Title for game: {game}")
                continue
            
            # Check if we have cached data
            cached_hashes = self.load_game_hashes(game_id)
            if cached_hashes:
                cache_hits += 1
                status = "(cached)"
            else:
                api_calls += 1
                status = "(API)"
            
            print(f"Processing {i+1}/{len(ra_games)}: {game_title} {status}")
            
            try:
                # Get supported files for this game
                supported_files = self.get_game_hashes(game_id, game, force_refresh=force_refresh, delay=delay)
                all_ra_files.update(supported_files)
                
                # Track statistics
                if supported_files:
                    games_with_hashes += 1
                    
                    # Apply region preference to this game's hashes BEFORE matching
                    if len(supported_files) > 1:
                        # Multiple hashes for this RA game - apply region preference
                        selected_files = self.select_best_region_hashes(supported_files, game_title)
                    else:
                        selected_files = supported_files
                    
                    # Find matches for the selected hash(es)
                    matches = self.find_matches(selected_files, nointro_games)
                    for ra_file, nointro_name in matches:
                        all_matches.append((game_title, ra_file, nointro_name))
                else:
                    games_without_hashes += 1
                
            except KeyboardInterrupt:
                print(f"\n\nProcess interrupted by user at game {i+1}/{len(ra_games)}")
                print(f"Cache has been saved for {i} games processed so far.")
                print("You can resume by running the script again - cached games will be skipped.")
                break
            except Exception as e:
                print(f"Error processing game {game_title}: {e}")
                continue
            
            # Rate limiting only for API calls
            if not cached_hashes or force_refresh:
                time.sleep(delay)
        
        # Output results (reuse Redump's statistics display)
        print(f"\n=== CACHING STATS ===")
        print(f"Cache hits: {cache_hits}")
        print(f"API calls: {api_calls}")
        if cache_hits + api_calls > 0:
            print(f"Cache hit rate: {cache_hits/(cache_hits+api_calls)*100:.1f}%")
        
        print(f"\n=== HASH STATS ===")
        print(f"Games with supported files: {games_with_hashes}")
        print(f"Games without supported files: {games_without_hashes}")
        if games_with_hashes + games_without_hashes > 0:
            print(f"Games with hashes rate: {games_with_hashes/(games_with_hashes+games_without_hashes)*100:.1f}%")
        
        print(f"\n=== MATCHING RESULTS ===")
        print(f"Total RA supported files: {len(all_ra_files)}")
        print(f"Total matches found: {len(all_matches)}")
        if len(all_ra_files) > 0:
            print(f"Match rate: {len(all_matches)/len(all_ra_files)*100:.1f}%\n")
        
        # Sort matches by no-intro name for consistent output
        all_matches.sort(key=lambda x: x[2])  # Sort by no-intro name
        
        # Create list of files to download, removing any duplicate No-Intro entries
        unique_nointro_names = set()
        download_files_list = []
        
        # Process matches and remove duplicates
        for game_title, ra_file, nointro_name in all_matches:
            if nointro_name not in unique_nointro_names:
                unique_nointro_names.add(nointro_name)
                download_files_list.append(nointro_name)
        
        print(f"\n=== REGION SELECTION COMPLETE ===")
        print(f"Final unique No-Intro files to download: {len(download_files_list)}")
        if len(all_matches) > len(download_files_list):
            duplicates_removed = len(all_matches) - len(download_files_list)
            print(f"Removed {duplicates_removed} duplicate No-Intro entries")
        
        # Display results
        if download_files_list:
            print(f"Found {len(download_files_list)} unique files to download:")
            print("=" * 50)
            for entry in download_files_list[:10]:  # Show first 10 entries
                print(entry)
            if len(download_files_list) > 10:
                print(f"... and {len(download_files_list) - 10} more")
        
        # Write to file if specified
        if output_file:
            with open(output_file, 'w', encoding='utf-8') as f:
                # Write header comment
                f.write(f"# No-Intro DAT File List for Internet Archive\n")
                f.write(f"# Generated on {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write(f"# Total files: {len(download_files_list)}\n")
                f.write(f"# Source format: ZIP (from No-Intro collections)\n")
                f.write(f"# Output format: ZIP (original ROMs)\n")
                f.write(f"# Download directory: {self.download_dir}\n")
                f.write(f"# Use with --download flag to download these files\n\n")
                
                # Write each filename
                for filename in download_files_list:
                    f.write(filename + '\n')
            
            print(f"\nFile list written to: {output_file}")
            
            # Also create a summary file
            summary_file = output_file.replace('.txt', '_summary.txt')
            with open(summary_file, 'w', encoding='utf-8') as f:
                f.write("# RetroAchievements to No-Intro DAT Matching Summary\n")
                f.write(f"# Generated on {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
                f.write("RA Game Title | RA Supported File | No-Intro Name\n")
                f.write("-" * 80 + "\n")
                
                for game_title, ra_file, nointro_name in all_matches:
                    line = f"{game_title} | {ra_file} | {nointro_name}"
                    f.write(line + '\n')
            
            print(f"Detailed matching summary written to: {summary_file}")
        
        # Download files if requested
        if download_files and download_files_list:
            if IA_AVAILABLE:
                self.download_files_with_ia(download_files_list, collection_ids, use_threading=use_threading)
            else:
                print("\nTo download files, install internetarchive: pip install internetarchive")
                print("Then run again with --download flag")
