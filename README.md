# Unused Web Asset Cleaner (`clean_unrelated.py`)

A clean-up utility designed to recursively scan a web application directory starting from one or more entry HTML files, resolve all linked dependencies (HTML, CSS, JavaScript, images, fonts, and media), and generate a safe bash script to delete any unused (unrelated) files.

It runs entirely using the Python standard library with no external dependencies (like `BeautifulSoup` or `requests`), making it lightweight and highly portable.

---

## Features

- **Recursive Scanning**: Crawls starting from one or more entry HTML pages and follows references recursively.
- **Multi-Format Extraction**:
  - **HTML**: Detects links from `<link>`, `<script>`, `<img>`, `<source>`, `<video>`, `<audio>`, `<embed>`, `<a>`, `<object>` tags, inline `style` attributes, and `<style>` blocks.
  - **CSS**: Extracts `@import` rules and standard `url(...)` declarations (supporting local image backgrounds, fonts, etc.).
  - **JavaScript**: Scans static/dynamic `import` statements, CommonJS `require()`, and extracts potential relative path string literals (e.g., assets fetched dynamically).
- **Path Resolution**: Gracefully handles URL-decoded paths, root-relative directories (resolving paths starting with `/` against the root target folder), and strips query strings (`?v=1.0`) and hash fragments (`#hash`).
- **Safe Deletion Script**: Generates a `delete_unrelated.sh` script containing:
  - `--dry-run` (`-d`) option to preview deletions without affecting any files.
  - Mandatory confirmation prompt (`y/N`) before carrying out deletions.
  - Automated cleanup of empty folders remaining after deletion.
  - Hardcoded absolute paths and directory variables to prevent deletions outside the target path.

---

## How it Works

The utility operates in three main steps:
1. **Dependency Analysis**: It parses the starting entry HTML files. For each file encountered, if it is HTML, CSS, or JS, it parses the content, resolves all referenced paths, and appends new target files to the scan queue.
2. **Directory Comparison**: It gathers all files in the target directory (excluding standard project items like `.git`, `node_modules`, `.DS_Store`, the python tool, and the generated bash script itself).
3. **Difference Calculation**: Files present in the target directory but missing from the resolved dependencies set are flagged as unrelated.

---

## Usage

Run [clean_unrelated.py](file:///unrelated/clean_unrelated.py) with Python 3:

```bash
# Scan starting from a single HTML file
python3 clean_unrelated.py -i index.html -f /path/to/folder

# Scan starting from multiple HTML files
python3 clean_unrelated.py -i index.html about.html contact.html -f /path/to/folder
```

### Options

| Short Flag | Long Flag | Description |
| :--- | :--- | :--- |
| `-i` | `--html` | **Required.** One or more paths to the starting entry HTML files (separated by space). |
| `-f` | `--folder` | **Required.** Path to the target folder containing files to clean. |
| `-o` | `--output` | Optional. Destination path for the generated delete script. Defaults to `delete_unrelated.sh` inside the target folder. |
| `-h` | `--help` | Show the help message and exit. |

### Running the Generated Script

Once generated, run the bash script:

```bash
# Preview what files would be deleted (safe)
bash delete_unrelated.sh --dry-run

# Run the deletion process (will prompt for confirmation)
bash delete_unrelated.sh
```

---

## Implementation Reference

- Main Entrypoint: [main](file:///unrelated/clean_unrelated.py#L326)
- Dependency Scanner: [scan_dependencies](file:///unrelated/clean_unrelated.py#L243)
- HTML Parser: [WebResourceParser](file:///unrelated/clean_unrelated.py#L12)
- Bash Generator: [generate_bash_script](file:///unrelated/clean_unrelated.py#L309)
