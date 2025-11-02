"""
Common download functionality using Internet Archive
"""

import time
import threading
import signal
import hashlib
import shutil
import subprocess
import zipfile
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import List, Set, Dict
import sys
import os

try:
    import internetarchive as ia
    IA_AVAILABLE = True
except ImportError:
    IA_AVAILABLE = False

try:
    from rich.console import Console
    from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn, TimeRemainingColumn
    from rich.table import Table
    from rich.live import Live
    from rich.panel import Panel
    from rich.text import Text
    from rich import print as rich_print
    RICH_AVAILABLE = True
except ImportError:
    RICH_AVAILABLE = False

class IADownloader:
    """Internet Archive downloader with retry logic and progress tracking"""
    
    def __init__(self, download_dir: str, delay: float = 0.5, default_collection: str = None, max_workers: int = 4, convert_to_chd: bool = True):
        self.download_dir = Path(download_dir)
        self.download_dir.mkdir(parents=True, exist_ok=True)
        self.delay = delay
        self.default_collection = default_collection
        self.max_workers = max_workers
        self.convert_to_chd = convert_to_chd
        self._stats_lock = threading.Lock()
        self._progress_lock = threading.Lock()
        self._completed_files = 0
        self._queued_files = 0  # Track files queued for CHD conversion
        self._current_downloads = {}
        self._start_time = None
        self._total_bytes_downloaded = 0
        self._shutdown_requested = False
        self._interrupt_handler_set = False
        self._interrupted = False  # Track if KeyboardInterrupt occurred
        
        # CHD conversion management
        self._conversion_queue = []
        self._conversion_lock = threading.Lock()
        self._active_conversions = 0
        self._max_conversions = 1  # Only allow one CHD conversion at a time to avoid resource conflicts
    
        # Rich console setup for better output formatting
        if RICH_AVAILABLE:
            self.console = Console()
        else:
            self.console = None
    
        # Check for chdman availability if conversion is enabled
        if self.convert_to_chd:
            self._check_chdman()
    
    def _check_chdman(self):
        """Check if chdman is available for CHD conversion"""
        try:
            # Try to run chdman help command
            result = subprocess.run(['chdman', 'help'], capture_output=True, text=True, timeout=10)
            # Check if chdman responded with help text (regardless of exit code)
            if 'MAME Compressed Hunks of Data' in result.stdout or 'Usage:' in result.stdout:
                print("✅ chdman found - CHD conversion enabled")
            else:
                print("⚠️  Warning: chdman found but not working properly. CHD conversion will be disabled.")
                print("   Files will be downloaded as ZIP and left for manual conversion.")
                self.convert_to_chd = False
        except (FileNotFoundError, subprocess.TimeoutExpired):
            print("⚠️  Warning: chdman not found in PATH. CHD conversion will be disabled.")
            print("   Install MAME tools or add chdman to your PATH to enable CHD conversion.")
            print("   Files will be downloaded as ZIP and left for manual conversion.")
            self.convert_to_chd = False
        except Exception as e:
            print(f"⚠️  Warning: Error checking chdman: {e}. CHD conversion will be disabled.")
            print("   Files will be downloaded as ZIP and left for manual conversion.")
            self.convert_to_chd = False

    def _get_timestamp(self):
        """Get current timestamp formatted for display"""
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def _setup_rich_display(self, total_files: int):
        """Set up Rich progress display with download and conversion tracking"""
        if not RICH_AVAILABLE:
            return
            
        self._progress = Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            TimeRemainingColumn(),
            console=self.console,
            expand=True
        )
        
        # Create overall download task
        self._download_task = self._progress.add_task(
            "[green]Downloads", total=total_files
        )
        
        # Create CHD conversion task if enabled
        if self.convert_to_chd:
            self._conversion_task = self._progress.add_task(
                "[blue]CHD Conversions", total=total_files
            )

    def _update_rich_progress(self, task_id: str, description: str = None, advance: int = None, completed: int = None):
        """Update Rich progress display"""
        if not RICH_AVAILABLE or not self._progress:
            return
            
        if task_id == "download":
            task = self._download_task
        elif task_id == "conversion":
            task = self._conversion_task
        else:
            return
            
        if description:
            self._progress.update(task, description=description)
        if advance:
            self._progress.advance(task, advance)
        if completed is not None:
            self._progress.update(task, completed=completed)

    def _setup_interrupt_handler(self):
        """Set up interrupt handler for graceful shutdown"""
        if not self._interrupt_handler_set:
            def signal_handler(signum, frame):
                print(f"\n⚠️  Interrupt received! Waiting for current downloads to complete...")
                print("   Press Ctrl+C again to force quit (may corrupt files)")
                self._shutdown_requested = True
                
                # Set up immediate shutdown on second interrupt
                def force_quit_handler(signum, frame):
                    print(f"\n❌ Force quit requested. Downloads may be incomplete.")
                    sys.exit(1)
                
                signal.signal(signal.SIGINT, force_quit_handler)
            
            signal.signal(signal.SIGINT, signal_handler)
            self._interrupt_handler_set = True

    def get_available_files_with_sizes(self, collection_id: str, file_extension: str = None) -> Dict[str, int]:
        """Get list of available files with their sizes in the collection"""
        if not IA_AVAILABLE:
            return {}
        
        try:
            print(f"Retrieving file list from collection: {collection_id}")
            item = ia.get_item(collection_id)
            
            available_files = {}
            
            for file in item.files:
                # Handle different file attribute formats
                if hasattr(file, 'name'):
                    file_name = file.name
                    file_size = getattr(file, 'size', 0)
                elif isinstance(file, dict) and 'name' in file:
                    file_name = file['name']
                    file_size = file.get('size', 0)
                else:
                    continue
                
                # Convert size to int if it's a string
                try:
                    file_size = int(file_size) if file_size else 0
                except (ValueError, TypeError):
                    file_size = 0
                
                # Filter by extension if specified
                if file_extension:
                    if file_name.lower().endswith(f'.{file_extension.lower()}'):
                        available_files[file_name] = file_size
                else:
                    available_files[file_name] = file_size
            
            print(f"Found {len(available_files)} files" + (f" with .{file_extension} extension" if file_extension else "") + f" in collection")
            return available_files
            
        except Exception as e:
            print(f"Error retrieving file list from collection '{collection_id}': {e}")
            return {}
    
    def get_available_files(self, collection_id: str, file_extension: str = None) -> Set[str]:
        """Get list of available files in the collection, optionally filtered by extension"""
        files_with_sizes = self.get_available_files_with_sizes(collection_id, file_extension)
        return set(files_with_sizes.keys())
    
    def _format_size(self, size_bytes: int) -> str:
        """Format file size in human readable format"""
        if size_bytes == 0:
            return "0 B"
        
        # Use binary units (1024) with proper binary names for accuracy
        size_names = ["B", "KiB", "MiB", "GiB", "TiB"]
        size = float(size_bytes)
        i = 0
        
        while size >= 1024.0 and i < len(size_names) - 1:
            size /= 1024.0
            i += 1
        
        return f"{size:.1f} {size_names[i]}"
    
    def _format_rate(self, bytes_per_second: float) -> str:
        """Format download rate in human readable format"""
        return f"{self._format_size(int(bytes_per_second))}/s"
    
    def _update_progress(self, total_files: int, thread_id: str = None, filename: str = None, 
                        file_size: int = 0, completed: bool = False, status: str = "downloading"):
        """Update progress tracking"""
        with self._progress_lock:
            if filename and not completed:
                # Starting a new download
                self._current_downloads[thread_id] = filename
                
            elif completed:
                # Completing a download
                if thread_id in self._current_downloads:
                    del self._current_downloads[thread_id]
                
                self._completed_files += 1
                
                # Only count actually downloaded bytes, not skipped files
                if status in ["successful", "queued"]:  # Count both completed and queued files
                    self._total_bytes_downloaded += file_size
                
                # Show progress summary periodically (less frequently with Rich since IA shows progress)
                show_summary_interval = 5 if RICH_AVAILABLE else 3
                if self._completed_files % show_summary_interval == 0 or self._completed_files == total_files:
                    self._show_progress_summary(total_files)
                
                # Handle shutdown
                if self._shutdown_requested:
                    active_downloads = len(self._current_downloads)
                    if active_downloads == 0:
                        if not RICH_AVAILABLE:
                            print(f"\n✅ All downloads completed during shutdown")

    def _show_progress_summary(self, total_files: int):
        """Show a clean progress summary without clearing screen"""
        overall_progress = (self._completed_files / total_files) * 100
        elapsed_time = time.time() - self._start_time if self._start_time else 1
        
        # Only show download rate if we actually downloaded something
        if self._total_bytes_downloaded > 0:
            overall_rate = self._total_bytes_downloaded / elapsed_time if elapsed_time > 0 else 0
            overall_rate_str = self._format_rate(overall_rate)
            data_str = self._format_size(self._total_bytes_downloaded)
        else:
            overall_rate_str = "0 B/s"
            data_str = "0 B"
        
        active_count = len(self._current_downloads)
        
        # Get current queue information
        with self._conversion_lock:
            queued_count = len(self._conversion_queue)
            active_conversions = self._active_conversions
        
        # Show progress summary with cleaner formatting
        print(f"\n{'='*70}")
        print(f"📊 PROGRESS: {self._completed_files}/{total_files} complete ({overall_progress:.1f}%)")
        print(f"   Rate: {overall_rate_str} avg | Downloaded: {data_str}")
        if active_count > 0:
            print(f"   � Active downloads: {active_count}")
        if self.convert_to_chd and (queued_count > 0 or active_conversions > 0):
            print(f"   🎮 CHD: {active_conversions} converting, {queued_count} queued")
        print(f"{'='*70}")
        if active_count > 0:
            print()  # Space for next IA progress bars

    def _acquire_file_lock(self, file_path: Path, collection_id: str, timeout: int = 30):
        """Acquire an exclusive lock on a file to prevent conflicts between processes
        
        Uses conservative timeouts to avoid removing locks from other legitimate processes:
        - 30 minutes for age-based stale detection (instead of 5)
        - 1 minute minimum wait before removing dead process locks
        - 10 minutes for unreadable locks (instead of 1)
        - 1 hour for locks that can't be checked at all
        """
        # Create lock file in the collection folder where IA downloads files
        collection_dir = self.download_dir / collection_id
        collection_dir.mkdir(parents=True, exist_ok=True)  # Ensure collection folder exists
        lock_file = collection_dir / f"{file_path.name}.lock"
        
        # Check if lock file exists and is stale
        if lock_file.exists():
            try:
                # Check if lock file is older than 30 minutes (more conservative)
                lock_age = time.time() - lock_file.stat().st_mtime
                if lock_age > 1800:  # 30 minutes instead of 5
                    print(f"🧹 Removing stale lock file (age: {lock_age/60:.1f}m): {lock_file.name}")
                    lock_file.unlink()
                else:
                    # Try to read PID from lock file to check if process is still running
                    try:
                        with open(lock_file, 'r') as f:
                            content = f.read().strip().split('\n')
                            pid_str = content[0] if content else ""
                            if pid_str.isdigit():
                                pid = int(pid_str)
                                # Only remove if we can confirm the process is dead AND
                                # the lock is for the same collection (more conservative)
                                try:
                                    os.kill(pid, 0)  # This doesn't kill, just checks if process exists
                                    # Process exists, lock is valid
                                    pass
                                except ProcessLookupError:
                                    # Process doesn't exist, but only remove if lock is old enough
                                    # to avoid race conditions with fresh processes
                                    if lock_age > 60:  # Wait at least 1 minute before removing dead process locks
                                        print(f"🧹 Removing stale lock file (dead PID {pid}, age: {lock_age:.1f}s): {lock_file.name}")
                                        lock_file.unlink()
                    except (OSError, ValueError):
                        # Can't read PID or check process, be more conservative
                        if lock_age > 600:  # 10 minutes for unreadable locks (was 1 minute)
                            print(f"🧹 Removing unreadable stale lock file (age: {lock_age/60:.1f}m): {lock_file.name}")
                            lock_file.unlink()
            except Exception as e:
                # If we can't check the lock, be very conservative - don't remove unless very old
                try:
                    lock_age = time.time() - lock_file.stat().st_mtime
                    if lock_age > 3600:  # Only remove if older than 1 hour when we can't check properly
                        print(f"⚠️  Could not check lock file {lock_file}: {e} - removing due to age ({lock_age/60:.1f}m)")
                        lock_file.unlink()
                    else:
                        print(f"⚠️  Could not check lock file {lock_file}: {e} - keeping due to recent age ({lock_age/60:.1f}m)")
                except:
                    # Can't even get file age, don't remove
                    print(f"⚠️  Could not check lock file {lock_file}: {e} - keeping as age unknown")
        
        # Try to acquire lock with timeout
        start_time = time.time()
        while time.time() - start_time < timeout:
            try:
                lock_fd = os.open(str(lock_file), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                # Write detailed info to the lock file for better debugging
                try:
                    lock_info = f"{os.getpid()}\n{file_path.name}\n{time.time():.0f}"
                    os.write(lock_fd, lock_info.encode())
                    os.fsync(lock_fd)
                except:
                    pass  # Writing info is best effort
                return lock_fd, lock_file
            except FileExistsError:
                # Lock file exists, another process is working on this file
                time.sleep(0.1)
                continue
        
        # Timeout reached
        raise TimeoutError(f"Could not acquire lock for {file_path} within {timeout} seconds")

    def _release_file_lock(self, lock_fd: int, lock_file: Path):
        """Release file lock"""
        try:
            os.close(lock_fd)
            lock_file.unlink(missing_ok=True)
        except Exception as e:
            print(f"Warning: Could not release lock {lock_file}: {e}")

    def _cleanup_stale_locks_for_files(self, filenames: List[str], collection_id: str):
        """Clean up stale lock files only for files in our download list"""
        try:
            collection_dir = self.download_dir / collection_id
            if not collection_dir.exists():
                return  # No collection directory, no locks to clean up
            
            for filename in filenames:
                # For each filename, check locks for the ZIP file (since we always lock based on ZIP)
                base_name = filename.rsplit('.', 1)[0] if '.' in filename else filename
                
                # Lock files are always based on ZIP filename now
                lock_files = [collection_dir / f"{base_name}.zip.lock"]
                
                for lock_file in lock_files:
                    if lock_file.exists():
                        try:
                            lock_age = time.time() - lock_file.stat().st_mtime
                            if lock_age > 300:  # 5 minutes
                                print(f"🧹 Cleaning up stale lock file: {lock_file.name}")
                                lock_file.unlink()
                            else:
                                # Check if process in lock file is still running
                                try:
                                    with open(lock_file, 'r') as f:
                                        content = f.read().strip().split('\n')
                                        pid_str = content[0] if content else ""
                                        if pid_str.isdigit():
                                            pid = int(pid_str)
                                            try:
                                                os.kill(pid, 0)  # Check if process exists
                                            except ProcessLookupError:
                                                print(f"🧹 Cleaning up orphaned lock file (dead PID {pid}): {lock_file.name}")
                                                lock_file.unlink()
                                except:
                                    # Can't read or check PID, remove if old enough
                                    if lock_age > 60:  # 1 minute
                                        print(f"🧹 Cleaning up unreadable lock file: {lock_file.name}")
                                        lock_file.unlink()
                        except Exception as e:
                            print(f"⚠️  Could not check lock file {lock_file}: {e}")
        except Exception as e:
            print(f"⚠️  Error during targeted lock cleanup: {e}")

    def _convert_zip_to_chd(self, zip_path: Path, current_index: int, total_files: int) -> tuple:
        """Convert a zip file containing a disc image to CHD format"""
        if not self.convert_to_chd:
            return False, "CHD conversion disabled"
        
        try:
            display_name = zip_path.stem
            if len(display_name) > 50:
                display_name = display_name[:47] + "..."
            
            # Create CHD in the same directory as the ZIP (collection folder)
            chd_path = zip_path.parent / f"{zip_path.stem}.chd"
            
            # Check if we're resuming an existing conversion
            if chd_path.exists():
                print(f"[{self._get_timestamp()}] 🔄 [{current_index:2d}/{total_files}] Overwriting existing CHD: {display_name}")
            else:
                print(f"[{self._get_timestamp()}] 🔄 [{current_index:2d}/{total_files}] Converting to CHD: {display_name}")
            
            # Create temporary directory for extraction with PID to avoid conflicts
            temp_dir = zip_path.parent / f"temp_{zip_path.stem}_{os.getpid()}"
            temp_dir.mkdir(exist_ok=True)
            
            try:
                # Extract zip file
                print(f"   📂 Extracting ZIP file...")
                try:
                    with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                        zip_ref.extractall(temp_dir)
                except zipfile.BadZipFile:
                    # Clean up temp directory on ZIP error
                    try:
                        if temp_dir.exists():
                            shutil.rmtree(temp_dir)
                    except Exception as e:
                        print(f"   ⚠️  Warning: Could not clean up temp directory: {e}")
                    return False, "Invalid or corrupted ZIP file"
                except Exception as e:
                    # Clean up temp directory on extraction error
                    try:
                        if temp_dir.exists():
                            shutil.rmtree(temp_dir)
                    except Exception as cleanup_e:
                        print(f"   ⚠️  Warning: Could not clean up temp directory: {cleanup_e}")
                    return False, f"ZIP extraction failed: {str(e)}"
                
                # Find the disc image file - expanded list of formats
                disc_extensions = ['.bin', '.iso', '.img', '.cue', '.mdf', '.nrg', '.ccd']
                disc_file = None
                cue_file = None
                all_files = list(temp_dir.iterdir())
                
                print(f"   🔍 Found {len(all_files)} files in archive")
                
                for file in all_files:
                    if file.suffix.lower() in disc_extensions:
                        if file.suffix.lower() == '.cue':
                            cue_file = file
                            print(f"   📀 Found CUE file: {file.name}")
                        else:
                            disc_file = file
                            print(f"   💿 Found disc image: {file.name} ({self._format_size(file.stat().st_size)})")
                            
                # Prefer .cue file if available (for multi-track games)
                input_file = cue_file if cue_file else disc_file
                
                if not input_file:
                    # Clean up temp directory when no disc image found
                    try:
                        if temp_dir.exists():
                            shutil.rmtree(temp_dir)
                    except Exception as e:
                        print(f"   ⚠️  Warning: Could not clean up temp directory: {e}")
                    found_files = [f.name for f in all_files[:5]]  # Show first 5 files
                    if len(all_files) > 5:
                        found_files.append(f"... and {len(all_files)-5} more")
                    return False, f"No disc image found. Found: {', '.join(found_files)}"
                
                print(f"   🎯 Using input file: {input_file.name}")
                
                # Run chdman to create CHD with progress monitoring and force overwrite
                cmd = [
                    'chdman', 'createcd',
                    '-i', str(input_file),
                    '-o', str(chd_path),
                    '--force'  # Overwrite existing files if they exist
                ]
                
                print(f"   ⚙️  Running chdman createcd...")
                
                # Use Popen to capture output in real-time
                process = subprocess.Popen(
                    cmd, 
                    stdout=subprocess.PIPE, 
                    stderr=subprocess.STDOUT,  # Combine stderr with stdout
                    text=True,
                    bufsize=1,  # Line buffered
                    universal_newlines=True
                )
                
                last_percentage = -1
                error_lines = []
                progress_interval = 25  # Only show progress every 25%
                
                # Monitor the process output
                for line in process.stdout:
                    line = line.strip()
                    if line:
                        # Check for progress updates
                        if "complete..." in line.lower() and "%" in line:
                            # Extract percentage from progress line
                            try:
                                if "%" in line:
                                    percent_pos = line.find("%")
                                    # Look backwards for the percentage number
                                    start = percent_pos - 1
                                    while start >= 0 and (line[start].isdigit() or line[start] == '.'):
                                        start -= 1
                                    start += 1
                                    if start < percent_pos:
                                        percentage_str = line[start:percent_pos]
                                        percentage = float(percentage_str)
                                        
                                        # Only show progress at intervals to avoid spam
                                        if (int(percentage) % progress_interval == 0 and 
                                            int(percentage) != last_percentage and 
                                            percentage >= progress_interval):
                                            print(f"   🔄 CHD conversion ({display_name}): {percentage:.0f}%")
                                            last_percentage = int(percentage)
                            except:
                                pass  # If we can't parse progress, just continue
            
                        # Check for error indicators
                        elif any(keyword in line.lower() for keyword in ['error', 'failed', 'cannot', 'unable']):
                            error_lines.append(line)
                        
                        # Check for warnings
                        elif 'warning' in line.lower():
                            print(f"   ⚠️  chdman: {line}")
                
                # Wait for process to complete and get return code
                return_code = process.wait()
        
                if return_code == 0:
                    # Conversion successful
                    if chd_path.exists():
                        actual_size = chd_path.stat().st_size
                        
                        # Calculate uncompressed size from extracted files instead of ZIP size
                        uncompressed_size = sum(f.stat().st_size for f in all_files if f.is_file())
                        
                        # Calculate and display compression ratio more intuitively
                        if uncompressed_size > 0:
                            if actual_size <= uncompressed_size:
                                # CHD is smaller - show compression percentage
                                compression_ratio = (1 - actual_size / uncompressed_size) * 100
                                ratio_text = f"-{compression_ratio:.1f}% compressed"
                            else:
                                # CHD is larger - show expansion percentage
                                expansion_ratio = (actual_size / uncompressed_size - 1) * 100
                                ratio_text = f"+{expansion_ratio:.1f}% larger"
                        else:
                            ratio_text = "unknown ratio"
                        
                        # Show CHD conversion completion
                        print(f"[{self._get_timestamp()}] ✅ [{current_index:2d}/{total_files}] CHD conversion complete: {display_name}")
                        print(f"   💾 CHD size: {self._format_size(actual_size)} ({ratio_text} vs uncompressed)")
                        
                        # Clean up ZIP file and temp directory
                        try:
                            shutil.rmtree(temp_dir)
                            zip_path.unlink()  # Remove original zip from collection folder
                        except Exception as e:
                            if not RICH_AVAILABLE:
                                print(f"   ⚠️  Warning: Could not clean up temporary files: {e}")
                        
                        return True, str(chd_path)  # Return CHD path in collection folder
                    else:
                        # CHD file not created - clean up temp directory but keep ZIP
                        try:
                            if temp_dir.exists():
                                shutil.rmtree(temp_dir)
                        except Exception as e:
                            print(f"   ⚠️  Warning: Could not clean up temp directory: {e}")
                        return False, "CHD file was not created (chdman reported success but no output file found)"
                else:
                    # Conversion failed - clean up temp directory but keep ZIP
                    try:
                        if temp_dir.exists():
                            shutil.rmtree(temp_dir)
                    except Exception as e:
                        print(f"   ⚠️  Warning: Could not clean up temp directory: {e}")
                    if error_lines:
                        error_msg = "; ".join(error_lines[-2:])  # Last 2 error lines
                        return False, f"chdman failed (exit code {return_code}): {error_msg}"
                    else:
                        return False, f"chdman failed with exit code {return_code} (no error details captured)"
                        
            except KeyboardInterrupt:
                # Don't clean up on interrupt - preserve temp directory and ZIP for resume
                print(f"   ⚠️  CHD conversion interrupted - preserving temp directory and files")
                raise  # Re-raise to propagate the interrupt
            except Exception as e:
                # Clean up temp directory for other errors within the try block
                try:
                    if temp_dir.exists():
                        shutil.rmtree(temp_dir)
                except Exception as cleanup_e:
                    print(f"   ⚠️  Warning: Could not clean up temp directory: {cleanup_e}")
                raise  # Re-raise the original exception
                    
        except subprocess.TimeoutExpired:
            # Clean up temp directory on timeout
            try:
                if temp_dir.exists():
                    shutil.rmtree(temp_dir)
            except Exception as e:
                print(f"   ⚠️  Warning: Could not clean up temp directory after timeout: {e}")
            return False, "CHD conversion timed out"
        except FileNotFoundError:
            # Clean up temp directory on missing chdman
            try:
                if temp_dir.exists():
                    shutil.rmtree(temp_dir)
            except Exception as e:
                print(f"   ⚠️  Warning: Could not clean up temp directory after chdman not found: {e}")
            return False, "chdman command not found"
        except KeyboardInterrupt:
            # Don't clean up on interrupt - preserve all files
            print(f"   ⚠️  CHD conversion interrupted for {zip_path.name} - preserving all files")
            raise  # Re-raise to propagate the interrupt
        except Exception as e:
            # Clean up temp directory on other errors
            try:
                if temp_dir.exists():
                    shutil.rmtree(temp_dir)
            except Exception as cleanup_e:
                print(f"   ⚠️  Warning: Could not clean up temp directory after error: {cleanup_e}")
            return False, f"Conversion error: {str(e)}"

    def _download_single_file(self, file_info: dict, current_index: int, total_files: int, thread_id: str) -> dict:
        """Download a single file using IA's download function"""
        result = {"filename": file_info['filename'], "status": "failed", "error": None}
        
        # Check if shutdown was requested before starting
        if self._shutdown_requested:
            result["status"] = "cancelled"
            result["error"] = "Cancelled due to shutdown request"
            return result
        
        # Determine final file paths (both zip and potential CHD)
        base_name = file_info['filename'].rsplit('.', 1)[0] if '.' in file_info['filename'] else file_info['filename']
        zip_filename = f"{base_name}.zip"  # Always look for .zip files in IA
        
        direct_zip_path = self.download_dir / zip_filename
        direct_chd_path = self.download_dir / f"{base_name}.chd"
        collection_zip_path = self.download_dir / file_info['collection_id'] / zip_filename
        
        # Check what we're actually looking for as final result
        final_path = direct_chd_path if self.convert_to_chd else direct_zip_path
        
        # Acquire file lock to prevent conflicts with other processes
        # Lock based on ZIP file since that's what we're actually downloading and processing
        lock_fd = None
        lock_file = None
        
        try:
            # Try to acquire lock - if another process is working on this file, wait
            try:
                lock_fd, lock_file = self._acquire_file_lock(direct_zip_path, file_info['collection_id'], timeout=30)
            except TimeoutError:
                result["status"] = "failed"
                result["error"] = "Another process is working on this file"
                print(f"⏳ [{current_index:2d}/{total_files}] SKIPPED: {base_name} - Another process is handling this file")
                return result
            
            # Check if final file already exists
            chd_exists = direct_chd_path.exists() if self.convert_to_chd else False
            zip_exists = direct_zip_path.exists()
            
            if chd_exists or (not self.convert_to_chd and zip_exists):
                # Final target file exists
                final_existing_path = direct_chd_path if chd_exists else direct_zip_path
                display_name = base_name
                if len(display_name) > 50:
                    display_name = display_name[:47] + "..."
                
                # Only verify checksums for ZIP files, not CHD files
                if final_existing_path.suffix.lower() == '.zip':
                    print(f"🔍 [{current_index:2d}/{total_files}] Verifying ZIP: {display_name}")
                    
                    # Get file info from IA to compare checksums
                    try:
                        item = ia.get_item(file_info['collection_id'])
                        file_info_ia = None
                        for f in item.files:
                            # CRITICAL FIX: Look for zip_filename, not filename
                            if (hasattr(f, 'name') and f.name == zip_filename) or (isinstance(f, dict) and f.get('name') == zip_filename):
                                file_info_ia = f
                                break
                        
                        if file_info_ia:
                            # Get expected MD5 checksum
                            expected_md5 = None
                            if hasattr(file_info_ia, 'md5'):
                                expected_md5 = file_info_ia.md5
                            elif isinstance(file_info_ia, dict):
                                expected_md5 = file_info_ia.get('md5')
                            
                            if expected_md5:
                                # Calculate local file checksum
                                md5_hash = hashlib.md5()
                                with open(final_existing_path, "rb") as f:
                                    for chunk in iter(lambda: f.read(4096), b""):
                                        md5_hash.update(chunk)
                                local_md5 = md5_hash.hexdigest()
                                
                                if local_md5 == expected_md5:
                                    # Checksums match - convert to CHD if needed
                                    print(f"✅ [{current_index:2d}/{total_files}] ZIP checksum verified: {display_name}")
                                    
                                    if self.convert_to_chd and not chd_exists:
                                        # ZIP exists but no CHD - convert it
                                        success, chd_result = self._convert_zip_to_chd(final_existing_path, current_index, total_files)
                                        if success:
                                            actual_size = Path(chd_result).stat().st_size
                                            result["status"] = "converted"
                                            self._update_progress(total_files, thread_id, None, actual_size, completed=True, status="converted")
                                            return result
                                        else:
                                            print(f"[{self._get_timestamp()}] ❌ [{current_index:2d}/{total_files}] CHD conversion failed: {chd_result}")
                                            result["status"] = "failed"
                                            result["error"] = f"CHD conversion failed: {chd_result}"
                                            return result
                                    else:
                                        actual_size = final_existing_path.stat().st_size
                                        result["status"] = "skipped"
                                        self._update_progress(total_files, thread_id, None, actual_size, completed=True, status="skipped")
                                        return result
                                else:
                                    # Checksum mismatch - delete the file
                                    print(f"❌ [{current_index:2d}/{total_files}] ZIP checksum mismatch for {display_name} - deleting old file")
                                    try:
                                        final_existing_path.unlink()
                                    except Exception as e:
                                        print(f"   Warning: Could not delete {final_existing_path}: {e}")
                            else:
                                print(f"⚠️  [{current_index:2d}/{total_files}] No checksum available for {display_name} - re-downloading")
                                try:
                                    final_existing_path.unlink()
                                except Exception as e:
                                    print(f"   Warning: Could not delete {final_existing_path}: {e}")
                        else:
                            print(f"⚠️  [{current_index:2d}/{total_files}] File info not found for {display_name} - re-downloading")
                            try:
                                final_existing_path.unlink()
                            except Exception as e:
                                print(f"   Warning: Could not delete {final_existing_path}: {e}")
                        
                    except Exception as e:
                        print(f"⚠️  [{current_index:2d}/{total_files}] Error checking {display_name}: {e} - re-downloading")
                        try:
                            final_existing_path.unlink()
                        except Exception as del_e:
                            print(f"   Warning: Could not delete {final_existing_path}: {del_e}")
                
                elif final_existing_path.suffix.lower() == '.chd':
                    # CHD file exists - assume it's good (we created it ourselves)
                    print(f"✅ [{current_index:2d}/{total_files}] CHD already exists: {display_name}")
                    result["status"] = "skipped"
                    actual_size = final_existing_path.stat().st_size
                    self._update_progress(total_files, thread_id, None, actual_size, completed=True, status="skipped")
                    return result
                
                else:
                    # Unknown file type - re-download
                    print(f"⚠️  [{current_index:2d}/{total_files}] Unknown file type for {display_name} - re-downloading")
                    try:
                        final_existing_path.unlink()
                    except Exception as e:
                        print(f"   Warning: Could not delete {final_existing_path}: {e}")
            
            elif self.convert_to_chd and zip_exists:
                # Special case: ZIP exists but CHD conversion is enabled and no CHD exists yet
                # Convert the existing ZIP to CHD without re-downloading
                display_name = base_name
                if len(display_name) > 50:
                    display_name = display_name[:47] + "..."
                
                print(f"🔄 [{current_index:2d}/{total_files}] Converting existing ZIP to CHD: {display_name}")
                success, chd_result = self._convert_zip_to_chd(direct_zip_path, current_index, total_files)
                if success:
                    actual_size = Path(chd_result).stat().st_size
                    result["status"] = "converted"  # Mark as converted since we converted existing ZIP
                    result["file_path"] = chd_result
                    result["file_size"] = actual_size
                    result["format"] = "CHD"
                    self._update_progress(total_files, thread_id, None, actual_size, completed=True, status="converted")
                    print(f"[{self._get_timestamp()}] ✅ [{current_index:2d}/{total_files}] ZIP converted to CHD: {display_name}")
                    return result
                else:
                    print(f"[{self._get_timestamp()}] ❌ [{current_index:2d}/{total_files}] CHD conversion failed: {chd_result}")
                    result["status"] = "failed"
                    result["error"] = f"CHD conversion failed: {chd_result}"
                    return result
            
            # Show start message
            display_name = base_name
            if len(display_name) > 50:
                display_name = display_name[:47] + "..."
            print(f"[{self._get_timestamp()}] 🔄 [{current_index:2d}/{total_files}] Starting: {display_name}")
            
            self._update_progress(total_files, thread_id, zip_filename, 0, False)
            
            # Check shutdown request after starting
            if self._shutdown_requested:
                result["status"] = "cancelled"
                result["error"] = "Cancelled due to shutdown request"
                self._update_progress(total_files, thread_id, None, 0, completed=True, status="cancelled")
                return result
            
            # Use IA's download function - let it create collection subdirectory
            try:
                responses = ia.download(
                    file_info['collection_id'],
                    files=[zip_filename],  # Download the zip file
                    destdir=str(self.download_dir),  # Download to our directory
                    verbose=True,  # Show IA's beautiful progress bars
                    ignore_existing=False,  # We handle existence checking ourselves
                    checksum=True,  # Use checksum verification
                    retries=3,  # Retry failed downloads
                    ignore_errors=True  # Don't stop on individual file errors
                )
                
                # Check if download was successful - look in both locations
                downloaded_file = None
                possible_paths = [
                    collection_zip_path,  # Most likely location: /ps2/collection/filename.zip
                    direct_zip_path,      # Alternative: /ps2/filename.zip
                ]
                
                for path in possible_paths:
                    if path.exists():
                        downloaded_file = path
                        break
                
                if downloaded_file:
                    # Keep ZIP file in collection folder initially
                    zip_in_collection = downloaded_file
                    
                    # Handle CHD conversion with smart queuing
                    final_file_path = None
                    if self.convert_to_chd:
                        # Check if we should convert immediately or queue it
                        should_convert_now = self._should_convert_immediately()
                        
                        if should_convert_now:
                            # Convert immediately (we have conversion capacity)
                            success, chd_result = self._convert_with_tracking(zip_in_collection, current_index, total_files, thread_id)
                            if success:
                                chd_source = Path(chd_result)
                                chd_target = self.download_dir / chd_source.name
                                print(f"📁 [{current_index:2d}/{total_files}] Moving CHD to direct location")
                                chd_source.rename(chd_target)
                                final_file_path = chd_target
                            else:
                                # Conversion failed - handle error
                                print(f"[{self._get_timestamp()}] ❌ [{current_index:2d}/{total_files}] CHD conversion failed: {chd_result}")
                                result["status"] = "failed"
                                result["error"] = f"CHD conversion failed: {chd_result}"
                                return result
                        else:
                            # Queue for later conversion (preserve download bandwidth)
                            print(f"⏳ [{current_index:2d}/{total_files}] Queuing for CHD conversion: {file_info['display_name']}")
                            self._queue_conversion(zip_in_collection, current_index, total_files, thread_id, result)
                            # Mark as completed for progress tracking (queued files count as progress)
                            file_size = zip_in_collection.stat().st_size
                            self._update_progress(total_files, thread_id, None, file_size, completed=True, status="queued")
                            return result
                    else:
                        # No CHD conversion - move ZIP to direct location
                        print(f"📁 [{current_index:2d}/{total_files}] Moving ZIP to direct location")
                        direct_zip_path.parent.mkdir(parents=True, exist_ok=True)
                        zip_in_collection.rename(direct_zip_path)
                        final_file_path = direct_zip_path
                    
                    # Complete the file processing
                    file_size = final_file_path.stat().st_size
                    result["file_path"] = str(final_file_path)
                    result["file_size"] = file_size
                    result["format"] = "CHD" if self.convert_to_chd else "ZIP"
                    result["status"] = "successful"
                    
                    with self._stats_lock:
                        self._total_bytes_downloaded += file_info.get('expected_size', file_size)
                    
                    print(f"[{self._get_timestamp()}] ✅ [{current_index:2d}/{total_files}] Complete: {file_info['display_name']} ({self._format_size(file_size)} {result['format']})")
                    self._update_progress(total_files, thread_id, None, file_size, completed=True, status="complete")
                    
                    return result
                else:
                    result["status"] = "failed"
                    result["error"] = "File not found after download"
                    print(f"[{self._get_timestamp()}] ❌ [{current_index:2d}/{total_files}] FAILED: {display_name} - File not found")
                    self._update_progress(total_files, thread_id, None, 0, completed=True, status="failed")
                    
            except Exception as download_error:
                result["status"] = "failed"
                result["error"] = f"IA download error: {str(download_error)}"
                print(f"[{self._get_timestamp()}] ❌ [{current_index:2d}/{total_files}] FAILED: {display_name} - {result['error']}")
                self._update_progress(total_files, thread_id, None, 0, completed=True, status="failed")
                
        except Exception as e:
            result["status"] = "failed"
            result["error"] = f"General error: {str(e)}"
            display_name = base_name
            if len(display_name) > 50:
                display_name = display_name[:47] + "..."
            print(f"[{self._get_timestamp()}] ❌ [{current_index:2d}/{total_files}] FAILED: {display_name} - {result['error']}")
            self._update_progress(total_files, thread_id, None, 0, completed=True, status="failed")
        
        finally:
            # Always release the file lock
            if lock_fd is not None and lock_file is not None:
                self._release_file_lock(lock_fd, lock_file)
        
        # Add delay to be respectful to the server (skip if shutting down)
        if not self._shutdown_requested:
            time.sleep(self.delay)
            
        return result

    def download_files(self, filenames: List[str], collection_id: str = None, use_threading: bool = True) -> dict:
        """Download files from Internet Archive collection"""
        if not IA_AVAILABLE:
            print("Error: internetarchive module not installed. Install with: pip install internetarchive")
            return {"successful": 0, "failed": 0, "skipped": 0, "not_found": 0, "converted": 0, "found": 0}
        
        # Set up interrupt handler
        self._setup_interrupt_handler()
        
        # Use provided collection_id or fall back to default
        if collection_id is None:
            if self.default_collection is None:
                raise ValueError("No collection ID specified and no default collection set")
            collection_id = self.default_collection
        
        # Display a nice header with Rich if available
        if RICH_AVAILABLE:
            header_panel = Panel.fit(
                f"[bold blue]🚀 Internet Archive Downloader[/bold blue]\n"
                f"Collection: [cyan]{collection_id}[/cyan]\n"
                f"Destination: [green]{self.download_dir}[/green]\n"
                f"Threads: [yellow]{self.max_workers}[/yellow] | "
                f"CHD: [{'green]✅ Enabled' if self.convert_to_chd else 'red]⚠️  Disabled'}[/]\n"
                f"[dim]💡 Press Ctrl+C to gracefully stop after current downloads complete[/dim]",
                border_style="blue"
            )
            self.console.print(header_panel)
        else:
            print(f"🚀 Internet Archive Downloader")
            print(f"Collection: {collection_id}")
            print(f"Destination: {self.download_dir}")
            if use_threading:
                print(f"Threads: {self.max_workers}")
            if self.convert_to_chd:
                print("🔄 CHD conversion: Enabled")
            else:
                print("⚠️  CHD conversion: Disabled (chdman not found)")
            print("💡 Press Ctrl+C to gracefully stop after current downloads complete")
        
        # Clean up any stale lock files before starting
        print()  # Add spacing
        self.cleanup_all_stale_locks(max_age_minutes=10)
        
        # Look for .zip files in the collection
        available_files_with_sizes = self.get_available_files_with_sizes(collection_id, "zip")
        
        # Filter requested files to only those that exist in the collection
        files_to_download = []
        files_not_found = []
        
        for filename in filenames:
            # Convert filename to expected zip format
            base_name = filename.rsplit('.', 1)[0] if '.' in filename else filename
            zip_filename = f"{base_name}.zip"
            
            if zip_filename in available_files_with_sizes:
                files_to_download.append((filename, available_files_with_sizes[zip_filename]))
            else:
                files_not_found.append(filename)
        
        # Clean up stale lock files only for files we're about to download
        if files_to_download:
            download_filenames = [filename for filename, _ in files_to_download]
            self._cleanup_stale_locks_for_files(download_filenames, collection_id)
        
        # Display file status with Rich formatting if available
        if RICH_AVAILABLE:
            if files_to_download:
                self.console.print(f"\n[green]✅ Found {len(files_to_download)} files to download[/green]")
                if files_not_found:
                    self.console.print(f"[yellow]⚠️  {len(files_not_found)} files not found in collection[/yellow]")
            else:
                self.console.print(f"[red]❌ No files found to download[/red]")
        else:
            print(f"\nAvailable: {len(files_to_download)} | Not found: {len(files_not_found)}")
        
        if not files_to_download:
            if not RICH_AVAILABLE:
                print("Nothing to download!")
            return {"successful": 0, "failed": 0, "skipped": 0, "not_found": len(files_not_found), "converted": 0, "found": 0}
        
        stats = {"successful": 0, "failed": 0, "skipped": 0, "not_found": len(files_not_found), "cancelled": 0, "converted": 0, "found": len(files_to_download)}
        
        # Reset progress tracking
        self._completed_files = 0
        self._queued_files = 0  # Reset queue counter
        self._current_downloads = {}
        self._start_time = time.time()
        self._total_bytes_downloaded = 0
        self._shutdown_requested = False
        
        # Display download start section with Rich formatting
        if RICH_AVAILABLE:
            self.console.print(f"\n[bold green]📥 Starting download of {len(files_to_download)} files...[/bold green]")
            self.console.print("[dim]IA download progress bars will appear below:[/dim]\n")
        else:
            print(f"\nStarting download of {len(files_to_download)} files...")
            print("=" * 70)
        
        try:
            if use_threading and len(files_to_download) > 1:
                # Multi-threaded download
                with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
                    # Submit all download tasks
                    futures = []
                    
                    for i, (filename, expected_size) in enumerate(files_to_download):
                        if self._shutdown_requested:
                            break
                        
                        # Create proper file_info dict
                        file_info = {
                            'filename': filename,
                            'collection_id': collection_id,
                            'display_name': filename.rsplit('.', 1)[0] if '.' in filename else filename,
                            'expected_size': expected_size
                        }
                        
                        # Use a proper thread ID
                        thread_id = f"thread-{i+1}"
                        
                        future = executor.submit(self._download_single_file, file_info, i + 1, len(files_to_download), thread_id)
                        futures.append(future)
                    
                    # Process completed downloads
                    for future in as_completed(futures):
                        result = future.result()
                        
                        # Update stats thread-safely
                        with self._stats_lock:
                            stats[result["status"]] += 1
                        
                        # If shutdown requested and no more active downloads, break
                        if self._shutdown_requested and len(self._current_downloads) == 0:
                            break
            else:
                # Single-threaded download
                for i, (filename, expected_size) in enumerate(files_to_download):
                    if self._shutdown_requested:
                        break
                    
                    # Create proper file_info dict
                    file_info = {
                        'filename': filename,
                        'collection_id': collection_id,
                        'display_name': filename.rsplit('.', 1)[0] if '.' in filename else filename,
                        'expected_size': expected_size
                    }
                    
                    result = self._download_single_file(file_info, i + 1, len(files_to_download), f"main-{i+1}")
                    stats[result["status"]] += 1
        
        except KeyboardInterrupt:
            print(f"\n⚠️  Keyboard interrupt during processing")
            self._shutdown_requested = True
            self._interrupted = True  # Set flag to preserve temp directories
        
        # Wait for any remaining queued conversions to complete
        if self.convert_to_chd and (self._conversion_queue or self._active_conversions > 0):
            with self._conversion_lock:
                total_pending = len(self._conversion_queue) + self._active_conversions
            if total_pending > 0:
                print(f"\n⏳ Waiting for {total_pending} CHD conversions to complete...")
                self._wait_for_queue_completion(stats)
        
        # Final summary with Rich formatting
        if RICH_AVAILABLE:
            # Add some space after IA progress bars
            self.console.print()
            
            # Create a nice summary table
            table = Table(title="Download & Conversion Summary", show_header=True, header_style="bold magenta")
            table.add_column("Status", style="bold")
            table.add_column("Count", justify="right")  
            table.add_column("Description")
            
            # Use the original found count from when files were discovered
            table.add_row("🎯 Found", str(stats.get('found', 0)), "Files found to download")
            table.add_row("", "", "")  # Empty row for visual separation
            table.add_row("✅ Downloaded", str(stats['successful']), "Files successfully processed")
            table.add_row("⏭️ Skipped", str(stats['skipped']), "Files already existed")
            if stats.get('converted', 0) > 0:
                table.add_row("🔄 Converted", str(stats.get('converted', 0)), "ZIP files converted to CHD")
            table.add_row("❌ Failed", str(stats['failed']), "Download failures")
            if stats.get('cancelled', 0) > 0:
                table.add_row("🛑 Cancelled", str(stats.get('cancelled', 0)), "Interrupted downloads")
            table.add_row("🔍 Not Found", str(stats['not_found']), "Files not in collection")
            
            if self._shutdown_requested:
                self.console.print(f"⚠️  [bold yellow]DOWNLOAD INTERRUPTED[/bold yellow] - {self._get_timestamp()}")
            else:
                self.console.print(f"✅ [bold green]DOWNLOAD & CONVERSION COMPLETE[/bold green] - {self._get_timestamp()}")
            
            self.console.print(table)
            
            if self._total_bytes_downloaded > 0:
                elapsed = time.time() - self._start_time
                start_time = datetime.fromtimestamp(self._start_time).strftime("%Y-%m-%d %H:%M:%S")
                end_time = self._get_timestamp()
                info_panel = Panel(
                    f"Total downloaded: {self._format_size(self._total_bytes_downloaded)}\n"
                    f"Average rate: {self._format_rate(self._total_bytes_downloaded / elapsed if elapsed > 0 else 0)}\n"
                    f"Total time: {elapsed:.1f} seconds\n"
                    f"Started: {start_time}\n"
                    f"Completed: {end_time}\n"
                    f"Files location: {self.download_dir}",
                    title="[bold blue]Statistics[/bold blue]",
                    border_style="blue"
                )
                self.console.print("\n", info_panel)
        else:
            # Fallback to plain text output
            print("\n" + "=" * 70)
            if self._shutdown_requested:
                print(f"⚠️  DOWNLOAD INTERRUPTED - {self._get_timestamp()}")
            else:
                print(f"✅ DOWNLOAD & CONVERSION COMPLETE - {self._get_timestamp()}")
            print("=" * 70)
            
            # Use the original found count from when files were discovered
            print(f"Files found to download: {stats.get('found', 0)}")
            print("-" * 30)
            print(f"Successfully downloaded: {stats['successful']}")
            print(f"Already existed (skipped): {stats['skipped']}")
            if stats.get('converted', 0) > 0:
                print(f"ZIP files converted to CHD: {stats.get('converted', 0)}")
            print(f"Failed downloads: {stats['failed']}")
            print(f"Cancelled downloads: {stats.get('cancelled', 0)}")
            print(f"Files not in collection: {stats['not_found']}")
            
            if self._total_bytes_downloaded > 0:
                elapsed = time.time() - self._start_time
                start_time = datetime.fromtimestamp(self._start_time).strftime("%Y-%m-%d %H:%M:%S")
                end_time = self._get_timestamp()
                print(f"\nTotal downloaded: {self._format_size(self._total_bytes_downloaded)}")
                print(f"Average download rate: {self._format_rate(self._total_bytes_downloaded / elapsed if elapsed > 0 else 0)}")
                print(f"Total time (including CHD conversion): {elapsed:.1f} seconds")
                print(f"Started: {start_time}")
                print(f"Completed: {end_time}")
            
            print(f"\nFiles location: {self.download_dir}")
            print("=" * 70)
        
        return stats
    
    def download_from_collections(self, filenames: List[str], collection_ids: List[str], use_threading: bool = True) -> dict:
        """Download files from multiple collections in series with combined reporting"""
        if not collection_ids:
            raise ValueError("At least one collection ID must be provided")
        
        print(f"🚀 Multi-Collection Internet Archive Downloader")
        print(f"Collections: {', '.join(collection_ids)}")
        print(f"Destination: {self.download_dir}")
        if use_threading:
            print(f"Threads: {self.max_workers}")
        if self.convert_to_chd:
            print("🔄 CHD conversion: Enabled")
        else:
            print("⚠️  CHD conversion: Disabled (chdman not found)")
        print("💡 Press Ctrl+C to gracefully stop after current downloads complete")
        
        combined_stats = {"successful": 0, "failed": 0, "skipped": 0, "not_found": 0, "cancelled": 0, "converted": 0, "found": 0}
        combined_start_time = time.time()
        total_downloaded_bytes = 0
        remaining_files = filenames.copy()  # Track files still needed
        
        for i, collection_id in enumerate(collection_ids):
            if not remaining_files:
                print(f"\n✅ All files found! Skipping remaining collections.")
                break
                
            if self._shutdown_requested:
                print(f"\n⚠️  Shutdown requested. Stopping collection processing.")
                break
            
            print(f"\n🎮 Processing collection {i+1}/{len(collection_ids)}: {collection_id}")
            print("=" * 70)
            print(f"Files still needed: {len(remaining_files)}")
            
            # Process this collection
            stats = self.download_files(remaining_files, collection_id, use_threading)
            
            # Accumulate stats
            for key in combined_stats:
                combined_stats[key] += stats.get(key, 0)
            
            # Track total bytes across all collections
            if hasattr(self, '_total_bytes_downloaded'):
                total_downloaded_bytes += self._total_bytes_downloaded
            
            # Remove successfully processed files from remaining list for optimization
            files_found_this_round = stats.get('successful', 0) + stats.get('skipped', 0)
            if files_found_this_round > 0:
                # Get list of files that were found (would need to track this in stats)
                # For now, we'll just continue with all files to ensure completeness
                pass
            
            print(f"\n📊 Collection {collection_id} complete - {self._get_timestamp()}:")
            print(f"   Found: {stats.get('successful', 0) + stats.get('skipped', 0) + stats.get('converted', 0)}")
            print(f"   Downloaded: {stats.get('successful', 0)}")
            print(f"   Already existed: {stats.get('skipped', 0)}")
            if stats.get('converted', 0) > 0:
                print(f"   Converted to CHD: {stats.get('converted', 0)}")
            print(f"   Failed: {stats.get('failed', 0)}")
            print(f"   Not in collection: {stats.get('not_found', 0)}")
        
        # Final combined summary
        total_elapsed = time.time() - combined_start_time
        
        print(f"\n🏆 MULTI-COLLECTION SUMMARY - {self._get_timestamp()}")
        print("=" * 70)
        print(f"Collections processed: {len(collection_ids)}")
        print(f"Total files found: {combined_stats['successful'] + combined_stats['skipped'] + combined_stats.get('converted', 0)}")
        print(f"Successfully downloaded: {combined_stats['successful']}")
        print(f"Already existed (skipped): {combined_stats['skipped']}")
        if combined_stats.get('converted', 0) > 0:
            print(f"ZIP files converted to CHD: {combined_stats.get('converted', 0)}")
        print(f"Failed downloads: {combined_stats['failed']}")
        print(f"Cancelled downloads: {combined_stats.get('cancelled', 0)}")
        print(f"Not found in any collection: {combined_stats['not_found']}")
        
        if total_downloaded_bytes > 0:
            print(f"\nTotal downloaded: {self._format_size(total_downloaded_bytes)}")
            print(f"Average download rate: {self._format_rate(total_downloaded_bytes / total_elapsed if total_elapsed > 0 else 0)}")
        
        start_time = datetime.fromtimestamp(combined_start_time).strftime("%Y-%m-%d %H:%M:%S")
        end_time = self._get_timestamp()
        print(f"Total processing time: {total_elapsed:.1f} seconds")
        print(f"Started: {start_time}")
        print(f"Completed: {end_time}")
        print(f"\nFiles location: {self.download_dir}")
        print("=" * 70)
        
        return combined_stats
    
    def _should_convert_immediately(self) -> bool:
        """Determine if we should convert immediately or queue for later"""
        with self._conversion_lock:
            # Convert immediately if:
            # 1. We're under the conversion limit AND
            # 2. We have fewer than half the threads actively downloading
            active_downloads = len(self._current_downloads)
            can_convert = self._active_conversions < self._max_conversions
            download_pressure_low = active_downloads < (self.max_workers // 2)
            
            return can_convert and download_pressure_low

    def _convert_with_tracking(self, zip_path: Path, current_index: int, total_files: int, thread_id: str) -> tuple:
        """Convert ZIP to CHD with conversion tracking"""
        with self._conversion_lock:
            self._active_conversions += 1
        
        try:
            return self._convert_zip_to_chd(zip_path, current_index, total_files)
        finally:
            with self._conversion_lock:
                self._active_conversions -= 1
                # Check if we can process queued conversions
                if self._conversion_queue and self._active_conversions < self._max_conversions:
                    self._start_queued_conversion()

    def _queue_conversion(self, zip_path: Path, current_index: int, total_files: int, thread_id: str, result: dict):
        """Queue a ZIP file for later CHD conversion"""
        with self._conversion_lock:
            conversion_task = {
                'zip_path': zip_path,
                'current_index': current_index,
                'total_files': total_files,
                'thread_id': thread_id,
                'result': result,
                'display_name': result.get('filename', 'Unknown')
            }
            self._conversion_queue.append(conversion_task)
            
            # Try to start a queued conversion if we have capacity
            if self._active_conversions < self._max_conversions:
                self._start_queued_conversion()

    def _start_queued_conversion(self):
        """Start a queued conversion task (called with conversion_lock held)"""
        if not self._conversion_queue or self._active_conversions >= self._max_conversions:
            return
        
        task = self._conversion_queue.pop(0)
        self._active_conversions += 1
        
        # Start conversion in a separate thread to not block the caller
        def convert_queued():
            try:
                print(f"🔄 Processing queued CHD conversion: {task['display_name']}")
                success, chd_result = self._convert_zip_to_chd(
                    task['zip_path'], 
                    task['current_index'], 
                    task['total_files']
                )
                
                if success:
                    # Move CHD to final location
                    chd_source = Path(chd_result)
                    chd_target = self.download_dir / chd_source.name
                    print(f"📁 [{task['current_index']:2d}/{task['total_files']}] Moving CHD to direct location")
                    chd_source.rename(chd_target)
                    
                    # Update result
                    file_size = chd_target.stat().st_size
                    task['result']['file_path'] = str(chd_target)
                    task['result']['file_size'] = file_size
                    task['result']['format'] = "CHD"
                    task['result']['status'] = "successful"
                    
                    print(f"[{self._get_timestamp()}] ✅ [{task['current_index']:2d}/{task['total_files']}] Queued conversion complete: {task['display_name']} ({self._format_size(file_size)} CHD)")
                else:
                    print(f"[{self._get_timestamp()}] ❌ [{task['current_index']:2d}/{task['total_files']}] Queued CHD conversion failed: {chd_result}")
                    task['result']['status'] = "failed"
                    task['result']['error'] = f"CHD conversion failed: {chd_result}"
        
            finally:
                with self._conversion_lock:
                    self._active_conversions -= 1
                    # Try to start another queued conversion
                    if self._conversion_queue and self._active_conversions < self._max_conversions:
                        self._start_queued_conversion()
        
        # Start conversion in background thread
        conversion_thread = threading.Thread(target=convert_queued, daemon=True)
        conversion_thread.start()

    def _wait_for_queue_completion(self, stats: dict):
        """Wait for all queued CHD conversions to complete with periodic status updates"""
        import time
        
        last_update = time.time()
        update_interval = 15  # Show status every 15 seconds
        
        while True:
            with self._conversion_lock:
                queued_count = len(self._conversion_queue)
                active_conversions = self._active_conversions
                total_remaining = queued_count + active_conversions
            
            if total_remaining == 0:
                # All conversions complete
                print("✅ All CHD conversions completed")
                break
            
            current_time = time.time()
            if current_time - last_update >= update_interval:
                # Show periodic status update
                print(f"🔄 CHD Progress: {active_conversions} converting, {queued_count} remaining in queue")
                last_update = current_time
            
            if self._shutdown_requested:
                print("⚠️  Cancelling remaining conversions due to shutdown...")
                with self._conversion_lock:
                    cancelled_count = len(self._conversion_queue)
                    self._conversion_queue.clear()
                if cancelled_count > 0:
                    stats['cancelled'] = stats.get('cancelled', 0) + cancelled_count
                    print(f"❌ Cancelled {cancelled_count} queued conversions")
                break
            
            # Check every 0.5 seconds
            time.sleep(0.5)

    def cleanup_all_stale_locks(self, max_age_minutes: int = 10):
        """Clean up all stale lock files in the download directory and collection subdirectories"""
        try:
            # Check lock files in main download directory
            lock_files = list(self.download_dir.glob("*.lock"))
            
            # Also check lock files in collection subdirectories
            for collection_dir in self.download_dir.iterdir():
                if collection_dir.is_dir():
                    lock_files.extend(collection_dir.glob("*.lock"))
            
            if not lock_files:
                return
            
            print(f"🧹 Checking {len(lock_files)} lock files for cleanup...")
            cleaned = 0
            
            for lock_file in lock_files:
                try:
                    lock_age = time.time() - lock_file.stat().st_mtime
                    age_minutes = lock_age / 60
                    
                    if age_minutes > max_age_minutes:
                        print(f"🧹 Removing old lock file: {lock_file.name} (age: {age_minutes:.1f}m)")
                        lock_file.unlink()
                        cleaned += 1
                    else:
                        # Check if process is still running
                        try:
                            with open(lock_file, 'r') as f:
                                content = f.read().strip().split('\n')
                                if content:
                                    pid_str = content[0]
                                    target_file = content[1] if len(content) > 1 else "unknown"
                                    
                                    if pid_str.isdigit():
                                        pid = int(pid_str)
                                        try:
                                            os.kill(pid, 0)  # Check if process exists
                                            print(f"🔒 Active lock: {lock_file.name} (PID {pid} working on {target_file})")
                                        except ProcessLookupError:
                                            print(f"🧹 Removing orphaned lock: {lock_file.name} (dead PID {pid})")
                                            lock_file.unlink()
                                            cleaned += 1
                        except:
                            # If we can't read/parse the lock file and it's old enough, remove it
                            if age_minutes > 5:  # 5 minutes for unreadable locks
                                print(f"🧹 Removing unreadable lock: {lock_file.name}")
                                lock_file.unlink()
                                cleaned += 1
                                
                except Exception as e:
                    print(f"⚠️  Error checking lock file {lock_file}: {e}")
            
            if cleaned > 0:
                print(f"✅ Cleaned up {cleaned} stale lock files")
            else:
                print("✅ No stale lock files found")
                
        except Exception as e:
            print(f"⚠️  Error during lock cleanup: {e}")
