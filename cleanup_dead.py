"""Remove dead code block by line numbers"""

with open('backend/app/main.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

print(f"Total lines: {len(lines)}")

# Find line range to delete (lines 807-1195 in 1-indexed, which is 806-1194 in 0-indexed)
# The dead code starts at line 807 (index 806) and ends at 1195 (index 1194 inclusive)
# We keep everything up to and including line 806 (index 805, the section header)
# and from line 1197 (index 1196, the @app.get) onwards

# Find the start of dead code (line after the section header comment block)
dead_start_idx = None
dead_end_idx = None

for i, line in enumerate(lines):
    # Find the section header line (3rd line of the 3-line comment block)
    stripped = line.strip()
    if stripped == '# ══════════════════════════════════════════════════════════════════════════════' and i > 800:
        # Check if this is our target section (not the first occurrence)
        if i < len(lines) - 2:
            next_lines = [lines[j].strip() for j in range(i-2, i+1)]
            if any('QR CODE VERIFICATION' in l for l in next_lines):
                dead_start_idx = i + 1  # Line after this closing ═══ line
                print(f"Found section end at line {i+1}, dead code starts at line {dead_start_idx+1}")

for i in range(len(lines) - 1, -1, -1):
    if '@app.get("/verify/{serial_number}"' in lines[i]:
        dead_end_idx = i
        print(f"Found @app.get verify at line {dead_end_idx+1}")
        break

if dead_start_idx is None or dead_end_idx is None:
    print(f"Could not locate boundaries: start={dead_start_idx}, end={dead_end_idx}")
    # Print around line 804-810 to debug
    for i in range(803, 812):
        print(f"Line {i+1}: {lines[i]!r}")
    exit(1)

print(f"Removing lines {dead_start_idx+1} to {dead_end_idx} (inclusive)")
dead_count = dead_end_idx - dead_start_idx
print(f"Dead lines to remove: {dead_count}")
print(f"First dead line: {lines[dead_start_idx]!r}")
print(f"Last dead line: {lines[dead_end_idx - 1]!r}")

new_lines = lines[:dead_start_idx]
new_lines.append('\n')
new_lines.extend(lines[dead_end_idx:])

with open('backend/app/main.py', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)

print(f"Done! New total: {len(new_lines)} lines (removed {dead_count - 1} dead lines)")
