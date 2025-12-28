#!/bin/bash
# Install xtb command globally

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_DIR="$HOME/.local/bin"
WRAPPER="$TARGET_DIR/xtb"

# Create bin directory if it doesn't exist
mkdir -p "$TARGET_DIR"

# Create wrapper script that finds the project directory
cat > "$WRAPPER" << EOF
#!/bin/bash
# Wrapper script for xtb-cleaner
# Find project directory (look in common locations)
for dir in \\
    "$SCRIPT_DIR" \\
    "\$HOME/Documents/Coding/xtb-xlsx-cleaner" \\
    "\$HOME/xtb-xlsx-cleaner" \\
    "\$(git rev-parse --show-toplevel 2>/dev/null)" \\
; do
    if [ -f "\$dir/pyproject.toml" ] && [ -d "\$dir/xtb_cleaner" ]; then
        cd "\$dir"
        source "\$HOME/.local/bin/env" 2>/dev/null || true
        uv run python -m xtb_cleaner "\$@"
        exit \$?
    fi
done

echo "Error: Could not find xtb-xlsx-cleaner project directory" >&2
echo "Please run this script from the project directory" >&2
exit 1
EOF

chmod +x "$WRAPPER"

echo "✓ Installed xtb command to $WRAPPER"
echo ""
echo "To use it, make sure $TARGET_DIR is in your PATH."
if [[ ":$PATH:" != *":$TARGET_DIR:"* ]]; then
    echo ""
    echo "Add this to your ~/.zshrc (or ~/.bashrc):"
    echo "  export PATH=\"$TARGET_DIR:\$PATH\""
    echo ""
    echo "Or run this now:"
    echo "  export PATH=\"$TARGET_DIR:\$PATH\""
fi

