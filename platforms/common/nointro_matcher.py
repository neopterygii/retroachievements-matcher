"""
No-Intro ROM matcher for RetroAchievements
Handles cartridge-based platforms using No-Intro ROM collections from Internet Archive
"""

import requests
import hashlib
import json
import os
import zipfile
import sys
import time
import re
from pathlib import Path
from typing import Dict, List, Tuple, Set, Optional
from datetime import datetime

current_dir = Path(__file__).parent
project_root = current_dir.parent.parent
sys.path.insert(0, str(project_root))

from platforms.common.downloader import IADownloader
from platforms.common.cache import CacheManager

try:
    import internetarchive as ia
    IA_AVAILABLE = True
except ImportError:
    IA_AVAILABLE = False


class NoIntroMatcher:
    """Matcher for No-Intro ROM collections using Internet Archive"""
    
    def __init__(self, api_key: str, api_user: str, platform_config: dict, cache_dir: str, download_dir: str, max_workers: int = 4):
        """Initialize NoIntro matcher with platform configuration"""
        self.api_key = api_key
        self.api_user = api_user
        self.platform_config = platform_config
        self.cache_dir = Path(cache_dir)
        self.download_dir = Path(download_dir)
        self.max_workers = max_workers
        
        self.ra_base_url = "https://retroachievements.org"
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'RA-NoIntro-Matcher/1.0'
        })
        
        self.console_id = platform_config['retroachievements_console_id']
        self.platform_name = platform_config['platform_name']
        self.nointro_archive = platform_config['nointro_archive']
        self.extract_dir = platform_config.get('nointro_extract_dir', f"nointro_{platform_config['platform_id']}_roms")
        self.supported_formats = platform_config.get('supported_formats', ['.zip'])
        
        self.cache_dir.mkdir(exist_ok=True)
        self.download_dir.mkdir(parents=True, exist_ok=True)
        
        self.hashes_cache_dir = self.cache_dir / "game_hashes"
        self.hashes_cache_dir.mkdir(exist_ok=True)
        
        self.cache_manager = CacheManager(str(self.cache_dir))
        self.downloader = IADownloader(str(self.cache_dir), max_workers=max_workers, convert_to_chd=False)
        
        self.rom_hashes = {}
        self.loaded_rom_db = False
        
        self.region_priority = {
            "World": 10, "USA": 9, "Europe": 8, "Japan": 7,
            "United Kingdom": 6, "Germany": 5, "France": 4,
            "Spain": 3, "Italy": 2, "Other": 1
        }
        
        print(f"NoIntroMatcher initialized for {self.platform_name} (Console ID: {self.console_id})")
        print(f"Archive: {self.nointro_archive}")
        print(f"Cache: {self.cache_dir}")
    
    def download_redump_dat(self, dat_filepath: str) -> bool:
        """Download/prepare No-Intro collection (equivalent to DAT for Redump)"""
        print(f"✅ {self.platform_name} uses No-Intro ROM collection from Internet Archive")
        print(f"   Archive: {self.nointro_archive}")
        print(f"   Console ID: {self.console_id}")
        print(f"   Collections: {', '.join(self.platform_config['ia_collections'])}")
        
        # Download and prepare the No-Intro collection
        success = self.download_nointro_collection()
        
        if success:
            # Create info file (equivalent to DAT)
            import json
            dat_path = Path(dat_filepath)
            dat_path.parent.mkdir(parents=True, exist_ok=True)
            
            info_data = {
                "platform": self.platform_name,
                "console_id": self.console_id,
                "nointro_archive": self.nointro_archive,
                "collections": self.platform_config['ia_collections'],
                "type": "nointro_collection",
                "downloaded": datetime.now().isoformat(),
                "note": "No-Intro ROM collection downloaded and extracted"
            }
            
            with open(dat_path, 'w') as f:
                json.dump(info_data, f, indent=2)
            
            print(f"   Created collection info: {dat_filepath}")
            
        return success
    
    def get_console_game_list(self, force_refresh: bool = False) -> List[Dict]:
        """Get list of games for this console from RetroAchievements API (only with achievements and hashes)"""
        cache_file = self.cache_dir / f"{self.platform_config['platform_id']}_games.json"
        
        if not force_refresh:
            cached_data = self.cache_manager.load_json_cache(cache_file)
            if cached_data:
                print(f"Loaded {len(cached_data)} games from cache")
                return cached_data
        
        print(f"Fetching game list for console {self.console_id} from RetroAchievements (only games with achievements, including hashes)...")
        
        url = f"{self.ra_base_url}/API/API_GetGameList.php"
        params = {
            'z': self.api_user,
            'y': self.api_key,
            'i': self.console_id,
            'f': 1,  # Only games with achievements
            'h': 1   # Include supported hashes
        }
        
        try:
            response = self.session.get(url, params=params, timeout=30)
            response.raise_for_status()
            
            games = response.json()
            if not isinstance(games, list):
                print(f"Error: Expected list of games, got {type(games)}")
                return []
            
            print(f"Retrieved {len(games)} games from RetroAchievements")
            
            # Cache the results
            self.cache_manager.save_json_cache(games, cache_file)
            
            return games
            
        except requests.exceptions.RequestException as e:
            print(f"Error fetching game list: {e}")
            return []
        except json.JSONDecodeError as e:
            print(f"Error parsing game list response: {e}")
            return []
    
    def get_game_hashes_from_game_data(self, game_data: Dict) -> Set[str]:
        """Extract supported hashes from game data if already available (from h=1 parameter)"""
        supported_hashes = set()
        
        # Check if game data contains supported hashes from the h=1 parameter
        # The h=1 parameter returns a simple list of hash strings in 'Hashes' field
        if 'Hashes' in game_data and isinstance(game_data['Hashes'], list):
            for hash_value in game_data['Hashes']:
                if isinstance(hash_value, str) and hash_value:
                    # Normalize to uppercase for consistency
                    supported_hashes.add(hash_value.upper())
        
        return supported_hashes
    
    def get_game_hashes(self, game_id: int, game_data: Dict = None, force_refresh: bool = False, delay: float = 1.0) -> Set[str]:
        """Get supported file hashes for a specific game with caching"""
        
        # Try to load from cache first
        if not force_refresh:
            cached_hashes = self.load_game_hashes(game_id)
            if cached_hashes:
                return cached_hashes
        
        # Check if game data already contains hashes (from h=1 parameter)
        if game_data:
            supported_hashes = self.get_game_hashes_from_game_data(game_data)
            if supported_hashes:
                # Cache the results
                if supported_hashes:
                    self.save_game_hashes(game_id, supported_hashes)
                
                return supported_hashes
        
        # Fallback to API call if no hashes in game data
        # Rate limiting for API calls
        time.sleep(delay)
        
        # Use the GetGameHashes API endpoint
        url = f"{self.ra_base_url}/API/API_GetGameHashes.php"
        params = {
            'z': self.api_user,
            'y': self.api_key,
            'i': game_id
        }
        
        try:
            response = self.session.get(url, params=params, timeout=30)
            response.raise_for_status()
            hash_data = response.json()
            
            # Extract supported game files with region info for selection
            supported_files = set()
            hash_to_filename = {}  # Map hash to filename for region selection
            
            if isinstance(hash_data, dict) and 'Results' in hash_data:
                for entry in hash_data['Results']:
                    if isinstance(entry, dict) and 'MD5' in entry:
                        md5_hash = entry['MD5'].upper()  # Normalize to uppercase
                        filename = entry.get('Name', '')
                        
                        # Only include NoIntro hashes (exclude patches, translations, etc.)
                        labels = entry.get('Labels', [])
                        if 'nointro' in labels:
                            supported_files.add(md5_hash)
                            hash_to_filename[md5_hash] = filename
            
            # Apply region selection if we have multiple hashes
            if len(supported_files) > 1 and hash_to_filename:
                # Get the game title for logging
                game_title = game_data.get('Title', f'Game {game_id}') if game_data else f'Game {game_id}'
                selected_hashes = self.select_best_region_hashes(supported_files, hash_to_filename, game_title)
                supported_files = selected_hashes
            
            # Cache the results
            if supported_files:
                self.save_game_hashes(game_id, supported_files)
            
            return supported_files
            
        except requests.exceptions.RequestException as e:
            print(f"Error fetching game hashes for game ID {game_id}: {e}")
            return set()
        except json.JSONDecodeError as e:
            print(f"Error parsing game hashes response for game ID {game_id}: {e}")
            return set()
    
    def is_cache_valid(self, cache_file: Path) -> bool:
        """Check if cache file exists (no automatic expiry, only refresh with force flag)"""
        return cache_file.exists()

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
    
    def save_match_results(self, matches: List[Tuple[str, str, str]], limit: int = None, completed: bool = True) -> None:
        """Save match results to cache"""
        cache_file = self.cache_dir / f"{self.platform_config['platform_id']}_matches.json"
        cache_data = {
            'timestamp': datetime.now().isoformat(),
            'limit': limit,
            'completed': completed,
            'matches': matches
        }
        
        try:
            with open(cache_file, 'w', encoding='utf-8') as f:
                json.dump(cache_data, f, indent=2, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            status = "complete" if completed else "partial"
            print(f"Cached {len(matches)} match results ({status})")
        except Exception as e:
            print(f"Error saving match cache: {e}")
    
    def load_match_results(self, limit: int = None) -> Optional[List[Tuple[str, str, str]]]:
        """Load match results from cache if valid for current parameters"""
        cache_file = self.cache_dir / f"{self.platform_config['platform_id']}_matches.json"
        
        if not self.is_cache_valid(cache_file):
            return None
        
        try:
            with open(cache_file, 'r', encoding='utf-8') as f:
                cache_data = json.load(f)
            
            cached_limit = cache_data.get('limit')
            cached_matches = cache_data.get('matches', [])
            completed = cache_data.get('completed', False)  # Default to False for old cache files
            
            # Only use cache if the previous run completed successfully
            if not completed:
                print(f"Found incomplete cached results ({len(cached_matches)} matches) - will refresh")
                return None
            
            # Check if cached results are valid for current limit
            if limit is None or cached_limit is None or cached_limit >= limit:
                # Cache is valid - return requested subset
                if limit is not None:
                    return cached_matches[:limit]
                else:
                    return cached_matches
            else:
                # Cache limit is smaller than requested - need fresh data
                return None
                
        except Exception as e:
            print(f"Error loading match cache: {e}")
            return None

    def find_matches_for_hash_set(self, ra_hashes: Set[str]) -> List[Tuple[str, Dict]]:
        """Find ROM matches for a set of RetroAchievements hashes"""
        if not self.loaded_rom_db:
            if not self.build_rom_hash_database():
                return []
        
        matches = []
        for ra_hash in ra_hashes:
            if ra_hash in self.rom_hashes:
                rom_data = self.rom_hashes[ra_hash]
                matches.append((ra_hash, rom_data))
        
        # Sort by region priority (highest first)
        matches.sort(key=lambda x: x[1]['priority'], reverse=True)
        return matches
    
    def download_nointro_collection(self, force_refresh: bool = False) -> bool:
        """Download the No-Intro ROM collection from Internet Archive"""
        extract_path = self.cache_dir / self.extract_dir
        
        # Check if already extracted and not forcing refresh
        if not force_refresh and extract_path.exists() and any(extract_path.iterdir()):
            print(f"No-Intro collection already extracted at: {extract_path}")
            return True
        
        # Download the archive
        collections = self.platform_config['ia_collections']
        if not collections:
            print("No Internet Archive collections specified for this platform")
            return False
        
        collection = collections[0]  # Use first collection
        print(f"Downloading No-Intro collection from Internet Archive: {collection}")
        print(f"Archive file: {self.nointro_archive}")
        
        try:
            # Use IADownloader to download the specific archive file
            files_to_download = [self.nointro_archive]
            success_dict = self.downloader.download_from_collections(
                files_to_download,
                [collection],
                use_threading=False  # Single large archive
            )
            
            if not success_dict or not any(success_dict.values()):
                print("Failed to download No-Intro archive")
                return False
            
            # Extract the archive
            archive_path = self.cache_dir / self.nointro_archive
            if not archive_path.exists():
                print(f"Archive file not found: {archive_path}")
                return False
            
            print(f"Extracting archive: {archive_path}")
            extract_path.mkdir(exist_ok=True)
            
            with zipfile.ZipFile(archive_path, 'r') as zip_file:
                zip_file.extractall(extract_path)
            
            print(f"Extracted to: {extract_path}")
            
            # Count extracted files
            rom_files = list(extract_path.rglob('*'))
            rom_files = [f for f in rom_files if f.is_file() and f.suffix.lower() in self.supported_formats]
            print(f"Extracted {len(rom_files)} ROM files")
            
            return len(rom_files) > 0
            
        except Exception as e:
            print(f"Error downloading/extracting No-Intro collection: {e}")
            return False

    def calculate_rom_hash(self, file_path: Path) -> Optional[str]:
        """Calculate MD5 hash of ROM file (handles ZIP extraction if needed)"""
        try:
            if file_path.suffix.lower() == '.zip':
                # Handle ZIP files - extract and hash the ROM inside
                import zipfile
                with zipfile.ZipFile(file_path, 'r') as zip_file:
                    files_in_zip = zip_file.namelist()
                    # Find the ROM file inside the ZIP
                    for file_in_zip in files_in_zip:
                        if any(file_in_zip.lower().endswith(ext) for ext in ['.ngc', '.ngp', '.nes', '.sfc', '.smc', '.gb', '.gbc', '.gba', '.n64', '.z64', '.v64', '.md', '.gen', '.sms', '.gg', '.a26', '.a78', '.pce', '.tg16']):
                            rom_data = zip_file.read(file_in_zip)
                            return hashlib.md5(rom_data).hexdigest().upper()
                    
                    # If no ROM file found, try the first file
                    if files_in_zip:
                        rom_data = zip_file.read(files_in_zip[0])
                        return hashlib.md5(rom_data).hexdigest().upper()
                    
                print(f"No ROM file found in ZIP: {file_path}")
                return None
            else:
                # Direct ROM file
                with open(file_path, 'rb') as f:
                    file_data = f.read()
                    return hashlib.md5(file_data).hexdigest().upper()
        except Exception as e:
            print(f"Error calculating hash for {file_path}: {e}")
            return None
    
    def extract_region_from_filename(self, filename: str) -> Dict[str, str]:
        """Extract region information from No-Intro filename format"""
        # No-Intro format: "Game Name (Region) [Other Info].ext"
        region_patterns = {
            r'\(World\)': 'World',
            r'\(USA\)': 'USA', 
            r'\(Europe\)': 'Europe',
            r'\(Japan\)': 'Japan',
            r'\(UK\)': 'United Kingdom',
            r'\(Germany\)': 'Germany',
            r'\(France\)': 'France',
            r'\(Spain\)': 'Spain',
            r'\(Italy\)': 'Italy',
        }
        
        for pattern, region in region_patterns.items():
            if re.search(pattern, filename, re.IGNORECASE):
                return {'region': region}
        
        return {'region': 'Other'}
    
    def select_best_region_hashes(self, hashes: Set[str], hash_to_filename: Dict[str, str], game_title: str) -> Set[str]:
        """Select the best region variant hashes from RetroAchievements supported files"""
        if len(hashes) <= 1:
            return hashes
        
        # Group hashes by region based on their filenames
        region_groups = {}
        
        for hash_val in hashes:
            filename = hash_to_filename.get(hash_val, '')
            if filename:
                region_info = self.extract_region_from_filename(filename)
                region = region_info.get('region', 'Other')
            else:
                region = 'Other'
            
            if region not in region_groups:
                region_groups[region] = []
            region_groups[region].append(hash_val)
        
        # Find the best region based on priority
        best_region = max(region_groups.keys(), key=lambda r: self.region_priority.get(r, 0))
        selected_hashes = set(region_groups[best_region])
        
        # Show selection info if we filtered anything
        if len(selected_hashes) < len(hashes):
            print(f"   RA Game '{game_title}' has {len(hashes)} supported hashes:")
            print(f"   Selected {len(selected_hashes)} files from {best_region} region")
            
            # Show skipped regions/files  
            skipped_hashes = hashes - selected_hashes
            skipped_regions = set()
            for hash_val in skipped_hashes:
                filename = hash_to_filename.get(hash_val, '')
                if filename:
                    region_info = self.extract_region_from_filename(filename)
                    skipped_regions.add(region_info.get('region', 'Other'))
            
            if skipped_regions:
                print(f"   Skipped regions: {', '.join(sorted(skipped_regions))}")
        
        return selected_hashes
    
    def build_rom_hash_database(self, force_refresh: bool = False) -> bool:
        """Build database of ROM hashes for matching"""
        cache_file = self.cache_dir / f"{self.platform_config['platform_id']}_rom_hashes.json"
        
        if not force_refresh and self.cache_manager.is_cache_valid(cache_file):
            cached_hashes = self.cache_manager.load_json_cache(cache_file)
            if cached_hashes:
                self.rom_hashes = cached_hashes
                print(f"Loaded {len(self.rom_hashes)} ROM hashes from cache")
                self.loaded_rom_db = True
                return True
        
        # Ensure No-Intro collection is downloaded
        if not self.download_nointro_collection(force_refresh):
            return False
        
        # Build hash database
        extract_path = self.cache_dir / self.extract_dir
        if not extract_path.exists():
            print("No-Intro collection not found")
            return False
        
        print("Building ROM hash database...")
        hash_db = {}
        
        # Process all ROM files
        rom_files = list(extract_path.rglob('*'))
        rom_files = [f for f in rom_files if f.is_file() and f.suffix.lower() in self.supported_formats]
        
        for i, rom_file in enumerate(rom_files, 1):
            if i % 100 == 0:
                print(f"Processing ROM {i}/{len(rom_files)}: {rom_file.name}")
            
            # Calculate hash
            rom_hash = self.calculate_rom_hash(rom_file)
            if not rom_hash:
                continue
            
            # Extract metadata
            region_info = self.extract_region_from_filename(rom_file.name)
            
            hash_db[rom_hash] = {
                'filename': rom_file.name,
                'region': region_info.get('region', 'Other'),
                'priority': self.region_priority.get(region_info.get('region', 'Other'), 0),
                'path': str(rom_file)
            }
        
        print(f"Built database with {len(hash_db)} ROM hashes")
        
        # Cache the database
        self.cache_manager.save_json_cache(hash_db, cache_file)
        self.rom_hashes = hash_db
        self.loaded_rom_db = True
        
        return len(hash_db) > 0
    
    def find_rom_matches(self, ra_game_title: str) -> List[Tuple[str, Dict]]:
        """Find ROM files that match a RetroAchievements game title"""
        if not self.loaded_rom_db:
            if not self.build_rom_hash_database():
                return []
        
        matches = []
        
        # Normalize the RA title for matching
        normalized_ra = self.normalize_title_for_matching(ra_game_title)
        
        for rom_hash, rom_data in self.rom_hashes.items():
            rom_filename = rom_data['filename']
            
            # Extract clean title from No-Intro filename
            clean_rom_title = self.extract_clean_title_from_nointro(rom_filename)
            normalized_rom = self.normalize_title_for_matching(clean_rom_title)
            
            # Check for match
            if self.titles_match(normalized_ra, normalized_rom):
                matches.append((rom_hash, rom_data))
        
        # Sort by region priority (highest first)
        matches.sort(key=lambda x: x[1]['priority'], reverse=True)
        
        return matches
    
    def normalize_title_for_matching(self, title: str) -> str:
        """Normalize title for fuzzy matching"""
        # Remove common punctuation and normalize spacing
        normalized = re.sub(r'[^\w\s]', ' ', title.lower())
        normalized = re.sub(r'\s+', ' ', normalized).strip()
        
        # Remove common words that differ between sources
        common_removals = ['the', 'a', 'an', 'and', '&']
        words = normalized.split()
        words = [w for w in words if w not in common_removals]
        
        return ' '.join(words)
    
    def extract_clean_title_from_nointro(self, filename: str) -> str:
        """Extract clean game title from No-Intro filename"""
        # Remove file extension
        title = Path(filename).stem
        
        # Remove region and other metadata in parentheses/brackets
        title = re.sub(r'\s*\([^)]*\)', '', title)
        title = re.sub(r'\s*\[[^\]]*\]', '', title)
        
        return title.strip()
    
    def titles_match(self, title1: str, title2: str) -> bool:
        """Check if two normalized titles match"""
        # Exact match
        if title1 == title2:
            return True
        
        # Check if one is contained in the other (for partial matches)
        if title1 in title2 or title2 in title1:
            return True
        
        # TODO: Add more sophisticated fuzzy matching if needed
        
        return False
    
    def find_all_matches(self, dat_file_path: str, collection_ids: List[str], limit: int = None, force_refresh: bool = False, delay: float = 2.0) -> List[Tuple[str, str, str]]:
        """Find all matches between RetroAchievements games and No-Intro ROMs using optimized hash matching"""
        
        # Try to load cached match results first
        if not force_refresh:
            cached_matches = self.load_match_results(limit)
            if cached_matches is not None:
                print(f"Loaded {len(cached_matches)} matches from cache")
                return cached_matches
        
        # Ensure ROM database is built
        if not self.build_rom_hash_database(force_refresh):
            print("Failed to build ROM hash database")
            return []
        
        # Get RetroAchievements games with hashes included (h=1 parameter)
        ra_games = self.get_console_game_list(force_refresh)
        if not ra_games:
            print("No RetroAchievements games found")
            return []
        
        # Apply limit if specified
        if limit:
            ra_games = ra_games[:limit]
            print(f"Limited to first {limit} RetroAchievements games for processing")
        
        all_matches = []
        total_games = len(ra_games)
        games_with_hashes = 0
        games_without_hashes = 0
        games_with_matches = 0
        games_with_multiple_matches = 0
        interrupted = False
        
        print(f"Processing {total_games} games with optimized hash-based matching...")
        print(f"Using hashes from initial API call (h=1 parameter)")
        
        for i, game_data in enumerate(ra_games, 1):
            game_title = game_data.get('Title', 'Unknown')
            game_id = game_data.get('ID')
            
            if not game_id:
                print(f"[{i:3d}/{total_games}] Skipping {game_title} - no game ID")
                continue
            
            print(f"[{i:3d}/{total_games}] Processing: {game_title}")
            
            try:
                # Extract supported hashes directly from game data (no API call needed)
                supported_hashes = self.get_game_hashes_from_game_data(game_data)
                
                if supported_hashes:
                    games_with_hashes += 1
                    
                    # Find ROM matches using hash matching  
                    hash_matches = self.find_matches_for_hash_set(supported_hashes)
                    
                    if hash_matches:
                        games_with_matches += 1
                        
                        # Check if we have multiple matches for region selection
                        if len(hash_matches) > 1:
                            games_with_multiple_matches += 1
                            print(f"   -> Found {len(hash_matches)} ROM matches - applying region selection")
                            
                            # Apply region selection using ROM filename analysis
                            # (since h=1 API doesn't provide filenames, we use ROM data)
                            hash_matches.sort(key=lambda x: x[1]['priority'], reverse=True)
                        
                        # Use the best match
                        best_hash, best_rom = hash_matches[0]
                        rom_filename = best_rom['filename']
                        
                        match_tuple = (game_title, game_title, rom_filename)
                        all_matches.append(match_tuple)
                        
                        print(f"   -> ✅ {rom_filename} ({best_rom['region']}) [Hash: {best_hash[:8]}...]")
                    else:
                        print(f"   -> ❌ Hash found but no ROM match (hash not in No-Intro collection)")
                else:
                    games_without_hashes += 1
                    print(f"   -> ❌ No RetroAchievements hashes found")
                    
            except KeyboardInterrupt:
                print(f"\n\nProcess interrupted by user at game {i}/{total_games}")
                print(f"Processed {i-1} games so far with {len(all_matches)} matches found.")
                interrupted = True
                # Save partial results as incomplete
                if all_matches:
                    self.save_match_results(all_matches, limit, completed=False)
                    print("Partial results cached as incomplete - will refresh on next run.")
                break
            except Exception as e:
                print(f"   -> ❌ Error processing game: {e}")
                continue
        
        # Output statistics
        print(f"\n=== OPTIMIZATION STATS ===")
        print(f"Games with supported hashes: {games_with_hashes}")
        print(f"Games without supported hashes: {games_without_hashes}")
        print(f"Games with ROM matches: {games_with_matches}")
        print(f"Games with multiple matches (region selected): {games_with_multiple_matches}")
        if games_with_hashes > 0:
            print(f"Match rate: {games_with_matches/games_with_hashes*100:.1f}% (of games with hashes)")
        
        print(f"\n=== MATCHING RESULTS ===")
        print(f"Total matches found: {len(all_matches)}")
        
        # Cache the match results for future runs (only if completed successfully)
        if all_matches and not interrupted:
            self.save_match_results(all_matches, limit, completed=True)
        
        return all_matches
    
    def download_files_with_ia(self, filenames: List[str], collection_ids: List[str] = None) -> bool:
        """Download specific ROM files from the No-Intro collection"""
        if not collection_ids:
            collection_ids = self.platform_config['ia_collections']
        
        if not self.loaded_rom_db:
            if not self.build_rom_hash_database():
                print("Failed to load ROM database for download")
                return False
        
        print(f"Downloading {len(filenames)} ROM files...")
        
        # Find the ROM files in our hash database
        files_to_copy = []
        for filename in filenames:
            # Find the ROM in our database
            found_rom = None
            for rom_hash, rom_data in self.rom_hashes.items():
                if rom_data['filename'] == filename:
                    found_rom = rom_data
                    break
            
            if found_rom:
                source_path = Path(found_rom['path'])
                dest_path = self.download_dir / filename
                
                if source_path.exists():
                    files_to_copy.append((source_path, dest_path))
                else:
                    print(f"Warning: ROM file not found: {source_path}")
            else:
                print(f"Warning: ROM not found in database: {filename}")
        
        # Copy files to download directory
        success_count = 0
        extract_to_subfolders = self.platform_config.get('extract_to_subfolders', False)
        
        for source_path, dest_path in files_to_copy:
            try:
                if extract_to_subfolders:
                    # Create a subfolder for each ROM (game name without extension)
                    game_name = dest_path.stem
                    game_folder = self.download_dir / game_name
                    
                    # Check if already downloaded and extracted
                    if game_folder.exists() and any(game_folder.iterdir()):
                        print(f"Skipped (already extracted): {game_name}/")
                        success_count += 1
                        continue
                    
                    game_folder.mkdir(parents=True, exist_ok=True)
                    final_dest_path = game_folder / dest_path.name
                else:
                    # Standard behavior: copy directly to download directory
                    dest_path.parent.mkdir(parents=True, exist_ok=True)
                    final_dest_path = dest_path
                    
                    # Check if file already exists
                    if final_dest_path.exists():
                        print(f"Skipped (already exists): {final_dest_path.name}")
                        success_count += 1
                        continue
                
                # Copy the file
                import shutil
                shutil.copy2(source_path, final_dest_path)
                
                # Extract zip files if using subfolder extraction
                # Note: ZIP files are extracted in-memory during hash calculation and 
                # then extracted to disk here for final use - this is intentional
                if extract_to_subfolders and final_dest_path.suffix.lower() == '.zip':
                    try:
                        import zipfile
                        with zipfile.ZipFile(final_dest_path, 'r') as zip_ref:
                            zip_ref.extractall(game_folder)
                        # Remove the zip file after extraction
                        final_dest_path.unlink()
                        print(f"Downloaded and extracted: {game_name}/ (extracted from zip)")
                    except Exception as e:
                        print(f"Downloaded: {game_name}/{final_dest_path.name} (extraction failed: {e})")
                elif extract_to_subfolders:
                    print(f"Downloaded: {game_name}/{final_dest_path.name}")
                else:
                    print(f"Downloaded: {final_dest_path.name}")
                success_count += 1
                
            except Exception as e:
                print(f"Error copying {source_path} -> {final_dest_path}: {e}")
        
        print(f"Successfully downloaded {success_count}/{len(files_to_copy)} files")
        return success_count > 0
    
    def clear_cache(self) -> bool:
        """Clear platform cache"""
        try:
            cache_files = [
                f"{self.platform_config['platform_id']}_games.json",
                f"{self.platform_config['platform_id']}_rom_hashes.json"
            ]
            
            cleared = 0
            for cache_file in cache_files:
                cache_path = self.cache_dir / cache_file
                if cache_path.exists():
                    cache_path.unlink()
                    cleared += 1
            
            # Also remove extracted ROM directory
            extract_path = self.cache_dir / self.extract_dir
            if extract_path.exists():
                import shutil
                shutil.rmtree(extract_path)
                cleared += 1
            
            print(f"Cleared {cleared} cache items for {self.platform_name}")
            return True
            
        except Exception as e:
            print(f"Error clearing cache: {e}")
            return False
