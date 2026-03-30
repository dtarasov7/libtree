# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-03-29

### Added
- Initial public release of `libtree`.
- ELF dynamic dependency tree traversal and display.
- Dependency resolution using `RPATH`, `RUNPATH`, `LD_LIBRARY_PATH`, loader config paths, and standard paths.
- CLI flags for path view, verbosity levels, custom `ld` config path, and recursion depth.
