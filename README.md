# libtree

[![Python](https://img.shields.io/badge/Python-3.7%2B-blue?logo=python)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Version](https://img.shields.io/badge/Version-v1.0.0-brightgreen)](CHANGELOG.md)


`libtree` is a lightweight Python CLI utility that prints the dynamic dependency tree of ELF binaries and shared libraries.

It resolves dependencies using runtime linker metadata (`DT_NEEDED`, `RPATH`, `RUNPATH`, `LD_LIBRARY_PATH`, and loader config files) and displays them as a readable tree.

## Features

- Reads ELF files directly (no external parser required).
- Prints dependency trees for one or multiple input files.
- Supports `RPATH` / `RUNPATH` variable interpolation (`$ORIGIN`, `$LIB`, `$PLATFORM`, `$OSNAME`, `$OSREL`).
- Supports loader config includes (for example, `include /etc/ld.so.conf.d/*.conf`).
- Optional path view (`--path`) instead of SONAME view.
- Verbosity levels to include skipped/default system libraries and already visited nodes.
- Detects and reports unresolved dependencies.

## Requirements

- Python 3
- Unix-like environment with ELF binaries (Linux / FreeBSD)

Note: this tool is intended for ELF files and dynamic linker conventions, so it is not designed for PE/Mach-O binaries.

## Installation

Clone the repository and run the script directly:

```bash
git clone <your-fork-or-this-repo-url>
cd libtree
python3 libtree.py --help
```

Optional convenience alias:

```bash
chmod +x libtree.py
./libtree.py --version
```

## Usage

```bash
python3 libtree.py [OPTIONS] [--] FILE [FILES...]
```

Examples:

```bash
# Basic dependency tree
python3 libtree.py /usr/bin/curl

# Show resolved paths instead of SONAMEs
python3 libtree.py --path /usr/bin/curl

# Increase verbosity
python3 libtree.py -v /usr/bin/curl
python3 libtree.py -vv /usr/bin/curl
python3 libtree.py -vvv /usr/bin/curl

# Analyze several files
python3 libtree.py /usr/bin/ssh /usr/bin/scp

# Use custom loader config and depth limit
python3 libtree.py --ldconf /etc/ld.so.conf --max-depth 8 /usr/bin/openssl
```

If a file name starts with `-`, separate options from positional arguments:

```bash
python3 libtree.py -- -.so
```

## CLI Options

- `-h`, `--help`: Print help information.
- `--version`: Print version.
- `-p`, `--path`: Show resolved library paths instead of SONAME.
- `-v`: Show libraries skipped by default.
- `-vv`: Also show dependencies of libraries skipped by default.
- `-vvv`: Also show dependencies of already encountered libraries.
- `--ldconf <path>`: Use custom loader config file (default: `/etc/ld.so.conf`, or `/etc/ld-elf.so.conf` on FreeBSD).
- `--max-depth <n>`: Limit recursion depth (internally capped at 32).

## Dependency Resolution Order

For unresolved `DT_NEEDED` entries, `libtree` searches in this order:

1. Direct absolute paths from `DT_NEEDED` (if present)
2. `RPATH` (inherited by depth until `RUNPATH` is used)
3. `LD_LIBRARY_PATH`
4. `RUNPATH`
5. Paths from loader config file(s)
6. Standard paths (`/lib:/lib64:/usr/lib:/usr/lib64`)

If ELF `NODEFLIB` is set, config and standard paths are skipped.

## Exit Behavior

- Exit code `0`: analysis completed successfully.
- Non-zero exit code: parse/open/compatibility errors or missing dependencies.

When any target fails, the tool prints `Error [<file>]: <reason>` to `stderr`.

## License

This project is licensed under the terms of the [MIT License](LICENSE).

## Author

**Tarasov Dmitry**
- Email: dtarasov7@gmail.com

## Attribution
Parts of this code were generated with assistance 
