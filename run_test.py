#!/usr/bin/env python3
import os
import shutil
import subprocess
from pathlib import Path

# Paths
BASE_DIR = Path(__file__).parent.resolve()
CLEAN_SCRIPT = BASE_DIR / 'clean_unrelated.py'
SANDBOX_DIR = BASE_DIR / 'test_sandbox'
OUTPUT_SCRIPT = SANDBOX_DIR / 'delete_unrelated.sh'

def create_mock_project():
    """
    Creates a mock project structure with related (used) and unrelated (unused) files.
    """
    print("Creating mock project structure in test_sandbox/...")
    
    if SANDBOX_DIR.exists():
        shutil.rmtree(SANDBOX_DIR)
        
    SANDBOX_DIR.mkdir(parents=True, exist_ok=True)
    
    # 1. Directories
    (SANDBOX_DIR / 'images').mkdir(exist_ok=True)
    (SANDBOX_DIR / 'fonts').mkdir(exist_ok=True)
    (SANDBOX_DIR / 'unused_dir').mkdir(exist_ok=True)
    
    # 2. Related Files
    # index.html (entrypoint)
    with open(SANDBOX_DIR / 'index.html', 'w', encoding='utf-8') as f:
        f.write("""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>Test App</title>
    <link rel="stylesheet" href="style.css">
</head>
<body>
    <h1>Testing Unused Cleaner</h1>
    <img src="images/logo.png" alt="Logo">
    <a href="about.html">About Page</a>
    <script src="script.js"></script>
</body>
</html>""")

    # style.css (linked from index.html)
    with open(SANDBOX_DIR / 'style.css', 'w', encoding='utf-8') as f:
        f.write("""@import "theme.css";
body {
    background-image: url('images/banner.jpg');
}""")

    # theme.css (imported from style.css)
    with open(SANDBOX_DIR / 'theme.css', 'w', encoding='utf-8') as f:
        f.write("""@font-face {
    font-family: 'TestFont';
    src: url('fonts/test.woff2');
}""")

    # script.js (linked from index.html)
    with open(SANDBOX_DIR / 'script.js', 'w', encoding='utf-8') as f:
        f.write("""import './utils.js';
console.log("Loading module...");
const img = new Image();
img.src = 'images/dynamic_icon.svg';
""")

    # utils.js (imported from script.js)
    with open(SANDBOX_DIR / 'utils.js', 'w', encoding='utf-8') as f:
        f.write("export function helper() { return 42; }")

    # about.html (linked from index.html)
    with open(SANDBOX_DIR / 'about.html', 'w', encoding='utf-8') as f:
        f.write("""<!DOCTYPE html>
<html>
<body>
    <p>About page content</p>
</body>
</html>""")

    # contact.html (an additional entrypoint, not linked from index.html)
    with open(SANDBOX_DIR / 'contact.html', 'w', encoding='utf-8') as f:
        f.write("""<!DOCTYPE html>
<html>
<head>
    <link rel="stylesheet" href="contact.css">
</head>
<body>
    <p>Contact page content</p>
</body>
</html>""")

    # contact.css (linked from contact.html)
    with open(SANDBOX_DIR / 'contact.css', 'w', encoding='utf-8') as f:
        f.write("""body { font-family: sans-serif; src: url('fonts/contact.woff2'); }""")

    # Create empty leaf assets that are used
    for path in [
        'images/logo.png',
        'images/banner.jpg',
        'images/dynamic_icon.svg',
        'fonts/test.woff2',
        'fonts/contact.woff2'
    ]:
        (SANDBOX_DIR / path).touch()
        
    # 3. Unrelated Files (Unused assets that should be flagged for deletion)
    unused_files = [
        'unused_script.js',
        'other_unused.html',
        'images/unused_img.png',
        'unused_dir/unreferenced_file.txt'
    ]
    
    for path in unused_files:
        (SANDBOX_DIR / path).touch()
        
    print(f"Mock project created at: {SANDBOX_DIR}")
    return set(unused_files)


def run_clean_script():
    """
    Executes clean_unrelated.py on the mock project with multiple entry points.
    """
    print("\nRunning clean_unrelated.py script with multiple HTML inputs...")
    cmd = [
        'python3',
        str(CLEAN_SCRIPT),
        '-i', str(SANDBOX_DIR / 'index.html'), str(SANDBOX_DIR / 'contact.html'),
        '-f', str(SANDBOX_DIR),
        '-o', str(OUTPUT_SCRIPT)
    ]
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    print("Script Output:")
    print(result.stdout)
    if result.stderr:
        print("Script Errors:")
        print(result.stderr)
        
    return result.returncode == 0


def verify_generated_script(expected_unused):
    """
    Reads the generated bash script to verify it lists the correct files to delete.
    """
    print("\nVerifying generated bash script...")
    if not OUTPUT_SCRIPT.is_file():
        print("Error: Generated bash script not found!")
        return False
        
    with open(OUTPUT_SCRIPT, 'r', encoding='utf-8') as f:
        content = f.read()
        
    # Parse FILES_TO_DELETE block from bash script
    # Matches elements inside: FILES_TO_DELETE=( ... )
    match = re.search(r'FILES_TO_DELETE=\((.*?)\)', content, re.DOTALL)
    if not match:
        print("Error: Could not locate FILES_TO_DELETE array inside the generated script.")
        return False
        
    # Clean matches and parse paths
    raw_paths = match.group(1).strip().split('\n')
    detected_unused = set()
    for p in raw_paths:
        p = p.strip().strip('"').strip("'")
        if p:
            detected_unused.add(p)
            
    print(f"Expected files to delete: {expected_unused}")
    print(f"Detected files in bash script: {detected_unused}")
    
    if expected_unused == detected_unused:
        print("SUCCESS: The correct set of unused files was identified!")
        return True
    else:
        print("ERROR: Mismatch between expected and detected unused files.")
        return False


def run_dry_run_bash():
    """
    Executes the generated bash script with --dry-run flag.
    """
    print("\nExecuting bash script in Dry Run mode (--dry-run)...")
    cmd = ['bash', str(OUTPUT_SCRIPT), '--dry-run']
    result = subprocess.run(cmd, capture_output=True, text=True)
    print(result.stdout)
    return result.returncode == 0


if __name__ == '__main__':
    import re
    
    # 1. Setup mock environment
    expected_unused = create_mock_project()
    
    # 2. Run Python script
    success = run_clean_script()
    if not success:
        print("Failed to run clean_unrelated.py")
        exit(1)
        
    # 3. Verify correctness of output
    verified = verify_generated_script(expected_unused)
    if not verified:
        exit(1)
        
    # 4. Dry Run Bash Script test
    dry_run_success = run_dry_run_bash()
    if not dry_run_success:
        print("Failed to run the generated bash script dry-run")
        exit(1)
        
    print("\nAll tests completed successfully!")
    print(f"Inspect the test sandbox here: {SANDBOX_DIR}")
    print(f"Inspect the generated script here: {OUTPUT_SCRIPT}")
