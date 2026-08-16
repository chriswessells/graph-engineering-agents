#!/usr/bin/env bash
set -euo pipefail

# Graph Engineering Agents — Install Script
# Copies agents, skills, and steering from this repo to ~/.kiro/

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
TARGET_DIR="${KIRO_HOME:-$HOME/.kiro}"

DRY_RUN=false
FORCE=false
BACKUP=false

usage() {
    cat <<EOF
Usage: $(basename "$0") [OPTIONS]

Installs agent configurations from this repository to ~/.kiro/

Options:
  --dry-run   Show what would be copied without making changes
  --force     Overwrite existing files without prompting
  --backup    Backup existing files before overwriting
  --target    Override target directory (default: ~/.kiro/)
  -h, --help  Show this help message

Default behavior: Refuses to overwrite existing files and lists conflicts.
EOF
    exit 0
}

# Parse arguments
while [[ $# -gt 0 ]]; do
    case "$1" in
        --dry-run)  DRY_RUN=true; shift ;;
        --force)    FORCE=true; shift ;;
        --backup)   BACKUP=true; shift ;;
        --target)   TARGET_DIR="$2"; shift 2 ;;
        -h|--help)  usage ;;
        *)          echo "Unknown option: $1"; usage ;;
    esac
done

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

info()    { echo -e "${GREEN}[INFO]${NC} $1"; }
warn()    { echo -e "${YELLOW}[WARN]${NC} $1"; }
error()   { echo -e "${RED}[ERROR]${NC} $1"; }

# Track conflicts
CONFLICTS=()
COPIED=0
SKIPPED=0

# Backup existing files if requested
do_backup() {
    local timestamp
    timestamp="$(date +%Y%m%d-%H%M%S)"
    local backup_dir="$TARGET_DIR/backup/$timestamp"

    if [[ "$DRY_RUN" == true ]]; then
        info "Would create backup at: $backup_dir"
        return
    fi

    mkdir -p "$backup_dir"

    # Backup agents
    if [[ -d "$TARGET_DIR/agents" ]]; then
        cp -r "$TARGET_DIR/agents" "$backup_dir/agents"
    fi
    # Backup skills
    if [[ -d "$TARGET_DIR/skills" ]]; then
        cp -r "$TARGET_DIR/skills" "$backup_dir/skills"
    fi
    # Backup steering
    if [[ -d "$TARGET_DIR/steering" ]]; then
        cp -r "$TARGET_DIR/steering" "$backup_dir/steering"
    fi

    info "Backup created at: $backup_dir"
}

# Copy a single file, respecting flags
copy_file() {
    local src="$1"
    local dest="$2"

    if [[ "$DRY_RUN" == true ]]; then
        if [[ -e "$dest" ]]; then
            info "Would overwrite: $dest"
        else
            info "Would create: $dest"
        fi
        COPIED=$((COPIED + 1))
        return
    fi

    if [[ -e "$dest" && "$FORCE" != true && "$BACKUP" != true ]]; then
        CONFLICTS+=("$dest")
        SKIPPED=$((SKIPPED + 1))
        return
    fi

    mkdir -p "$(dirname "$dest")"
    cp "$src" "$dest"
    COPIED=$((COPIED + 1))
}

# Copy a directory recursively
copy_dir() {
    local src_dir
    src_dir="$(cd "$1" && pwd)"
    local dest_dir="$2"

    if [[ ! -d "$src_dir" ]]; then
        return
    fi

    while IFS= read -r -d '' file; do
        local rel_path="${file#$src_dir/}"
        copy_file "$file" "$dest_dir/$rel_path"
    done < <(find "$src_dir" -type f -print0)
}

# Main installation logic
main() {
    echo "================================================"
    echo "  Graph Engineering Agents — Installer"
    echo "================================================"
    echo ""
    echo "Source:  $REPO_ROOT"
    echo "Target:  $TARGET_DIR"
    echo "Mode:    $(if $DRY_RUN; then echo 'DRY RUN'; elif $BACKUP; then echo 'BACKUP + INSTALL'; elif $FORCE; then echo 'FORCE'; else echo 'SAFE (no overwrite)'; fi)"
    echo ""

    # Perform backup if requested
    if [[ "$BACKUP" == true ]]; then
        do_backup
    fi

    # Create target directories
    if [[ "$DRY_RUN" != true ]]; then
        mkdir -p "$TARGET_DIR/agents"
        mkdir -p "$TARGET_DIR/skills"
        mkdir -p "$TARGET_DIR/steering"
    fi

    # Install agents
    info "Installing agents..."
    if [[ -d "$REPO_ROOT/agents" ]]; then
        for agent_file in "$REPO_ROOT"/agents/*.md; do
            [[ -e "$agent_file" ]] || continue
            local basename
            basename="$(basename "$agent_file")"
            copy_file "$agent_file" "$TARGET_DIR/agents/$basename"
        done
    fi

    # Install skills (recursive — preserves directory structure)
    info "Installing skills..."
    if [[ -d "$REPO_ROOT/skills" ]]; then
        for skill_dir in "$REPO_ROOT"/skills/*/; do
            [[ -d "$skill_dir" ]] || continue
            local skill_name
            skill_name="$(basename "$skill_dir")"
            copy_dir "$skill_dir" "$TARGET_DIR/skills/$skill_name"
        done
    fi

    # Install steering
    info "Installing steering..."
    if [[ -d "$REPO_ROOT/steering" ]]; then
        for steering_file in "$REPO_ROOT"/steering/*.md; do
            [[ -e "$steering_file" ]] || continue
            local basename
            basename="$(basename "$steering_file")"
            copy_file "$steering_file" "$TARGET_DIR/steering/$basename"
        done
    fi

    # Summary
    echo ""
    echo "------------------------------------------------"
    if [[ "$DRY_RUN" == true ]]; then
        info "Dry run complete. $COPIED file(s) would be installed."
    elif [[ ${#CONFLICTS[@]} -gt 0 ]]; then
        error "Installation incomplete. $SKIPPED file(s) skipped due to conflicts:"
        echo ""
        for conflict in "${CONFLICTS[@]}"; do
            echo "  - $conflict"
        done
        echo ""
        warn "Use --force to overwrite or --backup to backup first."
        exit 1
    else
        info "Installation complete. $COPIED file(s) installed."
    fi
    echo "------------------------------------------------"
}

main
