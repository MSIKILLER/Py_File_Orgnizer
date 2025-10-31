import sys
from PyQt6.QtWidgets import QApplication
from file_cleaner_gui import FileCleanerGUI

def main():
    app = QApplication(sys.argv)
    window = FileCleanerGUI()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
