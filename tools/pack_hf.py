#!/usr/bin/env python3
"""Package original TABLE2LATEX pairs and metadata as bounded Parquet shards."""
import argparse
from array import array
from contextlib import ExitStack
import hashlib
import json
import mmap
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import traceback

import pyarrow as pa
import pyarrow.parquet as pq
from datasets import Features, Image, Value
from PIL import Image as PILImage

EXPECTED = {"train": 447321, "validation": 9322, "test": 9314}
FEATURES = Features({
    "id": Value("string"), "image": Image(), "latex": Value("string"),
    "latex_body": Value("string"), "latex_tokenized": Value("string"),
    "source_index": Value("int64"), "source_article": Value("string"),
    "render_type": Value("string"), "in_original_baseline": Value("bool"),
})


def iter_lines(path):
    with Path(path).open(encoding="utf-8", newline="") as handle:
        for line in handle:
            yield line.removesuffix("\n").removesuffix("\r")


def lines(path):
    """Small-file test helper; full packaging uses indexed files."""
    return list(iter_lines(path))


class MappedLines:
    def __init__(self, path):
        self.handle = Path(path).open("rb")
        self.size = os.fstat(self.handle.fileno()).st_size
        self.mapping = mmap.mmap(self.handle.fileno(), 0, access=mmap.ACCESS_READ) if self.size else None
        self.offsets = array("Q")
        start = 0
        while start < self.size:
            self.offsets.append(start)
            end = self.mapping.find(b"\n", start)
            start = self.size if end < 0 else end + 1

    def __len__(self):
        return len(self.offsets)

    def __getitem__(self, index):
        if not 0 <= index < len(self):
            raise IndexError(index)
        end = self.offsets[index + 1] if index + 1 < len(self) else self.size
        return self.mapping[self.offsets[index]:end].removesuffix(b"\n").removesuffix(b"\r").decode("utf-8")

    def close(self):
        if self.mapping is not None:
            self.mapping.close()
        self.handle.close()


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def article_key(source):
    archives = list(re.finditer(r"\.(?:tar\.gz|tgz|gz|tar)(?=/|$)", source))
    if archives:
        return source[:archives[-1].end()]
    if source.endswith(".tex"):
        raise ValueError(f"Cannot identify the article archive for: {source}")
    return source


def parse_split_row(row):
    parts = row.split()
    if len(parts) == 3:
        index, identifier, rendering = parts
    elif len(parts) == 2 and parts[0].endswith(".png"):
        filename, index = parts
        identifier, rendering = filename[:-4], None
    else:
        raise ValueError(f"Unrecognized split row: {row}")
    if not identifier or Path(identifier).name != identifier or identifier in (".", ".."):
        raise ValueError(f"Invalid image identifier: {identifier}")
    return int(index), identifier, rendering


def atomic_json(path, value):
    temporary = Path(str(path) + ".tmp")
    temporary.write_text(json.dumps(value, indent=2) + "\n")
    temporary.replace(path)


def identity(path):
    stat = Path(path).stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def copy_original(source, target):
    before, digest = identity(source), hashlib.sha256()
    target.parent.mkdir(parents=True, exist_ok=True)
    with Path(source).open("rb") as fin, target.open("xb") as fout:
        for block in iter(lambda: fin.read(1024 * 1024), b""):
            digest.update(block)
            fout.write(block)
    if identity(source) != before:
        raise ValueError(f"Source changed during copying: {source}")
    return digest.hexdigest()


def package(sources_path, tokens_path, image_dir, split_paths, output,
            shard_rows=1000, expected=EXPECTED, max_shard_mib=256,
            filtered_paths=None, auxiliary_files=(), source_root=None):
    output, image_dir = Path(output), Path(image_dir).resolve()
    if output.exists():
        raise ValueError(f"Output already exists: {output}")
    if shard_rows < 1 or max_shard_mib < 1:
        raise ValueError("Shard limits must be positive")
    if set(split_paths) != set(EXPECTED) or set(expected) != set(EXPECTED):
        raise ValueError("Provide all three split files and counts")
    if filtered_paths is not None and set(filtered_paths) != set(EXPECTED):
        raise ValueError("Provide all three original filtered split files")
    roles = {"sources": Path(sources_path), "tokens": Path(tokens_path)}
    roles.update({f"split_{s}": Path(p) for s, p in split_paths.items()})
    if filtered_paths:
        roles.update({f"filtered_{s}": Path(p) for s, p in filtered_paths.items()})
    roles.update({f"auxiliary_{i}": Path(p) for i, p in enumerate(auxiliary_files)})
    source_root = Path(source_root).resolve() if source_root else Path(os.path.commonpath([str(p.resolve().parent) for p in roles.values()]))
    output.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".table2latex-", dir=output.parent))
    progress = {"state": "copying_metadata", "staging": str(staging), "completed_shards": []}
    atomic_json(staging / "progress.json", progress)
    db = None
    try:
        (staging / "data").mkdir()
        originals, saved_roles, saved_paths = [], {}, {}
        for role, source in roles.items():
            source = source.resolve()
            relative = source.relative_to(source_root)
            target = staging / "original" / relative
            if source not in saved_paths:
                saved_paths[source] = (target, copy_original(source, target))
            target, digest = saved_paths[source]
            saved_roles[role] = target
            originals.append({"role": role, "path": str(target.relative_to(staging)),
                              "source_filename": source.name, "source_relative_path": str(relative),
                              "bytes": target.stat().st_size, "sha256": digest})
        db = sqlite3.connect(staging / ".packing.sqlite")
        db.executescript("""
            PRAGMA cache_size=-32768;
            CREATE TABLE records(split TEXT, ordinal INTEGER, source_index INTEGER,
                                 image_id TEXT PRIMARY KEY, rendering TEXT);
            CREATE INDEX row_order ON records(split, ordinal);
            CREATE TABLE source_files(source TEXT PRIMARY KEY, split TEXT);
            CREATE TABLE articles(article TEXT, split TEXT, PRIMARY KEY(article, split));
            CREATE TABLE filtered(image_id TEXT PRIMARY KEY, split TEXT, source_index INTEGER);
        """)
        blanks, filtered_counts, counts = {}, {}, {}
        with ExitStack() as stack:
            sources, tokens = MappedLines(saved_roles["sources"]), MappedLines(saved_roles["tokens"])
            stack.callback(sources.close)
            stack.callback(tokens.close)
            if len(sources) != len(tokens):
                raise ValueError("Source and token lists have different row counts")
            progress["state"] = "checking_original_pairs"
            atomic_json(staging / "progress.json", progress)
            for split in EXPECTED:
                ordinal, blank = 0, 0
                for line_number, row in enumerate(iter_lines(saved_roles[f"split_{split}"]), 1):
                    if not row.strip():
                        blank += 1
                        continue
                    index, identifier, rendering = parse_split_row(row)
                    if not 0 <= index < len(sources):
                        raise ValueError(f"{split}:{line_number}: source index outside list: {index}")
                    article, separator, body = sources[index].partition("\t")
                    if not separator or not article or not body:
                        raise ValueError(f"Missing article or source at index {index}")
                    # The original split script groups the complete first source
                    # field, including its internal .tex filename, after strip().
                    source_file = article.strip()
                    old = db.execute("SELECT split FROM source_files WHERE source=?", (source_file,)).fetchone()
                    if old and old[0] != split:
                        raise ValueError(f"Original source file crosses splits: {source_file}")
                    db.execute("INSERT OR IGNORE INTO source_files VALUES (?,?)", (source_file, split))
                    db.execute("INSERT OR IGNORE INTO articles VALUES (?,?)", (article_key(source_file), split))
                    image_path = image_dir / (identifier + ".png")
                    if not image_path.resolve().is_relative_to(image_dir) or not image_path.is_file():
                        raise ValueError(f"Missing image or invalid path: {identifier}")
                    try:
                        db.execute("INSERT INTO records VALUES (?,?,?,?,?)", (split, ordinal, index, identifier, rendering))
                    except sqlite3.IntegrityError as error:
                        raise ValueError(f"Image occurs more than once: {identifier}") from error
                    ordinal += 1
                    if ordinal % 10000 == 0:
                        db.commit()
                        progress.update(checking_split=split, checked_rows=ordinal)
                        atomic_json(staging / "progress.json", progress)
                counts[split], blanks[split] = ordinal, blank
                if ordinal != expected[split]:
                    raise ValueError(f"{split}: expected {expected[split]}, found {ordinal}")
            db.commit()
            if filtered_paths:
                for split in EXPECTED:
                    count = 0
                    for row in iter_lines(saved_roles[f"filtered_{split}"]):
                        if not row.strip():
                            continue
                        index, identifier, _ = parse_split_row(row)
                        full = db.execute("SELECT split,source_index FROM records WHERE image_id=?", (identifier,)).fetchone()
                        if full != (split, index):
                            raise ValueError(f"Filtered row does not match original {split} split: {identifier} {index}")
                        try:
                            db.execute("INSERT INTO filtered VALUES (?,?,?)", (identifier, split, index))
                        except sqlite3.IntegrityError as error:
                            raise ValueError(f"Duplicate filtered row: {identifier}") from error
                        count += 1
                        if count % 10000 == 0:
                            progress.update(checking_filtered_split=split, checked_filtered_rows=count)
                            atomic_json(staging / "progress.json", progress)
                    filtered_counts[split] = count
                db.commit()
            files, empty_tokens, total_rows = [], 0, 0
            max_bytes = int(max_shard_mib * 1024 * 1024)
            for split in EXPECTED:
                batch, batch_bytes, shard_number = [], 0, 0

                def flush():
                    nonlocal batch, batch_bytes, shard_number
                    path = staging / "data" / f"{split}-{shard_number:05d}.parquet"
                    table = pa.Table.from_pylist(batch, schema=FEATURES.arrow_schema)
                    pq.write_table(table, path, compression="zstd", row_group_size=min(100, shard_rows))
                    entry = {"path": str(path.relative_to(staging)), "split": split, "rows": len(batch),
                             "bytes": path.stat().st_size, "sha256": sha256(path)}
                    files.append(entry)
                    progress.update(state="writing_parquet", rows_written=total_rows)
                    progress["completed_shards"].append(entry)
                    atomic_json(staging / "progress.json", progress)
                    batch, batch_bytes = [], 0
                    shard_number += 1

                query = "SELECT source_index,image_id,rendering,EXISTS(SELECT 1 FROM filtered f WHERE f.image_id=r.image_id) FROM records r WHERE split=? ORDER BY ordinal"
                for index, identifier, rendering, member in db.execute(query, (split,)):
                    article, raw_body = sources[index].split("\t", 1)
                    body, tokenized = raw_body.replace("<__NEWLINE__>", "\n"), tokens[index]
                    image_path = image_dir / (identifier + ".png")
                    estimate = image_path.stat().st_size + len(body.encode("utf-8")) * 2 + len(tokenized.encode("utf-8"))
                    if estimate > max_bytes:
                        raise ValueError(f"One row exceeds the shard payload budget: {identifier} ({estimate} bytes)")
                    if batch and (len(batch) >= shard_rows or batch_bytes + estimate > max_bytes):
                        flush()
                    before = identity(image_path)
                    image_bytes = image_path.read_bytes()
                    if identity(image_path) != before:
                        raise ValueError(f"Image changed during reading: {identifier}")
                    with PILImage.open(image_path) as image:
                        image.verify()
                    batch.append({"id": identifier, "image": {"path": image_path.name, "bytes": image_bytes},
                                  "latex": "\\begin{tabular}" + body + "\\end{tabular}", "latex_body": body,
                                  "latex_tokenized": tokenized, "source_index": index, "source_article": article,
                                  "render_type": rendering, "in_original_baseline": bool(member) if filtered_paths else None})
                    empty_tokens += not tokenized
                    total_rows += 1
                    batch_bytes += estimate
                if batch or shard_number == 0:
                    flush()
            source_file_count = db.execute("SELECT COUNT(*) FROM source_files").fetchone()[0]
            article_count = db.execute("SELECT COUNT(DISTINCT article) FROM articles").fetchone()[0]
            article_overlap = {
                "articles_in_multiple_splits": db.execute(
                    "SELECT COUNT(*) FROM (SELECT article FROM articles GROUP BY article HAVING COUNT(*)>1)"
                ).fetchone()[0],
                "pairwise": {
                    f"{first}/{second}": db.execute(
                        "SELECT COUNT(*) FROM articles a JOIN articles b USING(article) WHERE a.split=? AND b.split=?",
                        (first, second),
                    ).fetchone()[0]
                    for first, second in (("train", "validation"), ("train", "test"), ("validation", "test"))
                },
            }
            source_count = len(sources)
        db.close()
        db = None
        (staging / ".packing.sqlite").unlink()
        metadata = [{"path": str(p.relative_to(staging)), "bytes": p.stat().st_size, "sha256": h} for p, h in saved_paths.values()]
        manifest = {"dataset": "TABLE2LATEX-450K", "format_version": 1, "split_counts": counts,
                    "filtered_split_counts": filtered_counts, "blank_split_lines": blanks,
                    "split_unit": "latex_source_file", "source_file_count": source_file_count,
                    "article_count": article_count, "article_overlap": article_overlap,
                    "source_row_count": source_count, "empty_token_targets": empty_tokens,
                    "original_files": originals, "shard_limits": {"rows": shard_rows, "payload_mib": max_shard_mib},
                    "text_conversion": "latex_body replaces <__NEWLINE__> with newline; latex adds the tabular wrapper; original metadata files and PNG bytes are unchanged",
                    "files": files + metadata}
        atomic_json(staging / "manifest.json", manifest)
        (staging / "progress.json").unlink()
        if output.exists():
            raise ValueError(f"Output appeared before publication: {output}")
        staging.rename(output)
        return manifest
    except BaseException as error:
        if db is not None:
            db.commit()
            db.close()
        atomic_json(staging / "failure.json", {"error_type": type(error).__name__, "error": str(error),
                                               "traceback": traceback.format_exc(), "progress": progress})
        print(f"Packaging failed; evidence and partial output retained at {staging}", flush=True)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("sources", "tokens", "images", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    for split in EXPECTED:
        parser.add_argument(f"--{split}", type=Path, required=True)
        parser.add_argument(f"--filtered-{split}", type=Path)
    parser.add_argument("--source-root", type=Path)
    parser.add_argument("--auxiliary-file", type=Path, action="append", default=[])
    parser.add_argument("--shard-rows", type=int, default=1000)
    parser.add_argument("--max-shard-mib", type=int, default=256)
    args = parser.parse_args()
    filtered = {s: getattr(args, f"filtered_{s}") for s in EXPECTED}
    if any(filtered.values()) and not all(filtered.values()):
        parser.error("Provide all --filtered-* paths or none")
    manifest = package(args.sources, args.tokens, args.images,
                       {s: getattr(args, s) for s in EXPECTED}, args.output,
                       shard_rows=args.shard_rows, max_shard_mib=args.max_shard_mib,
                       filtered_paths=filtered if all(filtered.values()) else None,
                       auxiliary_files=args.auxiliary_file, source_root=args.source_root)
    print(json.dumps({"output": str(args.output), "split_counts": manifest["split_counts"]}))


if __name__ == "__main__":
    main()
