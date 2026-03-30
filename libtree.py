#!/usr/bin/env python3
import errno
import glob
import os
import stat
import struct
import sys
from collections import namedtuple

__author__="Tarasov Dmitry"
__version__ = "1.0.0"

ET_EXEC = 2
ET_DYN = 3

PT_LOAD = 1
PT_DYNAMIC = 2

DT_NULL = 0
DT_NEEDED = 1
DT_STRTAB = 5
DT_SONAME = 14
DT_RPATH = 15
DT_RUNPATH = 29
DT_FLAGS_1 = 0x6FFFFFFB
DT_1_NODEFLIB = 0x800

BITS32 = 1
BITS64 = 2

ERR_INVALID_MAGIC = 11
ERR_INVALID_CLASS = 12
ERR_INVALID_DATA = 13
ERR_INVALID_HEADER = 14
ERR_INVALID_BITS = 15
ERR_INVALID_ENDIANNESS = 16
ERR_NO_EXEC_OR_DYN = 17
ERR_INVALID_PHOFF = 18
ERR_INVALID_PROG_HEADER = 19
ERR_CANT_STAT = 20
ERR_INVALID_DYNAMIC_SECTION = 21
ERR_INVALID_DYNAMIC_ARRAY_ENTRY = 22
ERR_NO_STRTAB = 23
ERR_INVALID_SONAME = 24
ERR_INVALID_RPATH = 25
ERR_INVALID_RUNPATH = 26
ERR_INVALID_NEEDED = 27
ERR_DEPENDENCY_NOT_FOUND = 28
ERR_NO_PT_LOAD = 29
ERR_VADDRS_NOT_ORDERED = 30
ERR_COULD_NOT_OPEN_FILE = 31
ERR_INCOMPATIBLE_ISA = 32

REGULAR_RED = "\033[0;31m"
BOLD_RED = "\033[1;31m"
CLEAR = "\033[0m"
BOLD_YELLOW = "\033[33m"
BOLD_CYAN = "\033[1;36m"
REGULAR_CYAN = "\033[0;36m"
REGULAR_MAGENTA = "\033[0;35m"
REGULAR_BLUE = "\033[0;34m"
BRIGHT_BLACK = "\033[0;90m"

LIGHT_HORIZONTAL = "\u2500"
LIGHT_QUADRUPLE_DASH_VERTICAL = "\u250a"
LIGHT_UP_AND_RIGHT = "\u2514"
LIGHT_VERTICAL = "\u2502"
LIGHT_VERTICAL_AND_RIGHT = "\u251c"

JUST_INDENT = "    "
LIGHT_VERTICAL_WITH_INDENT = LIGHT_VERTICAL + "   "

MAX_RECURSION_DEPTH = 32
MAX_PATH_LENGTH = 4096
SIZE_MAX = (1 << 64) - 1

INPUT = "input"
DIRECT = "direct"
RPATH = "rpath"
LD_LIBRARY_PATH = "ld_library_path"
RUNPATH = "runpath"
LD_SO_CONF = "ld_so_conf"
DEFAULT = "default"

Found = namedtuple("Found", "how depth")
Compat = namedtuple("Compat", "any elf_class machine")

EXCLUDE_LIST = (
    "ld-linux-aarch64.so",
    "ld-linux-armhf.so",
    "ld-linux-x86-64.so",
    "ld-linux.so",
    "ld64.so",
    "libc.musl-aarch64.so",
    "libc.musl-armhf.so",
    "libc.musl-i386.so",
    "libc.musl-x86_64.so",
    "libc.so",
    "libdl.so",
    "libgcc_s.so",
    "libm.so",
    "libstdc++.so",
)

ERROR_MESSAGES = {
    ERR_INVALID_MAGIC: "Invalid ELF magic bytes\n",
    ERR_INVALID_CLASS: "Invalid ELF class\n",
    ERR_INVALID_DATA: "Invalid ELF data\n",
    ERR_INVALID_HEADER: "Invalid ELF header\n",
    ERR_INVALID_BITS: "Invalid bits\n",
    ERR_INVALID_ENDIANNESS: "Invalid endianness\n",
    ERR_NO_EXEC_OR_DYN: "Not an ET_EXEC or ET_DYN ELF file\n",
    ERR_INVALID_PHOFF: "Invalid ELF program header offset\n",
    ERR_INVALID_PROG_HEADER: "Invalid ELF program header\n",
    ERR_CANT_STAT: "Can't stat file\n",
    ERR_INVALID_DYNAMIC_SECTION: "Invalid ELF dynamic section\n",
    ERR_INVALID_DYNAMIC_ARRAY_ENTRY: "Invalid ELF dynamic array entry\n",
    ERR_NO_STRTAB: "No ELF string table found\n",
    ERR_INVALID_SONAME: "Can't read DT_SONAME\n",
    ERR_INVALID_RPATH: "Can't read DT_RPATH\n",
    ERR_INVALID_RUNPATH: "Can't read DT_RUNPATH\n",
    ERR_INVALID_NEEDED: "Can't read DT_NEEDED\n",
    ERR_DEPENDENCY_NOT_FOUND: "Not all dependencies were found\n",
    ERR_NO_PT_LOAD: "No PT_LOAD found in ELF file\n",
    ERR_VADDRS_NOT_ORDERED: "Virtual addresses are not ordered\n",
    ERR_COULD_NOT_OPEN_FILE: "Could not open file\n",
    ERR_INCOMPATIBLE_ISA: "Incompatible ISA\n",
}


def host_is_little_endian():
    """Return whether the host machine uses little-endian byte order.

    Args:
        None.

    Returns:
        bool: True when host byte order is little-endian.
    """
    return sys.byteorder == "little"


def is_ascending_order(values):
    """Check that every item is strictly greater than the previous item.

    Args:
        values (list[int]): Sequence of numeric values to validate.

    Returns:
        bool: True when values are in strict ascending order.
    """
    for idx in range(1, len(values)):
        if values[idx - 1] >= values[idx]:
            return False
    return True


def is_in_exclude_list(soname):
    """Return whether SONAME should be hidden at default verbosity.

    Args:
        soname (str): Library SONAME, optionally with numeric suffix.

    Returns:
        bool: True when the base name matches an item from EXCLUDE_LIST.
    """
    end = len(soname) - 1
    while end > 0 and (soname[end].isdigit() or soname[end] == "."):
        end -= 1
    trimmed = soname[: end + 1]
    for item in EXCLUDE_LIST:
        if trimmed.startswith(item):
            return True
    return False


def tree_preamble(state, depth):
    """Build tree indentation and branch symbols for one output line.

    Args:
        state (LibTreeState): Traversal state with branch completion flags.
        depth (int): Current recursion depth.

    Returns:
        str: Prefix used before file or library name.
    """
    if depth == 0:
        return ""
    parts = []
    for idx in range(depth - 1):
        parts.append(JUST_INDENT if state.found_all_needed[idx] else LIGHT_VERTICAL_WITH_INDENT)
    if state.found_all_needed[depth - 1]:
        parts.append(LIGHT_UP_AND_RIGHT + LIGHT_HORIZONTAL + LIGHT_HORIZONTAL + " ")
    else:
        parts.append(LIGHT_VERTICAL_AND_RIGHT + LIGHT_HORIZONTAL + LIGHT_HORIZONTAL + " ")
    return "".join(parts)


def split_colon_paths(value):
    """Split a colon-delimited path string and drop empty fragments.

    Args:
        value (str | None): Path list value, usually from env/config.

    Returns:
        list[str]: Normalized non-empty path list.
    """
    if not value:
        return []
    return [part for part in value.split(":") if part]


def swap_remove(items, idx):
    """Remove an item in O(1) by swapping it with the list tail.

    Args:
        items (list): Mutable list to update.
        idx (int): Index of element to remove.

    Returns:
        None.
    """
    items[idx], items[-1] = items[-1], items[idx]
    items.pop()


class LibTreeState(object):
    """Mutable runtime state shared across recursive dependency traversal."""

    def __init__(self):
        """Initialize default CLI options and traversal caches."""
        self.verbosity = 0
        self.path = False
        self.color = os.getenv("NO_COLOR") is None and sys.stdout.isatty()
        self.ld_conf_file = "/etc/ld.so.conf"
        self.max_depth = MAX_RECURSION_DEPTH
        self.platform = os.uname().machine
        self.lib = "lib"
        self.osname = os.uname().sysname
        self.osrel = os.uname().release
        if self.osname == "FreeBSD":
            self.ld_conf_file = "/etc/ld-elf.so.conf"
        self.visited = set()
        self.rpath_offsets = [SIZE_MAX] * MAX_RECURSION_DEPTH
        self.found_all_needed = [False] * MAX_RECURSION_DEPTH
        self.ld_library_paths = None
        self.default_paths = []
        self.ld_so_conf_paths = []


def read_c_string(blob, start):
    """Read a zero-terminated UTF-8 string from binary blob.

    Args:
        blob (bytes): Source binary payload.
        start (int): Start offset of the C string.

    Returns:
        str: Decoded string value.

    Raises:
        ValueError: If the terminating zero byte is missing.
    """
    end = blob.find(b"\0", start)
    if end < 0:
        raise ValueError
    return blob[start:end].decode("utf-8", "surrogateescape")


def interpolate_variables(state, value, origin):
    """Expand supported dynamic-linker variables in rpath/runpath values.

    Args:
        state (LibTreeState): Runtime state with replacement values.
        value (str): Raw rpath or runpath string.
        origin (str): Directory of currently processed ELF file.

    Returns:
        str: Interpolated path expression.
    """
    mapping = {
        "ORIGIN": origin,
        "LIB": state.lib,
        "PLATFORM": state.platform,
        "OSNAME": state.osname,
        "OSREL": state.osrel,
    }
    result = []
    idx = 0
    changed = False
    while idx < len(value):
        dollar = value.find("$", idx)
        if dollar < 0:
            result.append(value[idx:])
            break
        result.append(value[idx:dollar])
        idx = dollar + 1
        curly = idx < len(value) and value[idx] == "{"
        if curly:
            idx += 1
        replacement = None
        matched = None
        for name, repl in mapping.items():
            if value.startswith(name, idx):
                matched = name
                replacement = repl
                break
        if replacement is None:
            result.append("$")
            if curly:
                result.append("{")
            continue
        idx += len(matched)
        if curly:
            if idx >= len(value) or value[idx] != "}":
                result.append("$")
                result.append("{")
                result.append(matched)
                continue
            idx += 1
        result.append(replacement)
        changed = True
    return "".join(result) if changed else value


def print_line(depth, name, color_bold, color_regular, highlight, reason, state):
    """Print one dependency tree entry with optional colors and origin tag.

    Args:
        depth (int): Current tree depth.
        name (str): Displayed library name or absolute path.
        color_bold (str): ANSI color code for emphasized text.
        color_regular (str): ANSI color code for path prefix.
        highlight (bool): Whether to highlight this node as "new".
        reason (Found): Source that resolved the dependency.
        state (LibTreeState): Global rendering and traversal state.

    Returns:
        None.
    """
    sys.stdout.write(tree_preamble(state, depth))
    slash = name.rfind("/")
    if state.color and highlight and slash != -1:
        sys.stdout.write(color_regular)
        sys.stdout.write(name[: slash + 1])
        sys.stdout.write(color_bold)
        sys.stdout.write(name[slash + 1 :])
    else:
        if state.color:
            sys.stdout.write(color_bold)
        sys.stdout.write(name)
    if state.color and highlight:
        sys.stdout.write(CLEAR + " " + BOLD_YELLOW)
    else:
        sys.stdout.write(" ")

    if reason.how == RPATH:
        if reason.depth + 1 >= depth:
            sys.stdout.write("[rpath]")
        else:
            sys.stdout.write("[rpath of %d]" % (reason.depth + 1))
    elif reason.how == LD_LIBRARY_PATH:
        sys.stdout.write("[LD_LIBRARY_PATH]")
    elif reason.how == RUNPATH:
        sys.stdout.write("[runpath]")
    elif reason.how == LD_SO_CONF:
        sys.stdout.write("[%s]" % os.path.basename(state.ld_conf_file))
    elif reason.how == DIRECT:
        sys.stdout.write("[direct]")
    elif reason.how == DEFAULT:
        sys.stdout.write("[default path]")

    if state.color:
        sys.stdout.write(CLEAR)
    sys.stdout.write("\n")


def print_colon_delimited_paths(paths, indent):
    """Print one path per line with fixed indentation.

    Args:
        paths (list[str]): Path list to render.
        indent (str): Existing line prefix for current tree depth.

    Returns:
        None.
    """
    for item in paths:
        sys.stdout.write(indent)
        sys.stdout.write(JUST_INDENT)
        sys.stdout.write(item)
        sys.stdout.write("\n")


def print_error(depth, missing, runpath_paths, state, no_def_lib):
    """Render missing dependencies and a detailed search-path report.

    Args:
        depth (int): Current traversal depth.
        missing (list[str]): Unresolved SONAME values.
        runpath_paths (list[str] | None): Current RUNPATH list if present.
        state (LibTreeState): Runtime state with configured path sources.
        no_def_lib (bool): Whether NODEFLIB disables default locations.

    Returns:
        None.
    """
    for idx, soname in enumerate(missing):
        state.found_all_needed[depth] = idx + 1 >= len(missing)
        sys.stdout.write(tree_preamble(state, depth + 1))
        if state.color:
            sys.stdout.write(BOLD_RED)
        sys.stdout.write(soname)
        sys.stdout.write(" not found\n")
        if state.color:
            sys.stdout.write(CLEAR)

    box_vertical = JUST_INDENT + (REGULAR_RED + LIGHT_QUADRUPLE_DASH_VERTICAL + CLEAR if state.color else LIGHT_QUADRUPLE_DASH_VERTICAL)
    indent_parts = []
    for idx in range(depth):
        indent_parts.append(JUST_INDENT if state.found_all_needed[idx] else LIGHT_VERTICAL_WITH_INDENT)
    indent = "".join(indent_parts) + box_vertical

    sys.stdout.write(indent)
    if state.color:
        sys.stdout.write(BRIGHT_BLACK)
    sys.stdout.write(" Paths considered in this order:\n")
    if state.color:
        sys.stdout.write(CLEAR)

    sys.stdout.write(indent)
    if state.color:
        sys.stdout.write(BRIGHT_BLACK)
    if runpath_paths is not None:
        sys.stdout.write(" 1. rpath is skipped because runpath was set\n")
    else:
        sys.stdout.write(" 1. rpath:\n")
    if state.color:
        sys.stdout.write(CLEAR)
    if runpath_paths is None:
        for level in range(depth, -1, -1):
            if state.rpath_offsets[level] == SIZE_MAX:
                continue
            sys.stdout.write(indent)
            if state.color:
                sys.stdout.write(BRIGHT_BLACK)
            sys.stdout.write("    depth %d\n" % (level + 1))
            if state.color:
                sys.stdout.write(CLEAR)
            print_colon_delimited_paths(state.rpath_offsets[level], indent)

    sys.stdout.write(indent)
    if state.color:
        sys.stdout.write(BRIGHT_BLACK)
    sys.stdout.write(" 2. LD_LIBRARY_PATH:\n" if state.ld_library_paths is not None else " 2. LD_LIBRARY_PATH was not set\n")
    if state.color:
        sys.stdout.write(CLEAR)
    if state.ld_library_paths is not None:
        print_colon_delimited_paths(state.ld_library_paths, indent)

    sys.stdout.write(indent)
    if state.color:
        sys.stdout.write(BRIGHT_BLACK)
    sys.stdout.write(" 3. runpath:\n" if runpath_paths is not None else " 3. runpath was not set\n")
    if state.color:
        sys.stdout.write(CLEAR)
    if runpath_paths is not None:
        print_colon_delimited_paths(runpath_paths, indent)

    sys.stdout.write(indent)
    if state.color:
        sys.stdout.write(BRIGHT_BLACK)
    sys.stdout.write(" 4. ld config files not considered due to NODEFLIB flag\n" if no_def_lib else " 4. ld config files:\n")
    if state.color:
        sys.stdout.write(CLEAR)
    if not no_def_lib:
        print_colon_delimited_paths(state.ld_so_conf_paths, indent)

    sys.stdout.write(indent)
    if state.color:
        sys.stdout.write(BRIGHT_BLACK)
    sys.stdout.write(" 5. Standard paths not considered due to NODEFLIB flag\n" if no_def_lib else " 5. Standard paths:\n")
    if state.color:
        sys.stdout.write(CLEAR)
    if not no_def_lib:
        print_colon_delimited_paths(state.default_paths, indent)


def parse_ld_config_file(path, seen=None):
    """Parse ld config file and recursively expand include directives.

    Args:
        path (str): Path to ld config file.
        seen (set[str] | None): Real paths already processed.

    Returns:
        list[str]: Search paths collected from this file tree.
    """
    if seen is None:
        seen = set()
    real = os.path.realpath(path)
    if real in seen:
        return []
    seen.add(real)
    try:
        with open(path, "r", encoding="utf-8", errors="replace", newline=None) as handle:
            lines = handle.readlines()
    except OSError:
        return []

    result = []
    for line in lines:
        line = line.rstrip("\n")
        begin = line.lstrip()
        hash_idx = begin.find("#")
        if hash_idx != -1:
            begin = begin[:hash_idx]
        begin = begin.rstrip()
        if not begin:
            continue
        if begin.startswith("include") and len(begin) > 7 and begin[7].isspace():
            # Resolve include directives relative to current config directory.
            pattern = begin[8:].lstrip()
            if not pattern:
                continue
            if not pattern.startswith("/"):
                base = os.path.dirname(path)
                pattern = os.path.join(base, pattern)
            for item in glob.glob(pattern):
                result.extend(parse_ld_config_file(item, seen))
        else:
            result.append(begin)
    return result


def parse_ld_library_path():
    """Read and normalize LD_LIBRARY_PATH from current environment.

    Args:
        None.

    Returns:
        list[str] | None: Parsed paths, or None when variable is not set.
    """
    value = os.getenv("LD_LIBRARY_PATH")
    if value is None:
        return None
    return split_colon_paths(value.replace(";", ":"))


def set_default_paths():
    """Return built-in fallback library search paths.

    Args:
        None.

    Returns:
        list[str]: Default linker search paths.
    """
    return split_colon_paths("/lib:/lib64:/usr/lib:/usr/lib64")


def load_struct(fmt, blob, offset):
    """Safely unpack one struct from binary payload.

    Args:
        fmt (str): struct format string.
        blob (bytes): Source bytes.
        offset (int): Read position in blob.

    Returns:
        tuple[tuple, int]: Parsed tuple and next offset.

    Raises:
        struct.error: If reading would exceed buffer bounds.
    """
    size = struct.calcsize(fmt)
    if offset + size > len(blob):
        raise struct.error
    return struct.unpack_from(fmt, blob, offset), offset + size


def recurse(current_file, depth, state, compat, reason):
    """Parse one ELF object, print it, and recursively resolve dependencies.

    Args:
        current_file (str): ELF file path to process.
        depth (int): Current recursion depth.
        state (LibTreeState): Shared traversal state.
        compat (Compat): Required ELF class and ISA compatibility.
        reason (Found): How this file was discovered.

    Returns:
        int: Zero on success or one of ERR_* codes on failure.
    """
    try:
        with open(current_file, "rb") as handle:
            blob = handle.read()
    except OSError:
        return ERR_COULD_NOT_OPEN_FILE

    if len(blob) < 16 or blob[:4] != b"\x7fELF":
        return ERR_INVALID_MAGIC
    elf_class = blob[4]
    if elf_class not in (BITS32, BITS64):
        return ERR_INVALID_CLASS
    data = blob[5]
    if data not in (1, 2):
        return ERR_INVALID_DATA
    is_little = data == 1
    if is_little != host_is_little_endian():
        return ERR_INVALID_ENDIANNESS
    if not compat.any and compat.elf_class != elf_class:
        return ERR_INVALID_BITS

    endian = "<" if is_little else ">"
    # ELF layout depends on class (32/64 bit) and endianness.
    if elf_class == BITS64:
        header_fmt = endian + "HHIQQQIHHHHHH"
        prog_fmt = endian + "IIQQQQQQ"
        dyn_fmt = endian + "qQ"
    else:
        header_fmt = endian + "HHIIIIIHHHHHH"
        prog_fmt = endian + "IIIIIIII"
        dyn_fmt = endian + "iI"

    try:
        header, _ = load_struct(header_fmt, blob, 16)
    except struct.error:
        return ERR_INVALID_HEADER

    e_type = header[0]
    e_machine = header[1]
    e_phoff = header[4]
    e_phnum = header[9] if elf_class == BITS64 else header[9]

    if e_type not in (ET_EXEC, ET_DYN):
        return ERR_NO_EXEC_OR_DYN
    if not compat.any and compat.machine != e_machine:
        return ERR_INCOMPATIBLE_ISA

    phentsize = struct.calcsize(prog_fmt)
    if e_phoff > len(blob):
        return ERR_INVALID_PHOFF

    pt_load_offsets = []
    pt_load_vaddrs = []
    p_offset = None
    offset = e_phoff
    try:
        for _ in range(e_phnum):
            prog, offset = load_struct(prog_fmt, blob, offset)
            p_type = prog[0]
            if elf_class == BITS64:
                p_off = prog[2]
                p_vaddr = prog[3]
            else:
                p_off = prog[1]
                p_vaddr = prog[2]
            if p_type == PT_LOAD:
                pt_load_offsets.append(p_off)
                pt_load_vaddrs.append(p_vaddr)
            elif p_type == PT_DYNAMIC:
                p_offset = p_off
    except struct.error:
        return ERR_INVALID_PROG_HEADER

    try:
        finfo = os.stat(current_file)
    except OSError:
        return ERR_CANT_STAT

    visited_key = (finfo.st_dev, finfo.st_ino)
    seen_before = visited_key in state.visited
    if not seen_before:
        state.visited.add(visited_key)

    if p_offset is None:
        print_line(depth, current_file, BOLD_CYAN, REGULAR_CYAN, True, reason, state)
        return 0
    if not pt_load_offsets:
        return ERR_NO_PT_LOAD
    if p_offset > len(blob):
        return ERR_INVALID_DYNAMIC_SECTION
    if not is_ascending_order(pt_load_vaddrs):
        return ERR_VADDRS_NOT_ORDERED

    strtab = None
    rpath = None
    runpath = None
    soname = None
    no_def_lib = False
    needed = []

    dyn_size = struct.calcsize(dyn_fmt)
    dyn_offset = p_offset
    try:
        # Walk DT_* entries to collect string-table offsets and search hints.
        while True:
            dyn, dyn_offset = load_struct(dyn_fmt, blob, dyn_offset)
            d_tag, d_val = dyn
            if d_tag == DT_NULL:
                break
            if d_tag == DT_STRTAB:
                strtab = d_val
            elif d_tag == DT_RPATH:
                rpath = d_val
            elif d_tag == DT_RUNPATH:
                runpath = d_val
            elif d_tag == DT_NEEDED:
                needed.append(d_val)
            elif d_tag == DT_SONAME:
                soname = d_val
            elif d_tag == DT_FLAGS_1:
                no_def_lib = (d_val & DT_1_NODEFLIB) == DT_1_NODEFLIB
    except struct.error:
        return ERR_INVALID_DYNAMIC_ARRAY_ENTRY

    if strtab is None:
        return ERR_NO_STRTAB

    vaddr_idx = 0
    while vaddr_idx + 1 < len(pt_load_vaddrs) and strtab >= pt_load_vaddrs[vaddr_idx + 1]:
        vaddr_idx += 1
    strtab_offset = pt_load_offsets[vaddr_idx] + strtab - pt_load_vaddrs[vaddr_idx]
    if strtab_offset > len(blob):
        return ERR_NO_STRTAB

    try:
        soname_value = read_c_string(blob, strtab_offset + soname) if soname is not None else None
    except ValueError:
        return ERR_INVALID_SONAME

    in_exclude_list = soname_value is not None and is_in_exclude_list(soname_value)
    should_recurse = depth < state.max_depth and (
        (not seen_before and not in_exclude_list)
        or (not seen_before and in_exclude_list and state.verbosity >= 2)
        or state.verbosity >= 3
    )

    print_name = current_file if soname_value is None or state.path else soname_value
    bold_color = REGULAR_MAGENTA if in_exclude_list else (REGULAR_BLUE if seen_before else BOLD_CYAN)
    regular_color = REGULAR_MAGENTA if in_exclude_list else (REGULAR_BLUE if seen_before else REGULAR_CYAN)
    highlight = not seen_before and not in_exclude_list

    if not should_recurse:
        print_line(depth, print_name, bold_color, regular_color, highlight, reason, state)
        return 0

    print_line(depth, print_name, bold_color, regular_color, highlight, reason, state)

    last_slash = current_file.rfind("/")
    origin = current_file[:last_slash] if last_slash != -1 else "./"

    if rpath is None:
        state.rpath_offsets[depth] = SIZE_MAX
    else:
        try:
            rpath_value = read_c_string(blob, strtab_offset + rpath)
        except ValueError:
            return ERR_INVALID_RPATH
        state.rpath_offsets[depth] = split_colon_paths(interpolate_variables(state, rpath_value, origin))

    runpath_paths = None
    if runpath is not None:
        try:
            runpath_value = read_c_string(blob, strtab_offset + runpath)
        except ValueError:
            return ERR_INVALID_RUNPATH
        runpath_paths = split_colon_paths(interpolate_variables(state, runpath_value, origin))

    needed_names = []
    try:
        for item in needed:
            needed_names.append(read_c_string(blob, strtab_offset + item))
    except ValueError:
        return ERR_INVALID_NEEDED

    pending = list(needed_names)
    if pending and state.verbosity == 0:
        idx = 0
        while idx < len(pending):
            if is_in_exclude_list(pending[idx]):
                swap_remove(pending, idx)
            else:
                idx += 1

    exit_code = 0

    idx = 0
    while idx < len(pending):
        name = pending[idx]
        if "/" not in name:
            idx += 1
            continue
        state.found_all_needed[depth] = len(pending) <= 1
        err = None
        if not name.startswith("/"):
            err = " is not absolute"
            exit_code = ERR_DEPENDENCY_NOT_FOUND
        else:
            code = recurse(name, depth + 1, state, Compat(False, elf_class, e_machine), Found(DIRECT, 0))
            if code == ERR_DEPENDENCY_NOT_FOUND:
                exit_code = ERR_DEPENDENCY_NOT_FOUND
            if code not in (0, ERR_DEPENDENCY_NOT_FOUND):
                err = " not found"
        if err is not None:
            sys.stdout.write(tree_preamble(state, depth + 1))
            if state.color:
                sys.stdout.write(BOLD_RED)
            sys.stdout.write(name)
            sys.stdout.write(" is not absolute\n")
            if state.color:
                sys.stdout.write(CLEAR)
        swap_remove(pending, idx)

    def check_search_paths(paths, found_reason):
        nonlocal exit_code, pending
        for search_path in paths:
            base = search_path if search_path.endswith("/") else search_path + "/"
            idx_inner = 0
            while idx_inner < len(pending):
                soname_name = pending[idx_inner]
                candidate = base + soname_name
                if len(candidate) >= MAX_PATH_LENGTH:
                    idx_inner += 1
                    continue
                state.found_all_needed[depth] = len(pending) <= 1
                code = recurse(candidate, depth + 1, state, Compat(False, elf_class, e_machine), found_reason)
                if code == ERR_DEPENDENCY_NOT_FOUND:
                    exit_code = ERR_DEPENDENCY_NOT_FOUND
                if code in (0, ERR_DEPENDENCY_NOT_FOUND):
                    swap_remove(pending, idx_inner)
                else:
                    idx_inner += 1

    # Search order follows the runtime linker behavior used by this tool.
    if runpath_paths is None:
        for level in range(depth, -1, -1):
            paths = state.rpath_offsets[level]
            if paths == SIZE_MAX or not pending:
                continue
            check_search_paths(paths, Found(RPATH, level))

    if pending and state.ld_library_paths is not None:
        check_search_paths(state.ld_library_paths, Found(LD_LIBRARY_PATH, 0))

    if pending and runpath_paths is not None:
        check_search_paths(runpath_paths, Found(RUNPATH, 0))

    if pending and not no_def_lib:
        check_search_paths(state.ld_so_conf_paths, Found(LD_SO_CONF, 0))

    if pending and not no_def_lib:
        check_search_paths(state.default_paths, Found(DEFAULT, 0))

    if pending:
        print_error(depth, pending, runpath_paths, state, no_def_lib)
        return ERR_DEPENDENCY_NOT_FOUND

    return exit_code


def print_help(state):
    """Print command help text with defaults and substitution variables.

    Args:
        state (LibTreeState): Runtime state used for defaults display.

    Returns:
        None.
    """
    sys.stdout.write(
        "Show the dynamic dependency tree of ELF files\n"
        "Usage: libtree [OPTION]... [--] FILE [FILES]...\n"
        "\n"
        "  -h, --help     Print help info\n"
        "      --version  Print version info\n"
        "\n"
        "File names starting with '-', for example '-.so', can be specified as follows:\n"
        "  libtree -- -.so\n"
        "\n"
        "Locating libs options:\n"
        "  -p, --path       Show the path of libraries instead of the soname\n"
        "  -v               Show libraries skipped by default*\n"
        "  -vv              Show dependencies of libraries skipped by default*\n"
        "  -vvv             Show dependencies of already encountered libraries\n"
        "  --ldconf <path>  Config file for extra search paths [%s]\n"
        "  --max-depth <n>  Limit library traversal to at most n levels of depth\n"
        "\n"
        "* For brevity, the following libraries are not shown by default:\n"
        "  " % state.ld_conf_file
    )
    cursor_x = 3
    for idx, item in enumerate(EXCLUDE_LIST):
        cursor_x += len(item)
        if cursor_x > 60:
            cursor_x = 3
            sys.stdout.write("\n  ")
        sys.stdout.write(item)
        if idx + 1 != len(EXCLUDE_LIST):
            sys.stdout.write(", ")
    sys.stdout.write(".\n\nThe following rpath/runpath substitutions are used:\n")
    sys.stdout.write("  PLATFORM       %s\n" % state.platform)
    sys.stdout.write("  LIB            %s\n" % state.lib)
    sys.stdout.write("  OSNAME         %s\n" % state.osname)
    sys.stdout.write("  OSREL          %s\n" % state.osrel)


def print_tree(paths, state):
    """Resolve and print dependency trees for all requested input files.

    Args:
        paths (list[str]): Input ELF files to analyze.
        state (LibTreeState): Runtime options and traversal caches.

    Returns:
        int: Final exit code (last non-zero error if any).
    """
    state.ld_so_conf_paths = parse_ld_config_file(state.ld_conf_file)
    state.ld_library_paths = parse_ld_library_path()
    state.default_paths = set_default_paths()
    exit_code = 0
    for item in paths:
        code = recurse(item, 0, state, Compat(True, 0, 0), Found(INPUT, 0))
        sys.stdout.flush()
        if code != 0:
            exit_code = code
            sys.stderr.write("Error [%s]: %s" % (item, ERROR_MESSAGES.get(code, "")))
        sys.stderr.flush()
    return exit_code


def main(argv):
    """Parse CLI arguments and run dependency traversal.

    Args:
        argv (list[str]): Raw command-line arguments, including argv[0].

    Returns:
        int: Process exit code.
    """
    state = LibTreeState()
    opt_help = False
    opt_version = False
    opt_raw = False
    positional = []

    idx = 1
    while idx < len(argv):
        arg = argv[idx]
        if opt_raw or not arg.startswith("-") or arg == "-":
            positional.append(arg)
            idx += 1
            continue
        if arg == "--":
            opt_raw = True
            idx += 1
            continue
        if arg.startswith("--"):
            if arg == "--version":
                opt_version = True
            elif arg == "--path":
                state.path = True
            elif arg == "--verbose":
                state.verbosity += 1
            elif arg == "--help":
                opt_help = True
            elif arg == "--ldconf":
                idx += 1
                if idx >= len(argv):
                    sys.stderr.write("Expected value after `--ldconf`\n")
                    return 1
                state.ld_conf_file = argv[idx]
            elif arg == "--max-depth":
                idx += 1
                if idx >= len(argv):
                    sys.stderr.write("Expected value after `--max-depth`\n")
                    return 1
                try:
                    state.max_depth = min(int(argv[idx], 10), MAX_RECURSION_DEPTH)
                except ValueError:
                    state.max_depth = 0
            else:
                sys.stderr.write("Unrecognized flag `%s`\n" % arg)
                return 1
            idx += 1
            continue
        for short_opt in arg[1:]:
            if short_opt == "h":
                opt_help = True
            elif short_opt == "p":
                state.path = True
            elif short_opt == "v":
                state.verbosity += 1
            else:
                sys.stderr.write("Unrecognized flag `-%s`\n" % arg[1:])
                return 1
        idx += 1

    if opt_help or (not opt_version and not positional):
        print_help(state)
        return 0 if opt_help else 1
    if opt_version:
        sys.stdout.write(__version__ + "\n")
        return 0
    return print_tree(positional, state)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
