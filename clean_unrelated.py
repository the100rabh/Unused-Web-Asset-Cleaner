#!/usr/bin/env python3
import os
import sys
import re
import argparse
import urllib.parse
from pathlib import Path
from html.parser import HTMLParser

# Common directories and files to ignore by default
IGNORED_DIRS = {'.git', '.github', '.vscode', 'node_modules', '__pycache__', '.agents', '.gemini'}
IGNORED_FILES = {'.gitignore', '.DS_Store', 'package.json', 'package-lock.json', 'tsconfig.json'}

class WebResourceParser(HTMLParser):
    """
    Custom HTML parser that extracts links to other assets and web pages.
    """
    def __init__(self):
        super().__init__()
        self.links = []
        self.in_style_tag = False
        self.style_data = []

    def handle_starttag(self, tag, attrs):
        attrs_dict = dict(attrs)
        
        # Extract files from standard HTML tags
        if tag == 'link' and 'href' in attrs_dict:
            self.links.append(attrs_dict['href'])
        elif tag in ('script', 'img', 'iframe', 'audio', 'video', 'embed') and 'src' in attrs_dict:
            self.links.append(attrs_dict['src'])
        elif tag == 'source' and 'src' in attrs_dict:
            self.links.append(attrs_dict['src'])
        elif tag == 'a' and 'href' in attrs_dict:
            self.links.append(attrs_dict['href'])
        elif tag == 'object' and 'data' in attrs_dict:
            self.links.append(attrs_dict['data'])
            
        # Parse inline style attribute if present
        if 'style' in attrs_dict:
            self.extract_css_urls(attrs_dict['style'])
            
        # Parse srcset on img/source tags
        if 'srcset' in attrs_dict:
            self.extract_srcset_urls(attrs_dict['srcset'])
            
        # Check if entering a style block
        if tag == 'style':
            self.in_style_tag = True

    def handle_endtag(self, tag):
        if tag == 'style':
            self.in_style_tag = False
            self.extract_css_urls("".join(self.style_data))
            self.style_data = []

    def handle_data(self, data):
        if self.in_style_tag:
            self.style_data.append(data)

    def extract_css_urls(self, css_text):
        # Regex to find url(...) statements in CSS
        urls = re.findall(r'url\(\s*[\'"]?([^\'")]+)[\'"]?\s*\)', css_text)
        self.links.extend(urls)

    def extract_srcset_urls(self, srcset_text):
        # srcset contains comma-separated URLs with descriptors (e.g., "img/pic.jpg 1x, img/pic-2x.jpg 2x")
        parts = srcset_text.split(',')
        for part in parts:
            part = part.strip()
            if part:
                subparts = part.split()
                if subparts:
                    self.links.append(subparts[0])


def sanitize_link(link):
    """
    Sanitizes raw link values by removing query parameters/fragments and decoding URLs.
    Returns None if the link is external/remote.
    """
    link = link.strip()
    if not link:
        return None
        
    # Check for external URLs (http, https, mailto, tel, data, etc.)
    # Ignore Windows drive letters like C:\
    if ':' in link and not link.startswith('file:'):
        parsed = urllib.parse.urlparse(link)
        if parsed.scheme and len(parsed.scheme) > 1:
            return None
            
    if link.startswith('//') or link.startswith('data:'):
        return None
        
    # Remove query string (?...) and hash fragment (#...)
    parsed = urllib.parse.urlparse(link)
    path = urllib.parse.unquote(parsed.path)
    return path


def resolve_path(link, current_file_path, folder_path):
    """
    Resolves a sanitized link path to an absolute Path object.
    Supports root-relative paths (starting with /) relative to the folder_path.
    """
    path_str = sanitize_link(link)
    if not path_str:
        return None
        
    # Root-relative path
    if path_str.startswith('/'):
        resolved = folder_path / path_str.lstrip('/')
    else:
        # Relative to current file's parent directory
        current_dir = current_file_path.parent
        resolved = (current_dir / path_str).resolve()
        
    return resolved


def extract_links_from_css(css_content):
    """
    Extracts referenced paths from CSS contents.
    """
    links = []
    # Match @import "..." and @import '...' (without url())
    import_str_pattern = r'@import\s+[\'"]([^\'"]+)[\'"]'
    links.extend(re.findall(import_str_pattern, css_content))
    
    # Match url(...)
    url_pattern = r'url\(\s*[\'"]?([^\'")]+)[\'"]?\s*\)'
    links.extend(re.findall(url_pattern, css_content))
    
    return list(set(links))


def extract_links_from_js(js_content):
    """
    Extracts referenced paths from JS contents using heuristics.
    Looks for string literals that appear to be local relative paths or files.
    """
    links = []
    # Match single, double, and template literal strings in JS
    string_pattern = r'\'([^\'\\]*(?:\\.[^\'\\]*)*)\'|"([^"\\]*(?:\\.[^"\\]*)*)"|`([^`\\]*(?:\\.[^`\\]*)*)`'
    matches = re.findall(string_pattern, js_content)
    
    known_extensions = {
        '.html', '.htm', '.css', '.js', '.mjs', '.cjs', '.ts', '.json',
        '.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp', '.ico',
        '.woff', '.woff2', '.eot', '.ttf', '.otf',
        '.mp4', '.webm', '.ogg', '.mp3', '.wav'
    }
    
    for m in matches:
        val = m[0] or m[1] or m[2]
        if not val:
            continue
        
        val_clean = val.strip()
        if not val_clean:
            continue
            
        is_path = False
        if val_clean.startswith(('./', '../')):
            is_path = True
        elif val_clean.startswith('/') and not val_clean.startswith('//'):
            is_path = True
        else:
            # Check if it looks like a filename with a web-related extension
            # Strip query params or hash fragments
            stripped_val = val_clean.split('?')[0].split('#')[0]
            _, ext = os.path.splitext(stripped_val)
            if ext.lower() in known_extensions:
                is_path = True
                
        if is_path:
            links.append(val_clean)
            
    return list(set(links))


def read_file_content(path):
    """
    Reads file content with multiple encoding fallbacks.
    """
    for encoding in ('utf-8', 'latin-1', 'utf-16'):
        try:
            with open(path, 'r', encoding=encoding) as f:
                return f.read()
        except UnicodeDecodeError:
            continue
        except Exception as e:
            print(f"Warning: Could not read file {path}: {e}")
            return None
    print(f"Warning: Could not decode file {path} with common encodings.")
    return None


def is_subpath(path, parent):
    """
    Checks if path is inside parent directory.
    """
    try:
        path = Path(path).resolve()
        parent = Path(parent).resolve()
        return parent in path.parents or path == parent
    except Exception:
        return False


def scan_dependencies(start_html_files, folder_path):
    """
    Recursively scans the starting HTML files and all referenced files to compile
    a set of all reachable files.
    """
    folder_path = Path(folder_path).resolve()
    
    pending = []
    visited = set()
    used_files = set()
    
    for html_file in start_html_files:
        html_path = Path(html_file).resolve()
        if not html_path.is_file():
            raise FileNotFoundError(f"Starting HTML file not found: {html_path}")
        pending.append(html_path)
        visited.add(html_path)
        used_files.add(html_path)
        print(f"Starting recursive scan from: {html_path}")
    
    while pending:
        current_file = pending.pop(0)
        ext = current_file.suffix.lower()
        
        # Only parse HTML, CSS, and JS files for references
        if ext in ('.html', '.htm'):
            content = read_file_content(current_file)
            if content is None:
                continue
            parser = WebResourceParser()
            try:
                parser.feed(content)
            except Exception as e:
                print(f"Warning: HTML parsing failed for {current_file}: {e}")
                continue
                
            extracted_links = parser.links
        elif ext == '.css':
            content = read_file_content(current_file)
            if content is None:
                continue
            extracted_links = extract_links_from_css(content)
        elif ext in ('.js', '.mjs', '.cjs', '.ts'):
            content = read_file_content(current_file)
            if content is None:
                continue
            extracted_links = extract_links_from_js(content)
        else:
            # Other file types (images, fonts, etc.) do not get scanned for links
            continue
            
        # Resolve extracted links
        for link in extracted_links:
            resolved = resolve_path(link, current_file, folder_path)
            if not resolved:
                continue
                
            if resolved.is_file():
                # Add to used files if it's within the target folder
                if is_subpath(resolved, folder_path):
                    used_files.add(resolved)
                    
                # Queue for recursive scanning if we haven't visited it yet
                if resolved not in visited:
                    visited.add(resolved)
                    # Only queue files that might contain further links (HTML, CSS, JS)
                    resolved_ext = resolved.suffix.lower()
                    if resolved_ext in ('.html', '.htm', '.css', '.js', '.mjs', '.cjs', '.ts'):
                        pending.append(resolved)
            else:
                # File referenced but does not exist on disk
                pass
                
    return used_files


def get_all_files(folder_path):
    """
    Finds all files in the folder_path, excluding hidden/ignored folders and files.
    """
    folder_path = Path(folder_path).resolve()
    all_files = []
    for root, dirs, files in os.walk(folder_path):
        # Exclude hidden directories and explicitly ignored directories
        dirs[:] = [d for d in dirs if not d.startswith('.') and d not in IGNORED_DIRS]
        
        for file in files:
            # Exclude hidden files and explicitly ignored files
            if file.startswith('.') or file in IGNORED_FILES:
                continue
            all_files.append(Path(root) / file)
    return all_files


def generate_bash_script(unrelated_files, folder_path, output_path):
    """
    Generates a safe bash script that lists unused files, prompts user confirmation,
    and deletes them.
    """
    folder_path = Path(folder_path).resolve()
    output_path = Path(output_path).resolve()
    
    # Sort files by relative path for clean printing
    relative_files = sorted([str(f.relative_to(folder_path)) for f in unrelated_files])
    
    files_array_content = "\n".join(f'    "{f}"' for f in relative_files)
    
    script_template = f"""#!/bin/bash
# Generated by clean_unrelated.py
# Target Directory: {folder_path}
# Number of files to delete: {len(relative_files)}

set -euo pipefail

# Store target directory and files to delete
BASE_DIR="{folder_path}"

FILES_TO_DELETE=(
{files_array_content}
)

TOTAL_FILES=${{#FILES_TO_DELETE[@]}}

if [ "$TOTAL_FILES" -eq 0 ]; then
    echo "No unrelated files to delete."
    exit 0
fi

DRY_RUN=false

# Parse command line options
for arg in "$@"; do
    case $arg in
        -d|--dry-run)
            DRY_RUN=true
            shift
            ;;
        -h|--help)
            echo "Usage: $0 [options]"
            echo "Options:"
            echo "  -d, --dry-run    Only show files that would be deleted, do not delete them"
            echo "  -h, --help       Show this help message"
            exit 0
            ;;
    esac
done

if [ "$DRY_RUN" = true ]; then
    echo "=== DRY RUN: The following $TOTAL_FILES files would be deleted ==="
    for file in "${{FILES_TO_DELETE[@]}}"; do
        echo "  [DRY-RUN] $file"
    done
    exit 0
fi

echo "The following $TOTAL_FILES files are unrelated and will be DELETED:"
for file in "${{FILES_TO_DELETE[@]}}"; do
    echo "  $file"
done

echo ""
read -p "Are you sure you want to permanently delete these $TOTAL_FILES files? (y/N): " confirm

if [[ "$confirm" =~ ^[Yy](es)?$ ]]; then
    echo "Deleting files..."
    for file in "${{FILES_TO_DELETE[@]}}"; do
        full_path="$BASE_DIR/$file"
        if [ -f "$full_path" ]; then
            rm "$full_path"
            echo "  Deleted: $file"
        elif [ -d "$full_path" ]; then
            rm -rf "$full_path"
            echo "  Deleted directory: $file"
        else
            echo "  Not found: $file"
        fi
    done
    
    # Clean up empty subdirectories
    echo "Cleaning up empty directories..."
    find "$BASE_DIR" -type d -empty -delete 2>/dev/null || true
    echo "Done!"
else
    echo "Deletion cancelled."
fi
"""
    
    # Write the script
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(script_template)
        
    # Make script executable
    try:
        os.chmod(output_path, 0o755)
    except Exception as e:
        print(f"Warning: Could not set executable permission on {output_path}: {e}")


def main():
    parser = argparse.ArgumentParser(
        description="Scan dependencies of HTML files and generate a bash script to delete unused files in a folder."
    )
    parser.add_argument(
        '-i', '--html', required=True, nargs='+',
        help="Path(s) to the starting HTML file(s)."
    )
    parser.add_argument(
        '-f', '--folder', required=True,
        help="Path to the folder containing files to clean."
    )
    parser.add_argument(
        '-o', '--output',
        help="Path where the output bash script will be written. Defaults to 'delete_unrelated.sh' inside the folder."
    )
    
    args = parser.parse_args()
    
    html_files = [Path(p).resolve() for p in args.html]
    folder_path = Path(args.folder).resolve()
    
    for html_file in html_files:
        if not html_file.is_file():
            print(f"Error: HTML file does not exist: {html_file}", file=sys.stderr)
            sys.exit(1)
        
    if not folder_path.is_dir():
        print(f"Error: Folder path does not exist or is not a directory: {folder_path}", file=sys.stderr)
        sys.exit(1)
        
    # Default output path
    if args.output:
        output_script = Path(args.output).resolve()
    else:
        output_script = folder_path / 'delete_unrelated.sh'
        
    # Find all used files recursively
    try:
        used_files = scan_dependencies(html_files, folder_path)
    except Exception as e:
        print(f"Error scanning dependencies: {e}", file=sys.stderr)
        sys.exit(1)
        
    # Find all physical files inside the target folder
    all_files = get_all_files(folder_path)
    
    # Exclude this tool itself, and the output bash script itself from deletion list
    self_path = Path(__file__).resolve()
    
    unrelated_files = []
    for file in all_files:
        if file.resolve() == self_path:
            continue
        if file.resolve() == output_script:
            continue
        if file not in used_files:
            unrelated_files.append(file)
            
    print(f"\nScan Summary:")
    print(f"  Total files in folder: {len(all_files)}")
    print(f"  Files kept (used):     {len(used_files)}")
    print(f"  Unrelated files:       {len(unrelated_files)}")
    
    generate_bash_script(unrelated_files, folder_path, output_script)
    print(f"\nSuccess! Bash script generated at: {output_script}")


if __name__ == '__main__':
    main()
