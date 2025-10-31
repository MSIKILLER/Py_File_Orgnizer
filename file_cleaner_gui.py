from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QPushButton, QLabel, QFileDialog,
    QLineEdit, QTextEdit, QHBoxLayout, QComboBox, QSpinBox, QMessageBox,
    QFrame, QSizePolicy, QProgressBar
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QFont, QPalette, QColor

class ImageProcessingThread(QThread):
    """Thread for processing images to keep UI responsive"""
    progress_update = pyqtSignal(str)  # For log messages
    progress_value = pyqtSignal(int)   # For progress bar updates
    total_files = pyqtSignal(int)      # For setting total files count
    finished = pyqtSignal(list)        # For results

    def __init__(self, cleaner, directory, use_perceptual):
        super().__init__()
        self.cleaner = cleaner
        self.directory = directory
        self.use_perceptual = use_perceptual
        self.cancelled = False

    def progress_handler(self, msg):
        """Handle progress updates from the cleaner"""
        if not self.cancelled:
            self.progress_update.emit(msg)
            QApplication.processEvents()  # Keep UI responsive

    def run(self):
        try:
            if self.cancelled:
                return

            # Set up progress handling
            original_callback = self.cleaner.log_callback
            self.cleaner.log_callback = self.progress_handler
            # Wire numeric progress callback so FileCleaner can report processed/total
            emitted_total = False
            def _progress_cb(processed, total):
                nonlocal emitted_total
                try:
                    # Emit total_files once at start
                    if not emitted_total:
                        self.total_files.emit(total)
                        emitted_total = True
                except Exception:
                    pass
                try:
                    self.progress_value.emit(processed)
                except Exception:
                    pass

            original_progress_cb = getattr(self.cleaner, 'progress_callback', None)
            self.cleaner.progress_callback = _progress_cb
            
            self.progress_update.emit("🔍 Starting image analysis...")
            
            # Process images with smaller batch size for responsiveness
            try:
                result = self.cleaner.find_duplicate_images(
                    self.directory, 
                    self.use_perceptual,
                    chunk_size=20  # Smaller chunks for better UI updates
                )
            except Exception as e:
                self.progress_update.emit(f"❌ Error during image analysis: {str(e)}")
                self.finished.emit([])
                return
            
            # Restore original callback
            self.cleaner.log_callback = original_callback
            # Restore numeric progress callback
            if original_progress_cb is not None:
                self.cleaner.progress_callback = original_progress_cb
            elif hasattr(self.cleaner, 'progress_callback'):
                delattr(self.cleaner, 'progress_callback')
            
            if not self.cancelled:
                # Emit results
                self.finished.emit(result)
            else:
                self.finished.emit([])
                
        except Exception as e:
            self.progress_update.emit(f"⚠️ Error: {str(e)}")
            self.finished.emit([])
import os
from file_cleaner import FileCleaner

class FileCleanerGUI(QWidget):
    # Define color themes
    THEMES = {
        "Blue Ocean": {
            "primary": "#0078D4",
            "primary_hover": "#106EBE",
            "background": "#F0F8FF",
            "card_bg": "#FFFFFF",
            "text": "#2C3E50",
            "border": "#B3E0FF"
        },
        "Forest Green": {
            "primary": "#2E7D32",
            "primary_hover": "#1B5E20",
            "background": "#F1F8E9",
            "card_bg": "#FFFFFF",
            "text": "#1B5E20",
            "border": "#A5D6A7"
        },
        "Purple Dream": {
            "primary": "#7B1FA2",
            "primary_hover": "#6A1B9A",
            "background": "#F3E5F5",
            "card_bg": "#FFFFFF",
            "text": "#4A148C",
            "border": "#E1BEE7"
        },
        "Dark Mode": {
            "primary": "#BB86FC",
            "primary_hover": "#3700B3",
            "background": "#121212",
            "card_bg": "#1E1E1E",
            "text": "#FFFFFF",
            "border": "#333333"
        }
    }

    def __init__(self):
        super().__init__()
        self.cleaner = FileCleaner(self.log_message)
        self.current_theme = "Blue Ocean"
        self.init_ui()

    def init_ui(self):
        """Initialize the user interface"""
        self.setWindowTitle("🧹 File Cleaner Tool")
        self.setGeometry(200, 200, 800, 600)
        
        # Create main widget with background
        main_widget = QWidget()
        main_widget.setObjectName("mainWidget")
        
        # Initialize progress bar (hidden by default)
        self.progress_bar = QProgressBar()
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                border: 2px solid #CCCCCC;
                border-radius: 5px;
                text-align: center;
                height: 25px;
            }
            QProgressBar::chunk {
                background-color: #0078D4;
                border-radius: 3px;
            }
        """)
        self.progress_bar.hide()
        
        # Initialize cancel button (hidden by default)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self.cancel_processing)
        self.cancel_button.hide()
        
        # Flag for cancellation
        self.processing_cancelled = False
        
        # Create main layout
        layout = QVBoxLayout()
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # Add header with title and theme selector
        header_layout = QHBoxLayout()
        
        # Add title
        title = QLabel("🧹 File Cleaner Tool")
        title.setFont(QFont("Arial", 20, QFont.Weight.Bold))
        title.setAlignment(Qt.AlignmentFlag.AlignLeft)
        header_layout.addWidget(title)
        
        # Add theme selector
        theme_layout = QHBoxLayout()
        theme_label = QLabel("🎨 Theme:")
        theme_label.setFont(QFont("Arial", 11))
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(self.THEMES.keys())
        self.theme_combo.setCurrentText(self.current_theme)
        self.theme_combo.currentTextChanged.connect(self.apply_theme)
        
        theme_layout.addWidget(theme_label)
        theme_layout.addWidget(self.theme_combo)
        theme_layout.setAlignment(Qt.AlignmentFlag.AlignRight)
        header_layout.addStretch()
        header_layout.addLayout(theme_layout)
        
        layout.addLayout(header_layout)
        
        # Add separator
        self._add_separator(layout)
        
        # Add separator after header
        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.HLine)
        separator.setFrameShadow(QFrame.Shadow.Sunken)
        layout.addWidget(separator)
        
        # Add UI components
        self._setup_folder_selection(layout)
        self._setup_mode_selection(layout)
        self._setup_size_range(layout)
        self._setup_run_button(layout)
        
        # Add progress section
        progress_layout = QHBoxLayout()
        progress_layout.addWidget(self.progress_bar)
        progress_layout.addWidget(self.cancel_button)
        layout.addLayout(progress_layout)
        
        self._setup_log_output(layout)
        
        main_widget.setLayout(layout)
        main_layout = QVBoxLayout()
        main_layout.addWidget(main_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        self.setLayout(main_layout)
        
        # Store run button reference
        self.run_button = self.findChild(QPushButton, "run_button")
        
        # Initial visibility of options
        self._update_mode_options()
        
        # Apply initial theme
        self.apply_theme(self.current_theme)

    def _add_separator(self, layout):
        """Add a horizontal separator line"""
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFrameShadow(QFrame.Shadow.Sunken)
        layout.addWidget(line)

    def _setup_folder_selection(self, layout):
        """Setup the folder selection section"""
        group = QFrame()
        group.setStyleSheet("QFrame { background-color: #F5F5F5; padding: 10px; border-radius: 8px; }")
        group_layout = QVBoxLayout()
        
        # Add section title
        title = QLabel("📂 Select Folder")
        title.setFont(QFont("Arial", 12, QFont.Weight.Bold))
        group_layout.addWidget(title)
        
        path_layout = QHBoxLayout()
        self.path_input = QLineEdit()
        self.path_input.setPlaceholderText("Choose a folder to clean...")
        browse_btn = QPushButton("Browse")
        browse_btn.setIcon(self.style().standardIcon(self.style().StandardPixmap.SP_DialogOpenButton))
        browse_btn.clicked.connect(self.browse_folder)
        path_layout.addWidget(self.path_input)
        path_layout.addWidget(browse_btn)
        
        group_layout.addLayout(path_layout)
        group.setLayout(group_layout)
        layout.addWidget(group)

    def _setup_mode_selection(self, layout):
        """Setup the mode selection section"""
        group = QFrame()
        group.setStyleSheet("QFrame { background-color: #F5F5F5; padding: 10px; border-radius: 8px; }")
        group_layout = QVBoxLayout()
        
        # Add section title
        title = QLabel("🔧 Clean Mode")
        title.setFont(QFont("Arial", 12, QFont.Weight.Bold))
        group_layout.addWidget(title)
        
        mode_layout = QHBoxLayout()
        self.mode_combo = QComboBox()
        self.mode_combo.addItems([
            "Delete Small Files",
            "Delete Duplicate Files (by name)",
            "Find & Delete Duplicate Images (by content) 🔍"
        ])
        # Set default to image duplicate detection
        self.mode_combo.setCurrentText("Find & Delete Duplicate Images (by content) 🔍")
        self.mode_combo.currentTextChanged.connect(self._update_mode_options)
        mode_layout.addWidget(self.mode_combo)
        
        # Add options for image duplicate detection
        self.image_match_combo = QComboBox()
        self.image_match_combo.addItems([
            "Smart Detection (finds similar/resized/compressed)",
            "Strict Detection (exact pixel matches only)"
        ])
        self.image_match_combo.setVisible(False)
        mode_layout.addWidget(self.image_match_combo)
        mode_layout.addStretch()
        
        group_layout.addLayout(mode_layout)
        group.setLayout(group_layout)
        layout.addWidget(group)

    def _setup_size_range(self, layout):
        """Setup the size range section"""
        self.size_group = QFrame()
        self.size_group.setStyleSheet("QFrame { background-color: #F5F5F5; padding: 10px; border-radius: 8px; }")
        group_layout = QVBoxLayout()
        
        # Add section title
        title = QLabel("📏 Size Range")
        title.setFont(QFont("Arial", 12, QFont.Weight.Bold))
        group_layout.addWidget(title)
        
        size_layout = QHBoxLayout()
        self.min_size = QSpinBox()
        self.min_size.setRange(0, 1024 * 1024)  # in KB
        self.min_size.setValue(1)
        self.min_size.setSuffix(" KB")
        
        self.max_size = QSpinBox()
        self.max_size.setRange(1, 1024 * 1024)  # in KB
        self.max_size.setValue(102400)  # 100 MB
        self.max_size.setSuffix(" KB")
        
        size_layout.addWidget(QLabel("Min:"))
        size_layout.addWidget(self.min_size)
        size_layout.addWidget(QLabel("Max:"))
        size_layout.addWidget(self.max_size)
        size_layout.addStretch()
        
        group_layout.addLayout(size_layout)
        self.size_group.setLayout(group_layout)
        layout.addWidget(self.size_group)

    def _setup_run_button(self, layout):
        """Setup the run button"""
        run_btn = QPushButton("🚀 Start Cleaning")
        run_btn.setFont(QFont("Arial", 12))
        run_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        run_btn.clicked.connect(self.run_cleaner)
        
        btn_layout = QHBoxLayout()
        btn_layout.addWidget(run_btn)
        btn_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addLayout(btn_layout)

    def _setup_log_output(self, layout):
        """Setup the log output section"""
        group = QFrame()
        group.setStyleSheet("QFrame { background-color: #F5F5F5; padding: 10px; border-radius: 8px; }")
        group_layout = QVBoxLayout()
        
        # Add section title
        title = QLabel("📝 Activity Log")
        title.setFont(QFont("Arial", 12, QFont.Weight.Bold))
        group_layout.addWidget(title)
        
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setStyleSheet("QTextEdit { background-color: white; }")
        self.log.setMinimumHeight(150)
        group_layout.addWidget(self.log)
        
        group.setLayout(group_layout)
        layout.addWidget(group)
        
    def _update_mode_options(self):
        """Update visibility of options based on selected mode"""
        mode = self.mode_combo.currentText()
        self.size_group.setVisible(mode == "Delete Small Files")
        self.image_match_combo.setVisible(mode == "Delete Duplicate Images (by content)")

    def apply_theme(self, theme_name=None):
        """Apply the selected theme to the application"""
        if theme_name is None:
            theme_name = self.theme_combo.currentText()
        
        self.current_theme = theme_name
        theme = self.THEMES[theme_name]
        
        # Create the stylesheet
        self.setStyleSheet(f"""
            QWidget {{
                font-size: 11pt;
                color: {theme['text']};
            }}
            
            QWidget#mainWidget {{
                background-color: {theme['background']};
            }}
            
            QPushButton {{
                padding: 8px 15px;
                background-color: {theme['primary']};
                color: {'#FFFFFF' if theme_name != 'Dark Mode' else '#000000'};
                border: none;
                border-radius: 4px;
                min-width: 100px;
            }}
            
            QPushButton:hover {{
                background-color: {theme['primary_hover']};
            }}
            
            QLineEdit, QComboBox, QSpinBox {{
                padding: 8px;
                background-color: {theme['card_bg']};
                border: 2px solid {theme['border']};
                border-radius: 4px;
                color: {theme['text']};
            }}
            
            QTextEdit {{
                background-color: {theme['card_bg']};
                border: 2px solid {theme['border']};
                border-radius: 4px;
                color: {theme['text']};
                padding: 8px;
            }}
            
            QFrame {{
                background-color: {theme['card_bg']};
                border: 1px solid {theme['border']};
                border-radius: 8px;
            }}
            
            QComboBox::drop-down {{
                border: none;
            }}
            
            QComboBox::down-arrow {{
                image: url(down_arrow.png);
                width: 12px;
                height: 12px;
            }}
            
            QLabel {{
                color: {theme['text']};
            }}
        """)
        
        # Update all frames
        for frame in self.findChildren(QFrame):
            frame.setStyleSheet(f"""
                QFrame {{
                    background-color: {theme['card_bg']};
                    border: 1px solid {theme['border']};
                    border-radius: 8px;
                    padding: 15px;
                }}
            """)

    def log_message(self, msg: str):
        """Add a message to the log window"""
        # Set text color based on message type
        if "⚠️" in msg:
            self.log.setTextColor(QColor("#FFA500"))  # Orange for warnings
        elif "✅" in msg:
            self.log.setTextColor(QColor("#008000"))  # Green for success
        elif "🗑️" in msg:
            self.log.setTextColor(QColor("#0078D4"))  # Blue for deletions
        else:
            self.log.setTextColor(QColor("#000000"))  # Black for normal messages
            
        # Append message but avoid forcing scroll if user is reading earlier entries.
        # If the user hasn't scrolled up (cursor at end), auto-scroll; otherwise preserve view.
        at_bottom = False
        try:
            # QTextEdit: check if vertical scrollbar is at maximum
            sb = self.log.verticalScrollBar()
            at_bottom = sb.value() == sb.maximum()
        except Exception:
            at_bottom = True

        self.log.append(msg)
        if at_bottom:
            try:
                self.log.ensureCursorVisible()
            except Exception:
                pass

    def browse_folder(self):
        """Open folder selection dialog"""
        folder = QFileDialog.getExistingDirectory(
            self,
            "Select Folder to Clean",
            "",
            QFileDialog.Option.ShowDirsOnly | QFileDialog.Option.DontResolveSymlinks
        )
        if folder:
            self.path_input.setText(folder)

    def run_cleaner(self):
        """Execute the selected cleaning operation"""
        folder = self.path_input.text().strip()
        if not folder:
            QMessageBox.warning(
                self,
                "Missing Folder",
                "Please select a folder to clean!",
                QMessageBox.StandardButton.Ok
            )
            return
            
        # Validate folder exists and is accessible
        try:
            if not os.path.exists(folder):
                QMessageBox.warning(
                    self,
                    "Invalid Folder",
                    "The selected folder does not exist!",
                    QMessageBox.StandardButton.Ok
                )
                return
                
            # Test folder access
            test_file = os.path.join(folder, "test_access.tmp")
            try:
                with open(test_file, 'w') as f:
                    f.write('test')
                os.remove(test_file)
            except Exception:
                QMessageBox.warning(
                    self,
                    "Access Error",
                    "Cannot write to the selected folder. Please check permissions.",
                    QMessageBox.StandardButton.Ok
                )
                return
        except Exception as e:
            QMessageBox.warning(
                self,
                "Folder Error",
                f"Error accessing folder: {str(e)}",
                QMessageBox.StandardButton.Ok
            )
            return
            
        if not os.path.exists(folder):
            QMessageBox.warning(
                self,
                "Invalid Path",
                "The selected folder does not exist!",
                QMessageBox.StandardButton.Ok
            )
            return

        # Clear previous log
        self.log.clear()
        
        # Add header to log
        self.log.append("🚀 Starting cleaning operation...")
        self.log.append(f"📂 Target folder: {folder}")
        self.log.append("=" * 50)

        mode = self.mode_combo.currentText()
        mode_lower = mode.lower()

        # Flexible matching because labels may vary (near-identical strings)
        if "small files" in mode_lower:
            min_size = self.min_size.value()
            max_size = self.max_size.value()
            if min_size >= max_size:
                QMessageBox.warning(
                    self,
                    "Invalid Size Range",
                    "Maximum size must be greater than minimum size!",
                    QMessageBox.StandardButton.Ok
                )
                return
            self.cleaner.delete_small_files(folder, min_size, max_size)

        elif "by name" in mode_lower or "duplicate files (by name)" in mode_lower:
            self.cleaner.delete_numbered_duplicates(folder)

        elif "duplicate image" in mode_lower or "duplicate images" in mode_lower or "by content" in mode_lower:
            # Show warning about the operation
            response = QMessageBox.warning(
                self,
                "Image Analysis Warning",
                "This operation will analyze all images in the folder and delete duplicates, "
                "keeping the first occurrence of each image. This process:\n\n"
                "1. Cannot be undone\n"
                "2. May take some time for large folders\n"
                "3. Will delete duplicates permanently\n\n"
                "Do you want to continue?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )

            if response == QMessageBox.StandardButton.Yes:
                use_perceptual = self.image_match_combo.currentIndex() == 0

                # Clear log and prepare interface
                self.log.clear()
                self.processing_cancelled = False
                self.disable_interface()

                # Show progress bar and cancel button
                self.progress_bar.setValue(0)
                self.progress_bar.show()
                self.cancel_button.show()

                # Create and start processing thread
                self.processing_thread = ImageProcessingThread(
                    self.cleaner, folder, use_perceptual
                )

                # Connect signals
                self.processing_thread.progress_update.connect(self.log_message)
                self.processing_thread.progress_value.connect(self.update_progress)
                self.processing_thread.total_files.connect(self.setup_progress_bar)
                self.processing_thread.finished.connect(self.handle_duplicates_found)

                # Start processing
                self.processing_thread.start()
    
    def disable_interface(self):
        """Disable interface elements during processing"""
        self.path_input.setEnabled(False)
        self.mode_combo.setEnabled(False)
        self.image_match_combo.setEnabled(False)
        for button in self.findChildren(QPushButton):
            button.setEnabled(False)
    
    def enable_interface(self):
        """Re-enable interface elements after processing"""
        self.path_input.setEnabled(True)
        self.mode_combo.setEnabled(True)
        self.image_match_combo.setEnabled(True)
        for button in self.findChildren(QPushButton):
            button.setEnabled(True)
    
    def setup_progress_bar(self, total):
        """Initialize the progress bar with total files"""
        # Show percent text and set format
        try:
            self.progress_bar.setTextVisible(True)
            self.progress_bar.setFormat("%p%")
        except Exception:
            pass
        # Guard against invalid totals
        try:
            total_int = int(total) if total is not None else 0
        except Exception:
            total_int = 0
        if total_int < 0:
            total_int = 0
        # Never set a zero-range QProgressBar which can cause issues; use 1 as max if unknown
        if total_int == 0:
            total_int = 1
        self.progress_bar.setRange(0, total_int)
        self.progress_bar.setValue(0)
        # Debug log for UI
        self.log_message(f"[UI] Progress bar initialized: total={total}")
        
    def update_progress(self, value):
        """Update the progress bar value"""
        try:
            # Clamp value into current progress range
            try:
                v = int(value)
            except Exception:
                v = 0
            lo = self.progress_bar.minimum()
            hi = self.progress_bar.maximum()
            if v < lo:
                v = lo
            if hi >= lo and v > hi:
                v = hi
            self.progress_bar.setValue(v)
        except Exception:
            pass
        # Debug log for UI updates
        try:
            self.log_message(f"[UI] Progress update: value={value}")
        except Exception:
            pass
        QApplication.processEvents()  # Keep UI responsive
        
    def cancel_processing(self):
        """Cancel the current processing operation"""
        if hasattr(self, 'processing_thread') and self.processing_thread.isRunning():
            self.processing_cancelled = True
            self.processing_thread.cancelled = True
            self.log_message("⚠️ Cancelling operation... Please wait...")
            self.cancel_button.setEnabled(False)
            
    def handle_duplicates_found(self, duplicates):
        """Handle the results from the image processing thread"""
        self.enable_interface()
        self.progress_bar.hide()
        self.cancel_button.hide()
        
        if self.processing_cancelled:
            self.log_message("❌ Operation cancelled by user")
            return
            
        if not duplicates:
            self.log_message("✅ No duplicates found!")
            return
            
        # Ask user before deleting
        response = QMessageBox.question(
            self,
            "Confirm Deletion",
            f"Found {len(duplicates)} duplicate images.\nDo you want to delete them?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        
        if response == QMessageBox.StandardButton.Yes:
            deleted_count = 0
            for dup in duplicates:
                try:
                    os.remove(dup)
                    self.log_message(f"🗑️ Deleted duplicate: {os.path.basename(dup)}")
                    deleted_count += 1
                except Exception as e:
                    self.log_message(f"⚠️ Could not delete {os.path.basename(dup)}: {e}")
            
            self.log_message(f"✅ Done. Deleted {deleted_count} duplicate images.")
