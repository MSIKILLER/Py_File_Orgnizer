# 🧹 File Cleaner Tool

A PyQt6-based GUI application for finding and removing duplicate files, with special support for image deduplication using perceptual hashing.

## ✨ Features

- **Multiple Cleaning Modes**
  - 🔍 Find & Delete Duplicate Images (by content)
    - Smart Detection: Finds similar/resized/compressed images
    - Strict Detection: Exact pixel matches only
  - 📁 Delete Duplicate Files (by name)
  - 📏 Delete Small Files (with size range)

- **User Interface**
  - 🎨 4 Color Themes: Blue Ocean, Forest Green, Purple Dream, Dark Mode
  - 📊 Progress Bar for all operations
    - Live progress during image scanning
    - Progress during file deletion
  - 📝 Activity Log with color-coded messages
  - ⏸️ Cancel button for long operations

## 🚀 Quick Start

1. Install dependencies:

```powershell
python -m pip install -r "e:\New folder (3)\requirements.txt"
```

2. Run the app:

```powershell
python -u "e:\New folder (3)\main.py"
```

3. For long runs, capture output to a log and follow live:

```powershell
python -u "e:\New folder (3)\main.py" *> "e:\New folder (3)\run.log"
Get-Content "e:\New folder (3)\run.log" -Wait -Tail 200
```

## 📋 Usage Guide

1. **Launch & Select Mode**
   - Start the app
   - Choose cleaning mode from the dropdown
   - For image duplicates, select Smart/Strict detection

2. **Select Folder**
   - Click "Browse" or type path
   - App validates folder access

3. **Configure Options**
   - For Small Files: Set min/max size
   - For Image Duplicates: Choose detection method

4. **Start Operation**
   - Click "Start Cleaning"
   - Progress bar shows:
     - Scanning progress (0-100%)
     - File deletion progress
   - Activity Log shows real-time updates

5. **Review & Confirm**
   - For duplicates, review the found items
   - Confirm deletion in the popup dialog
   - Watch progress during deletion

## 🎯 Progress Tracking

The app shows progress in three ways:
1. Progress Bar (percentage complete)
2. Activity Log (detailed steps)
3. Status Messages (operation stage)

Progress is shown for:
- 🔍 Image scanning/hashing
- 📊 Duplicate detection
- 🗑️ File deletion operations

## 🎨 Theme Support

Switch themes any time via the dropdown:
- **Blue Ocean**: Professional light theme
- **Forest Green**: Nature-inspired
- **Purple Dream**: Creative/modern
- **Dark Mode**: Reduced eye strain

## ⚙️ Technical Details

**Files**:
- `main.py`: Application entry point
- `file_cleaner.py`: Core processing logic
- `file_cleaner_gui.py`: PyQt6 GUI interface

**Key Classes**:
- `FileCleanerGUI`: Main window and UI logic
- `ImageProcessingThread`: Background processing
- `FileCleaner`: Core duplicate detection

**Progress System**:
- Uses QProgressBar for visual feedback
- ThreadPoolExecutor for background processing
- QThread for UI responsiveness
- Signal/slot system for updates

## 🔧 Troubleshooting

1. **UI Not Responding**
   - Check terminal for errors
   - Ensure running via `main.py`
   - Monitor `run.log` for details

2. **Progress Bar Issues**
   - Look for "[UI]" messages in log
   - Check Activity Log scrolling
   - Verify folder permissions

3. **Unicode Filename Issues**
   - App handles UTF-8 encoding
   - Check log file encoding
   - Use `-u` flag when running

4. **Memory Usage**
   - Default batch size: 20 images
   - Adjust in code if needed
   - Cancel operation if needed

## 📦 Dependencies

- PyQt6: GUI framework
- Pillow: Image processing
- imagehash: Perceptual hashing

See `requirements.txt` for versions.

## 🤝 Contributing

To contribute:
1. Fork the repository
2. Create a feature branch
3. Add/update tests
4. Submit pull request

## 📜 License

Open source - free to use and modify.

