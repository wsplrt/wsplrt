<div align="center">

<img src="./assets/EnhancedFolder-Logo.png" alt="EnhancedFolder Logo" width="320"/>

# EnhancedFolder

**A high-performance, cross-platform file search engine — library, CLI, and REST API — written in Rust.**

[![Rust](https://img.shields.io/badge/rust-1.70%2B-blue?logo=rust&logoColor=white)](https://www.rust-lang.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-yellow.svg)](LICENSE)
[![Crates.io](https://img.shields.io/crates/v/enhanced-folder)](https://crates.io/crates/enhanced-folder)
[![CI](https://github.com/wsplrt/EnhancedFolder/actions/workflows/rust.yml/badge.svg)](https://github.com/wsplrt/EnhancedFolder/actions)

</div>

---

EnhancedFolder is a production-grade file indexing and search engine designed to be embedded in
file managers, IDEs, system utilities, and any application requiring fast file discovery. It was
forked from and fully rewritten as a rebrand of *Rusty Files*, with a cleaner CLI, refreshed
documentation, a brand-new icon, and a machine-readable JSON output mode.

## ✨ Features

- ⚡ **Fast indexing** — multi-threaded directory traversal (10,000+ files/sec on SSD).
- 🔎 **Multiple search modes** — exact, case-insensitive, fuzzy, regex, and glob matching.
- 🧰 **Advanced filtering** — by extension, size, modification date, and custom patterns.
- 📄 **Content search** — full-text search inside text files with encoding detection.
- 👀 **Real-time updates** — file-system watching with automatic index synchronization.
- 🧠 **Smart ranking** — results ranked by relevance, recency, and path depth.
- 🪶 **Incremental updates** — only changed files are re-indexed.
- 🚫 **Exclusion rules** — `.gitignore` patterns and custom rules.
- 💾 **Persistent index** — SQLite-based storage with automatic migrations.
- 🧵 **Thread-safe** — concurrent indexing and searching.
- 🖥️ **Full-featured CLI** with an interactive mode and JSON output.
- 🌐 **REST API + WebSocket** server for remote/real-time search.

## 📦 Installation

### As a library

```toml
[dependencies]
enhanced-folder = "0.3"
```

### As a CLI tool

```bash
cargo install enhanced-folder
```

Or build from source:

```bash
git clone https://github.com/wsplrt/EnhancedFolder.git
cd EnhancedFolder
cargo build --release
```

The binaries will be available at `target/release/efolder` and `target/release/efolder-server`.

## 🚀 Quick Start

### Library usage

```rust
use enhanced_folder::prelude::*;

fn main() -> Result<()> {
    let engine = SearchEngine::new("./efolder.db")?;

    engine.index_directory("/path/to/search", None)?;

    let results = engine.search("*.rs")?;

    for result in results {
        println!("{}", result.file.path.display());
    }

    Ok(())
}
```

### CLI usage

```bash
# Build an index for a directory
efolder index /path/to/directory

# Search for files
efolder search "*.rs"
efolder search "test ext:rs size:>1KB modified:today"

# Machine-readable output for scripts / pipes
efolder --json search "config" > results.json

# Interactive mode
efolder interactive

# Show index statistics
efolder stats
```

## 🧩 Library API

### Creating a search engine

```rust
use enhanced_folder::prelude::*;

let engine = SearchEngine::builder()
    .index_path("./efolder.db")
    .thread_count(8)
    .enable_content_search(true)
    .enable_fuzzy_search(true)
    .cache_size(1000)
    .exclusion_patterns(vec![
        ".git".to_string(),
        "node_modules".to_string(),
        "target".to_string(),
    ])
    .build()?;
```

### Indexing directories

```rust
let count = engine.index_directory("/path/to/dir", Some(Box::new(|progress| {
    println!("Indexed: {}/{}", progress.current, progress.total);
})))?;

println!("Indexed {} files", count);
```

### Searching

```rust
let results = engine.search("filename")?;

use enhanced_folder::{Query, MatchMode, SizeFilter};

let query = Query::new("test".to_string())
    .with_match_mode(MatchMode::Fuzzy)
    .with_extensions(vec!["rs".to_string(), "toml".to_string()])
    .with_size_filter(SizeFilter::GreaterThan(1024))
    .with_max_results(100);

let results = engine.search_with_query(&query)?;
```

Query string syntax:

```rust
let results = engine.search("pattern ext:rs,txt size:>1MB modified:today mode:fuzzy")?;
```

### File-system watching

```rust
engine.start_watching("/path/to/watch")?;
std::thread::park();
engine.stop_watching()?;
```

### Index management

```rust
let stats = engine.get_stats()?;
println!("Total files: {}", stats.total_files);

let verification = engine.verify_index("/path/to/dir")?;
println!("Health: {:.1}%", verification.health_percentage());

engine.vacuum()?;
engine.clear_index()?;
```

## 🔧 CLI reference

| Command | Description |
| :--- | :--- |
| `efolder index <path>` | Build an index for a directory. |
| `efolder update <path>` | Update an existing index incrementally. |
| `efolder search <query>` | Search for files (`--json` for JSON output). |
| `efolder stats` | Show index statistics. |
| `efolder verify <path>` | Verify index integrity against a directory. |
| `efolder watch <path>` | Watch a directory and keep the index in sync. |
| `efolder clear --confirm` | Clear the index. |
| `efolder vacuum` | Optimize the database. |
| `efolder export -o out.json [-q query]` | Export search results. |
| `efolder interactive` | Start interactive search mode. |

Global flags: `-i, --index <PATH>` (index database, default `./efolder.db`),
`--verbose`, `--no-color`, and `--json`.

## 🌐 REST API & WebSocket

A full-featured HTTP server is available via the `efolder-server` binary. See
[API.md](API.md) for the complete endpoint reference, environment variables, and
WebSocket events.

```bash
EFOLDER_DATABASE__PATH=./efolder.db efolder-server
```

## 🔍 Query syntax

- **Basic search**: `filename`
- **Extension filter**: `pattern ext:rs` or `pattern ext:rs,txt,md`
- **Size filter**: `size:>1MB`, `size:<500KB`, `size:1KB..10MB`
- **Date filter**: `modified:today`, `modified:week`, `modified:2024-01-01`
- **Match mode**: `mode:fuzzy`, `mode:regex`, `mode:glob`, `mode:exact`

## 📁 Project layout

```
src/
  cli/        Command-line interface (efolder)
  core/       Engine, configuration, types, errors
  filters/    Extension / size / date / exclusion filters
  indexer/    Walker, builder, content & incremental indexing
  search/     Query parser, matcher, fuzzy, ranker, executor
  server/     REST API + WebSocket (efolder-server)
  storage/    SQLite database, schema, migrations, cache, bloom
  utils/      Encoding, hashing, mime, path helpers
  watcher/    Debouncer, monitor, synchronizer
benches/      Criterion benchmarks
examples/     Runnable library examples
config/       Default & production TOML configs
```

## 🛠️ Development

```bash
cargo build --release
cargo test
cargo bench
```

## 📄 License

Released under the [MIT License](LICENSE).
