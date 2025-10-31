import os
import re
import hashlib
from typing import Tuple, List, Callable, Dict
from PIL import Image
import imagehash
from multiprocessing import Pool, cpu_count
from functools import partial
import gc
from queue import Queue
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QPushButton, QLabel, QFileDialog,
    QLineEdit, QTextEdit, QHBoxLayout, QComboBox, QSpinBox, QMessageBox,
    QProgressBar
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal


class FileCleaner:
    def __init__(self, log_callback: Callable[[str], None]):
        self.log_callback = log_callback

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
            else:
                # Read in chunks for large files
                hasher = hashlib.md5()
                for chunk in self._read_file_chunks(path):
                    hasher.update(chunk)
                img_hash = hasher.hexdigest()
                
            return img_hash, path
            
        except Exception as e:
            self.log_callback(f"⚠️ Error processing {os.path.basename(path)}: {str(e)}")
            raise

    def _process_image_batch(self, args: Tuple[List[str], bool]) -> List[Tuple[str, str]]:
        """Process a batch of images and return their hashes."""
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

    def find_duplicate_images(self, directory: str, use_perceptual: bool = True, chunk_size: int = 20) -> List[str]:
        """Find duplicate images in a directory by content using parallel processing."""
        def get_image_files(dir_path):
            """Get all image files in directory and subdirectories"""
            extensions = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.gif', '.tiff', '.tif'}
            result = []
            file_count = 0
            
            self.log_callback("🔍 Scanning for image files...")
            try:
                for root, _, files in os.walk(dir_path):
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
        if not image_files:
            return []
            
        total_files = len(image_files)
        self.log_callback(f"🔍 Found {total_files} images to analyze...")
        
        # Sort files by size (process smaller files first for quick feedback)
        image_files.sort(key=lambda f: os.path.getsize(f))
        
        # Create batches
        batches = [image_files[i:i + chunk_size] for i in range(0, len(image_files), chunk_size)]
        
        # Process batches in parallel
        duplicates = []
        hashes = {}
        
        # Use number of CPU cores minus 1 to keep system responsive
        num_processes = max(1, cpu_count() - 1)
        self.log_callback(f"🖥️ Using {num_processes} CPU cores for processing...")
        
        processed_count = 0
        batch_args = [(batch, use_perceptual) for batch in batches]

        self.log_callback("🔄 Starting image analysis...")
        
        with Pool(processes=num_processes) as pool:
            try:
                # Process batches and collect results
                for batch_results in pool.imap_unordered(self._process_image_batch, batch_args):
                    # batch_results is now a list of (hash, path) tuples
                    for img_hash, path in batch_results:
                        if img_hash in hashes:
                            duplicates.append(path)
                            self.log_callback(f"🎯 Found duplicate: {os.path.basename(path)} matches {os.path.basename(hashes[img_hash])}")
                        else:
                            hashes[img_hash] = path
                        
                        processed_count += 1
                        if processed_count % 10 == 0:  # Update progress more frequently
                            self.log_callback(f"⏳ Processed {processed_count}/{total_files} images ({(processed_count/total_files*100):.1f}%)")
                            
            except Exception as e:
                self.log_callback(f"❌ Error during processing: {str(e)}")
                return []

        if not duplicates:
            self.log_callback("✨ No duplicate images found!")
        else:
            self.log_callback(f"✅ Analysis complete! Found {len(duplicates)} duplicate images.")
            
        return duplicates

    def delete_numbered_duplicates(self, directory: str):
        """Delete numbered duplicate files."""
        self.log_callback(f"🔍 Scanning {directory} for duplicate files...")

        ext_pattern = "|".join(("jpg", "jpeg", "png", "webp"))
        pattern = re.compile(rf"(.+)(_|\s*\()\d+(\))?\.({ext_pattern})$", re.IGNORECASE)

        # Collect base file names
        files = {f.lower(): f for f in os.listdir(directory) if os.path.isfile(os.path.join(directory, f))}
        deleted_count = 0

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

        self.log_callback(f"✅ Done. Deleted {deleted_count} duplicates.")
        return deleted_count

    def delete_small_files(self, directory: str, min_kb: int, max_kb: int) -> int:
        """Delete files within specified size range."""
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
            self.log_callback(f"❌ Error scanning directory: {str(e)}")

        self.log_callback(f"✅ Done. Deleted {deleted_count} files.")
        return deleted_count


class FileCleanerWorker(QThread):
    progress = pyqtSignal(str)
    finished = pyqtSignal(list)
    error = pyqtSignal(str)

    def __init__(self, directory: str, mode: str, min_kb: int = None, max_kb: int = None):
        super().__init__()
        self.directory = directory
        self.mode = mode
        self.min_kb = min_kb
        self.max_kb = max_kb
        self.cleaner = FileCleaner(self.log_progress)

    def log_progress(self, msg):
        self.progress.emit(msg)

    def run(self):
        try:
            if self.mode == "Delete Small Files":
                count = self.cleaner.delete_small_files(self.directory, self.min_kb, self.max_kb)
                self.finished.emit([count])
            elif self.mode == "Delete Duplicate Files":
                duplicates = self.cleaner.find_duplicate_images(self.directory)
                self.finished.emit(duplicates)
        except Exception as e:
            self.error.emit(str(e))


class FileCleanerApp(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("🧹 File Cleaner Tool")
        self.setGeometry(200, 200, 700, 500)

        # Initialize worker
        self.worker = None

        layout = QVBoxLayout()

        # Folder selection
        path_layout = QHBoxLayout()
        self.path_input = QLineEdit()
        self.path_input.setPlaceholderText("Select folder...")
        browse_btn = QPushButton("Browse")
        browse_btn.clicked.connect(self.browse_folder)
        path_layout.addWidget(QLabel("Folder:"))
        path_layout.addWidget(self.path_input)
        path_layout.addWidget(browse_btn)
        layout.addLayout(path_layout)

        # Mode selection
        mode_layout = QHBoxLayout()
        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["Delete Small Files", "Delete Duplicate Files"])
        mode_layout.addWidget(QLabel("Mode:"))
        mode_layout.addWidget(self.mode_combo)
        layout.addLayout(mode_layout)

        # Size range for small files
        size_layout = QHBoxLayout()
        self.min_size = QSpinBox()
        self.min_size.setRange(0, 1024 * 1024)  # in KB
        self.min_size.setValue(1)
        self.max_size = QSpinBox()
        self.max_size.setRange(1, 1024 * 1024)  # in KB
        self.max_size.setValue(102400)  # 100 MB
        size_layout.addWidget(QLabel("Min KB:"))
        size_layout.addWidget(self.min_size)
        size_layout.addWidget(QLabel("Max KB:"))
        size_layout.addWidget(self.max_size)
        layout.addLayout(size_layout)

        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.progress_bar.hide()
        layout.addWidget(self.progress_bar)

        # Run button
        self.run_btn = QPushButton("Run Cleaner")
        self.run_btn.clicked.connect(self.run_cleaner)
        layout.addWidget(self.run_btn)

        # Log output
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        layout.addWidget(QLabel("Log:"))
        layout.addWidget(self.log)

        self.setLayout(layout)

    def log_message(self, msg):
        self.log.append(msg)
        self.log.ensureCursorVisible()

    def browse_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Folder")
        if folder:
            self.path_input.setText(folder)

    def on_worker_finished(self, results):
        self.run_btn.setEnabled(True)
        self.progress_bar.hide()

        if isinstance(results, list):
            if len(results) > 0:
                if isinstance(results[0], int):  # Small files deletion
                    self.log_message(f"\n✅ Operation completed. Deleted {results[0]} files.")
                else:  # Duplicate images
                    self.log_message(f"\n✅ Operation completed. Found {len(results)} duplicate files.")

    def on_worker_error(self, error_msg):
        self.log_message(f"\n❌ Error: {error_msg}")
        self.run_btn.setEnabled(True)
        self.progress_bar.hide()
        QMessageBox.critical(self, "Error", f"An error occurred: {error_msg}")

    def run_cleaner(self):
        folder = self.path_input.text().strip()
        if not os.path.exists(folder):
            QMessageBox.warning(self, "Error", "Invalid folder path!")
            return

        # Clear previous log
        self.log.clear()
        
        # Disable button and show progress bar
        self.run_btn.setEnabled(False)
        self.progress_bar.show()
        self.progress_bar.setRange(0, 0)  # Indeterminate progress

        # Create and start worker
        mode = self.mode_combo.currentText()
        self.worker = FileCleanerWorker(
            folder, 
            mode,
            self.min_size.value() if mode == "Delete Small Files" else None,
            self.max_size.value() if mode == "Delete Small Files" else None
        )
        
        # Connect signals
        self.worker.progress.connect(self.log_message)
        self.worker.finished.connect(self.on_worker_finished)
        self.worker.error.connect(self.on_worker_error)
        
        # Start processing
        self.worker.start()


if __name__ == "__main__":
    import sys
    app = QApplication(sys.argv)
    window = FileCleanerApp()
    window.show()
    sys.exit(app.exec())
