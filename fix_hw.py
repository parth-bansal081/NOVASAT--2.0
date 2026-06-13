import sys
import os

path = r'c:\Codes\NOVASAT 2.0\ui\hardware_window.py'
with open(path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

new_lines = []
for i, line in enumerate(lines):
    ln = i + 1
    
    # Fix corrupted f-string and indentation merged line
    if "self.lbl_rf_signal.setStyleSheet(f\"color: {color}; font-we                 if self.stealth_mode_active:" in line:
        new_lines.append('                         self.lbl_rf_signal.setStyleSheet(f"color: {color}; font-weight: bold;")\n')
        new_lines.append('                 \n')
        new_lines.append('                 if self.stealth_mode_active:\n')
        continue

    # Fix corrupted line
    if line.strip() == "ctive = False":
        continue

    # Fix specific indentation at 2860 (Relative to surrounding)
    if "card_ui['icon'].setStyleSheet(\"font-size: 28px; color: #00F2FF;\")" in line and "    card_ui['icon']" in line:
         new_lines.append("                     card_ui['icon'].setStyleSheet(\"font-size: 28px; color: #00F2FF;\")\n")
         continue

    new_lines.append(line)

# Also remove the redundant block at the end (2872+)
final_lines = []
stop_redundant = False
for line in new_lines:
    if "# Middle Cards: CAM and RF (Restoring missed logic)" in line:
        stop_redundant = True
    if stop_redundant and "# Update Comms Panel" in line:
        stop_redundant = False
    
    if not stop_redundant:
        final_lines.append(line)

with open(path, 'w', encoding='utf-8') as f:
    f.writelines(final_lines)
print("FIX APPLIED")
