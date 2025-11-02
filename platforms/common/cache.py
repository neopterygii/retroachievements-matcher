"""
Common caching functionality for RetroAchievements matchers

Cache files are only refreshed when explicitly forced via force_refresh=True parameters.
No automatic expiry - cached data persists until manually refreshed.
"""

import json
import os
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Set, Any

class CacheManager:
    """Manages caching for RetroAchievements data with no automatic expiry"""
    
    def __init__(self, cache_dir: str):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(exist_ok=True)
    
    def is_cache_valid(self, cache_file: Path) -> bool:
        """Check if cache file exists (no automatic expiry, only refresh with force flag)"""
        return cache_file.exists()
    
    def save_json_cache(self, data: Any, cache_file: Path, flush_immediately: bool = False) -> None:
        """Save data to JSON cache file"""
        cache_data = {
            'timestamp': datetime.now().isoformat(),
            'data': data
        }
        
        try:
            with open(cache_file, 'w', encoding='utf-8') as f:
                json.dump(cache_data, f, indent=2, ensure_ascii=False)
                if flush_immediately:
                    f.flush()
                    os.fsync(f.fileno())
        except Exception as e:
            print(f"Error saving cache to {cache_file}: {e}")
    
    def load_json_cache(self, cache_file: Path) -> Any:
        """Load data from JSON cache file"""
        try:
            with open(cache_file, 'r', encoding='utf-8') as f:
                cache_data = json.load(f)
            return cache_data.get('data')
        except FileNotFoundError:
            # This is normal on first run - don't print error
            return None
        except Exception as e:
            print(f"Error loading cache from {cache_file}: {e}")
            return None
    
    def clear_cache(self, pattern: str = "*.json") -> None:
        """Clear cache files matching pattern"""
        for cache_file in self.cache_dir.glob(pattern):
            cache_file.unlink()
        print(f"Cleared cache files matching {pattern}")