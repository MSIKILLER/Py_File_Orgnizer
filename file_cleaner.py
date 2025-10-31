import os
import re
import hashlib
import sys
from typing import Tuple, List, Callable, Dict
from PIL import Image
try:
    import imagehash
except ImportError:
    # Safe print to stdout to avoid encoding errors on Windows consoles
    def _safe_stdout_write(s: str):
        try:
            # Write bytes to buffer with utf-8 and replace unencodable chars
            sys.stdout.buffer.write(s.encode('utf-8', errors='replace') + b"\n")
            sys.stdout.flush()
        except Exception:
            try:
                # Fallback to print
                print(s)
            except Exception:
                pass

    _safe_stdout_write("Installing required packages...")
    import subprocess
    import sys
    subprocess.check_call([sys.executable, "-m", "pip", "install", "ImageHash", "Pillow", "numpy", "PyWavelets"])
    import imagehash

from multiprocessing import cpu_count
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import partial
import gc
from pathlib import Path
import threading
from queue import Queue

class FileCleaner:
    def __init__(self, log_callback: Callable[[str], None]):
        self.log_callback = log_callback
        
    def _debug_log(self, msg: str):
        """Internal debug logging"""
        # Use safe write to stdout to avoid encoding exceptions when console encoding
        try:
            try:
                sys.stdout.buffer.write(f"[DEBUG] {msg}\n".encode('utf-8', errors='replace'))
                sys.stdout.flush()
            except Exception:
                # fallback
                print(f"[DEBUG] {msg}")
        except Exception:
            pass

        try:
            self.log_callback(f"[DEBUG] {msg}")  # Show in UI
        except Exception:
            # swallow UI callback errors here to avoid breaking background processing
            pass

    def delete_small_files(self, directory: str, min_kb: int, max_kb: int) -> int:
        """Delete files within specified size range.
        
        Args:
            directory (str): Directory path to scan
            min_kb (int): Minimum file size in KB
            max_kb (int): Maximum file size in KB
            
        Returns:
            int: Number of files deleted
        """
        self.log_callback(f"🔍 Scanning {directory} for files between {min_kb} KB and {max_kb} KB...")
        deleted_count = 0

        try:
            with os.scandir(directory) as it:
                for entry in it:
                    if entry.is_file():
                        size_kb = entry.stat().st_size / 1024
                        if min_kb <= size_kb <= max_kb:
                            try:
                                os.remove(entry.path)
                                self.log_callback(f"🗑️ Deleted: {entry.name} ({size_kb:.2f} KB)")
                                deleted_count += 1
                            except Exception as e:
                                self.log_callback(f"⚠️ Could not delete {entry.name}: {e}")
        except Exception as e:
            self.log_callback(f"⚠️ Error scanning directory: {e}")

        self.log_callback(f"✅ Done. Deleted {deleted_count} files.")
        return deleted_count

    def delete_numbered_duplicates(self, directory: str, extensions: Tuple[str, ...] = ("jpg", "jpeg", "png", "webp")) -> int:
        """Delete numbered duplicate files in a directory.
        
        Args:
            directory (str): Directory path to scan
            extensions (tuple): File extensions to consider
            
        Returns:
            int: Number of duplicates deleted
        """
        self.log_callback(f"🔍 Scanning {directory} for duplicate files...")
        deleted_count = 0

        try:
            ext_pattern = "|".join(extensions)
            pattern = re.compile(rf"(.+)(_|\s*\()\d+(\))?\.({ext_pattern})$", re.IGNORECASE)

            # Collect base file names
            files = {f.lower(): f for f in os.listdir(directory) 
                    if os.path.isfile(os.path.join(directory, f))}

            for lower_filename, actual_filename in files.items():
                match = pattern.match(lower_filename)
                if match:
                    # Remove _1, (1), etc.
                    base_name = re.sub(r"(_|\s*\()\d+(\))?$", "", match.group(1)) + "." + match.group(4)
                    if base_name in files:
                        try:
                            os.remove(os.path.join(directory, actual_filename))
                            self.log_callback(f"🗑️ Deleted duplicate: {actual_filename}")
                            deleted_count += 1
                        except Exception as e:
                            self.log_callback(f"⚠️ Could not delete {actual_filename}: {e}")
        except Exception as e:
            self.log_callback(f"⚠️ Error scanning directory: {e}")

        self.log_callback(f"✅ Done. Deleted {deleted_count} duplicates.")
        return deleted_count

    def _read_file_chunks(self, file_path: str, chunk_size: int = 4096):
        """Generator to read file in chunks"""
        with open(file_path, 'rb') as f:
            chunk = f.read(chunk_size)
            while chunk:
                yield chunk
                chunk = f.read(chunk_size)

    def _process_single_image(self, path: str, use_perceptual: bool) -> Tuple[str, str]:
        """Process a single image and return its hash and path"""
        try:
            if use_perceptual:
                with Image.open(path) as img:
                    # Convert to RGB if needed
                    if img.mode not in ('L', 'RGB'):
                        img = img.convert('RGB')
                    
                    # Calculate multiple hashes for better accuracy
                    avg_hash = imagehash.average_hash(img, hash_size=16)
                    dhash = imagehash.dhash(img, hash_size=16)
                    phash = imagehash.phash(img, hash_size=16)
                    
                    # Combine hashes for more accurate matching
                    combined_hash = str(avg_hash) + str(dhash) + str(phash)
                    img_hash = hashlib.md5(combined_hash.encode()).hexdigest()
                    
                    # Debug info
                    self.log_callback(f"📊 Processed: {os.path.basename(path)} -> Hash: {img_hash[:8]}...")
            else:
                # Read in chunks for large files
                hasher = hashlib.md5()
                for chunk in self._read_file_chunks(path):
                    hasher.update(chunk)
                img_hash = hasher.hexdigest()
                
            return img_hash, path
            
        except Exception as e:
            try:
                self.log_callback(f"⚠️ Error processing {os.path.basename(path)}: {repr(e)}")
            except Exception:
                try:
                    self.log_callback(f"⚠️ Error processing {os.path.basename(path)}")
                except Exception:
                    pass
            raise

    def _process_image_batch(self, args: Tuple[List[str], bool]) -> List[Tuple[str, str]]:
        """Process a batch of images and return their hashes.
        
        Args:
            args: Tuple of (batch of paths, use_perceptual flag)
            
        Returns:
            List of tuples (hash, path)
        """
        batch, use_perceptual = args
        results = []
        
        for path in batch:
            try:
                # Skip empty or too large files
                file_size = os.path.getsize(path)
                if file_size == 0 or file_size > 100 * 1024 * 1024:  # Skip files larger than 100MB
                    continue
                    
                img_hash, img_path = self._process_single_image(path, use_perceptual)
                results.append((img_hash, img_path))
                
            except Exception as e:
                # Just skip problematic files
                continue
            finally:
                # Clear memory after each image
                gc.collect()
            
        return results

    def find_duplicate_images(self, directory: str, use_perceptual: bool = True, chunk_size: int = 50) -> List[str]:
        """Find duplicate images in a directory by content using parallel processing.
        
        Args:
            directory: Directory to scan for duplicates
            use_perceptual: If True, detects visually identical images
            chunk_size: Number of images to process in each batch
            
        Returns:
            List of paths to duplicate images
        """
        def get_image_files(dir_path):
            """Get all image files in directory and subdirectories"""
            extensions = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.gif', '.tiff', '.tif'}
            result = []
            file_count = 0
            
            self._debug_log(f"Starting file scan in {dir_path}")
            self.log_callback("🔍 Scanning for image files...")
            try:
                for root, dirs, files in os.walk(dir_path):
                    self._debug_log(f"Scanning directory: {root}")
                    self._debug_log(f"Found {len(files)} files, {len(dirs)} subdirectories")
                    for file in files:
                        file_count += 1
                        if file_count % 100 == 0:
                            self.log_callback(f"⏳ Scanned {file_count} files...")
                            
                        if os.path.splitext(file)[1].lower() in extensions:
                            file_path = os.path.join(root, file)
                            try:
                                # Only do a basic check here
                                if os.path.getsize(file_path) > 0:
                                    result.append(file_path)
                            except Exception as e:
                                self.log_callback(f"⚠️ Error checking file {file}: {str(e)}")
                                continue
                
                if not result:
                    self.log_callback("⚠️ No valid images found in the directory!")
                    return []
                    
                self.log_callback(f"📸 Found {len(result)} images to analyze")
                return result
                
            except Exception as e:
                self.log_callback(f"❌ Error scanning directory: {str(e)}")
                return []
            
        # Get list of all image files
        image_files = get_image_files(directory)
        
        # Sort files by size (process smaller files first for quick feedback)
        image_files.sort(key=lambda f: os.path.getsize(f))
        
        total_files = len(image_files)
        if total_files == 0:
            self.log_callback("⚠️ No images found in the selected directory")
            return []

        self.log_callback(f"🔍 Found {total_files} images to analyze...")
        self.log_callback("⚙️ Initializing parallel processing...")

        # Create smaller batches for better progress updates
        batch_size = 20  # Process images in smaller batches
        batches = [image_files[i:i + batch_size] for i in range(0, len(image_files), batch_size)]
        
        if hasattr(self, 'progress_callback'):
            self.progress_callback(0, total_files)  # Initialize progress
        
        # Initialize progress
        self.log_callback(f"🔍 Analyzing images in batches of {batch_size}...")

        # Process batches in parallel
        duplicates = []
        hashes = {}
        
        # Use number of CPU cores minus 1 to keep system responsive
        num_processes = max(1, cpu_count() - 1)
        self.log_callback(f"🖥️ Using {num_processes} CPU cores for processing...")

        processed_count = 0
        batch_args = [(batch, use_perceptual) for batch in batches]

        self.log_callback("🔄 Starting duplicate analysis...")
        
        try:
            self._debug_log(f"Starting threaded processing with {num_processes} workers")
            self._debug_log(f"Total batches to process: {len(batch_args)}")

            max_workers = min(max(1, num_processes), len(batch_args))
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                # submit all batches
                future_to_idx = {executor.submit(self._process_image_batch, arg): idx for idx, arg in enumerate(batch_args)}

                for future in as_completed(future_to_idx):
                    batch_idx = future_to_idx[future]
                    try:
                        batch_results = future.result()
                    except Exception as e:
                        self._debug_log(f"Batch {batch_idx} raised exception: {e}")
                        self.log_callback(f"⚠️ Error processing batch {batch_idx}: {e}")
                        continue

                    self._debug_log(f"Processing batch {batch_idx + 1}/{len(batch_args)}")
                    self._debug_log(f"Batch results count: {len(batch_results)}")

                    for img_hash, path in batch_results:
                        if img_hash in hashes:
                            duplicates.append(path)
                            self._debug_log(f"Found duplicate: {path} matches {hashes[img_hash]}")
                            self.log_callback(f"🎯 Found duplicate: {os.path.basename(path)} matches {os.path.basename(hashes[img_hash])}")
                        else:
                            hashes[img_hash] = path
                            self._debug_log(f"New unique image: {path}")

                        processed_count += 1
                        # Update progress more frequently
                        if processed_count % 10 == 0 or processed_count == total_files:
                            self.log_callback(f"⏳ Processed {processed_count}/{total_files} images ({(processed_count/total_files*100):.1f}%)")
                            # Emit numeric progress if a callback is provided (processed, total)
                            try:
                                if hasattr(self, 'progress_callback'):
                                    # Some callers pass (processed, total) to initialize; use same signature
                                    self.progress_callback(processed_count, total_files)
                            except Exception:
                                # Don't let progress emit failures stop processing
                                pass

                    # light GC between batches
                    gc.collect()

            if not duplicates:
                self.log_callback("✨ No duplicate images found!")
            else:
                self.log_callback(f"✅ Analysis complete! Found {len(duplicates)} duplicate images.")

            return duplicates
        except Exception as e:
            try:
                self.log_callback(f"❌ Error during processing: {repr(e)}")
            except Exception:
                try:
                    self.log_callback("❌ Error during processing")
                except Exception:
                    pass
            return []
        finally:
            gc.collect()

    def delete_image_duplicates(self, directory: str, use_perceptual: bool = True) -> int:
        """Delete duplicate images in a directory by content.
        
        Args:
            directory (str): Directory to clean
            use_perceptual (bool): If True, detects visually identical images
                                 If False, detects only exact binary duplicates
        
        Returns:
            int: Number of duplicates deleted
        """
        self.log_callback("🔍 Scanning for duplicate images by content...")
        self.log_callback("ℹ️ This may take a while for large directories...")
        
        if use_perceptual:
            self.log_callback("🎨 Using perceptual matching (can detect resized/compressed duplicates)")
        else:
            self.log_callback("🔍 Using exact matching (only detects identical files)")
            
        duplicates = self.find_duplicate_images(directory, use_perceptual)
        deleted_count = 0

        for dup in duplicates:
            try:
                os.remove(dup)
                self.log_callback(f"🗑️ Deleted duplicate: {os.path.basename(dup)}")
                deleted_count += 1
            except Exception as e:
                self.log_callback(f"⚠️ Could not delete {os.path.basename(dup)}: {e}")

        self.log_callback(f"✅ Done. Deleted {deleted_count} duplicate images.")
