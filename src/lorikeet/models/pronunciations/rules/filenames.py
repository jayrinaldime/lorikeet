"""Speak filenames and common dotfiles naturally (e.g. 'hello.txt' -> 'hello dot t x t')."""

from __future__ import annotations

import re

# Known file extensions mapped to their spoken form.
# Intentionally excludes common top-level domains (.com, .org, .net, .io, etc.)
# and single-letter extensions (.c, .h, .m, .r) to avoid false positives on
# domains, abbreviations, and property access.
_EXTENSION_SPOKEN: dict[str, str] = {
    # Plain text & docs
    "txt": "t x t",
    "md": "m d",
    "rst": "r s t",
    "rtf": "r t f",
    "pdf": "p d f",
    "doc": "doc",
    "docx": "doc x",
    "xls": "x l s",
    "xlsx": "x l s x",
    "ppt": "p p t",
    "pptx": "p p t x",
    "odt": "o d t",
    "ods": "o d s",
    "odp": "o d p",
    "epub": "e pub",
    "tex": "tex",
    "bib": "bib",
    "log": "log",
    # Data & config
    "json": "json",
    "jsonl": "json l",
    "ndjson": "n d json",
    "yaml": "yaml",
    "yml": "y m l",
    "toml": "toml",
    "xml": "x m l",
    "xsl": "x s l",
    "csv": "c s v",
    "tsv": "t s v",
    "ini": "i n i",
    "cfg": "c f g",
    "conf": "conf",
    "env": "env",
    "plist": "p list",
    "sql": "s q l",
    "sqlite": "s q lite",
    "db": "d b",
    "lock": "lock",
    # Web
    "html": "h t m l",
    "htm": "h t m",
    "css": "c s s",
    "scss": "s c s s",
    "sass": "sass",
    "less": "less",
    "js": "j s",
    "mjs": "m j s",
    "cjs": "c j s",
    "jsx": "j s x",
    "ts": "t s",
    "mts": "m t s",
    "cts": "c t s",
    "tsx": "t s x",
    "vue": "vue",
    "svelte": "svelte",
    "wasm": "wasm",
    "gql": "g q l",
    "graphql": "graph q l",
    # Programming languages & scripts
    "py": "p y",
    "pyi": "p y i",
    "pyc": "p y c",
    "ipynb": "i p y n b",
    "rs": "r s",
    "go": "go",
    "rb": "r b",
    "php": "p h p",
    "java": "java",
    "kt": "k t",
    "kts": "k t s",
    "swift": "swift",
    "dart": "dart",
    "cpp": "c p p",
    "cxx": "c x x",
    "cc": "c c",
    "hpp": "h p p",
    "hxx": "h x x",
    "cs": "c s",
    "fs": "f s",
    "ex": "e x",
    "exs": "e x s",
    "hs": "h s",
    "clj": "c l j",
    "cljs": "c l j s",
    "erl": "e r l",
    "lua": "lua",
    "jl": "j l",
    "ml": "m l",
    "zig": "zig",
    "nix": "nix",
    "scala": "scala",
    "groovy": "groovy",
    "vb": "v b",
    "asm": "a s m",
    "proto": "proto",
    "tf": "t f",
    "tfvars": "t f vars",
    "hcl": "h c l",
    "sh": "s h",
    "bash": "bash",
    "zsh": "z s h",
    "fish": "fish",
    "csh": "c s h",
    "bat": "bat",
    "cmd": "c m d",
    "ps1": "p s 1",
    # Images
    "png": "p n g",
    "jpg": "j p g",
    "jpeg": "j peg",
    "gif": "gif",
    "svg": "s v g",
    "webp": "web p",
    "bmp": "b m p",
    "ico": "i c o",
    "tif": "t i f",
    "tiff": "tiff",
    "heic": "h e i c",
    "avif": "a v i f",
    # Audio & video
    "mp3": "m p 3",
    "mp4": "m p 4",
    "m4a": "m 4 a",
    "m4v": "m 4 v",
    "wav": "wav",
    "flac": "flac",
    "aac": "a a c",
    "ogg": "ogg",
    "opus": "opus",
    "mov": "m o v",
    "mkv": "m k v",
    "avi": "a v i",
    "wmv": "w m v",
    "webm": "web m",
    # Archives, packages & binaries
    "zip": "zip",
    "tar": "tar",
    "gz": "g z",
    "tgz": "t g z",
    "bz2": "b z 2",
    "xz": "x z",
    "7z": "7 z",
    "rar": "rar",
    "zst": "z s t",
    "dmg": "d m g",
    "pkg": "p k g",
    "app": "app",
    "exe": "e x e",
    "msi": "m s i",
    "dll": "d l l",
    "dylib": "d y lib",
    "deb": "deb",
    "rpm": "r p m",
    "apk": "a p k",
    "ipa": "i p a",
    "iso": "i s o",
    "whl": "w h l",
    "jar": "jar",
    "war": "war",
    "bin": "bin",
    # Misc dev & security
    "tmp": "t m p",
    "bak": "b a k",
    "pem": "p e m",
    "crt": "c r t",
    "cert": "cert",
    "key": "key",
    "pub": "pub",
    "diff": "diff",
    "patch": "patch",
}

_DOTFILES: dict[str, str] = {
    "gitignore": "gitignore",
    "gitattributes": "gitattributes",
    "gitmodules": "gitmodules",
    "dockerignore": "dockerignore",
    "editorconfig": "editorconfig",
    "env": "env",
    "zshrc": "z s h r c",
    "zprofile": "z profile",
    "bashrc": "bash r c",
    "bash_profile": "bash profile",
    "vimrc": "vim r c",
    "npmrc": "n p m r c",
    "prettierrc": "prettier r c",
    "eslintrc": "e s lint r c",
    "htaccess": "h t access",
    "ds_store": "D S Store",
}

_EXT_ALT = "|".join(
    re.escape(ext) for ext in sorted(_EXTENSION_SPOKEN, key=len, reverse=True)
)
_DOTFILE_ALT = "|".join(
    re.escape(name) for name in sorted(_DOTFILES, key=len, reverse=True)
)

# Matches `stem.ext` (and compound forms like `archive.tar.gz`, `app.min.js`,
# `types.d.ts`). Negative lookbehind avoids email domains (`user@host.md`) or
# starting mid-identifier.
_FILENAME_RE = re.compile(
    rf"(?<![@\w.])([A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*)\.({_EXT_ALT})(?![A-Za-z0-9_])",
    re.IGNORECASE,
)

# Matches standalone common dotfiles like `.gitignore` or `.zshrc` (including
# after a path separator like `repo/.gitignore`).
_DOTFILE_RE = re.compile(
    rf"(?<![@\w.])\.({_DOTFILE_ALT})(?![A-Za-z0-9_])",
    re.IGNORECASE,
)


_CAMEL_BOUNDARY_RE = re.compile(r"([a-z0-9])([A-Z])")
_ACRONYM_BOUNDARY_RE = re.compile(r"([A-Z]+)([A-Z][a-z])")
_UNDERSCORE_RE = re.compile(r"_+")


def _humanize_stem(stem: str) -> str:
    """Split snake_case and camelCase/PascalCase in filename stems for clearer speech."""
    stem = _UNDERSCORE_RE.sub(" ", stem).strip()
    stem = _ACRONYM_BOUNDARY_RE.sub(r"\1 \2", stem)
    stem = _CAMEL_BOUNDARY_RE.sub(r"\1 \2", stem)
    return stem


def _speak_segment(segment: str) -> str:
    lower = segment.lower()
    if lower in _EXTENSION_SPOKEN:
        return _EXTENSION_SPOKEN[lower]
    return _humanize_stem(segment)


def apply(text: str) -> str:
    def _replace_filename(match: re.Match[str]) -> str:
        stem = match.group(1)
        ext = match.group(2)
        parts = stem.split(".")
        spoken_parts = [_humanize_stem(parts[0])] + [
            _speak_segment(p) for p in parts[1:]
        ]
        spoken_parts.append(_EXTENSION_SPOKEN[ext.lower()])
        return " dot ".join(spoken_parts)

    def _replace_dotfile(match: re.Match[str]) -> str:
        name = match.group(1)
        return f"dot {_DOTFILES[name.lower()]}"

    text = _FILENAME_RE.sub(_replace_filename, text)
    text = _DOTFILE_RE.sub(_replace_dotfile, text)
    return text
