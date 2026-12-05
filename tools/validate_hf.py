#!/usr/bin/env python3
"""Independently compare every packaged TABLE2LATEX row with its original files."""
import argparse
from array import array
from contextlib import ExitStack
import hashlib
from io import BytesIO
from itertools import groupby
import json
from pathlib import Path
import re
import sqlite3
import tempfile
import traceback

import pyarrow as pa
import pyarrow.parquet as pq
from PIL import Image

COUNTS = {"train": 447321, "validation": 9322, "test": 9314}
COLUMNS = {"id", "image", "latex", "latex_body", "latex_tokenized", "source_index",
           "source_article", "render_type", "in_original_baseline"}
TYPES = {name: pa.string() for name in COLUMNS - {"image", "source_index", "in_original_baseline"}}
TYPES.update(image=pa.struct([("bytes", pa.binary()), ("path", pa.string())]),
             source_index=pa.int64(), in_original_baseline=pa.bool_())
PUBLICATION_METADATA = {"README.md", "CITATION.cff", "citation.bib", "LICENSE", "LICENSE.md", "LICENSE.txt"}
PUBLICATION_EXAMPLES = {"examples/table.png", "examples/table.tex"}


class SourceLines:
    """Independent seek-based reader of the original text, with bounded memory."""
    def __init__(self, path):
        self.handle = Path(path).open("rb")
        self.offsets = array("Q")
        while True:
            position = self.handle.tell()
            if not self.handle.readline():
                break
            self.offsets.append(position)

    def __len__(self):
        return len(self.offsets)

    def read(self, index):
        if index < 0 or index >= len(self):
            raise ValueError(f"Invalid original source index: {index}")
        self.handle.seek(self.offsets[index])
        data = self.handle.readline()
        if data.endswith(b"\n"):
            data = data[:-1]
        if data.endswith(b"\r"):
            data = data[:-1]
        return data.decode("utf-8")

    def close(self):
        self.handle.close()


def original_rows(path, stats):
    with Path(path).open("r", encoding="utf-8", newline="") as handle:
        for number, line in enumerate(handle, 1):
            fields = line.split()
            if not fields:
                stats["blank_lines"] += 1
                continue
            if len(fields) == 3:
                index, image_id, mode = int(fields[0]), fields[1], fields[2]
                filename = image_id + ".png"
            elif len(fields) == 2 and fields[0].endswith(".png"):
                filename, index, mode = fields[0], int(fields[1]), None
                image_id = filename[:-4]
            else:
                raise ValueError(f"Invalid original split syntax at {path.name}:{number}")
            if Path(filename).name != filename or not image_id:
                raise ValueError(f"Invalid original image filename at {path.name}:{number}")
            yield index, image_id, mode, filename, number


def enclosing_article(source):
    components = source.split("/")
    boundaries = [i for i, part in enumerate(components)
                  if part.endswith((".tar.gz", ".tgz", ".gz", ".tar"))]
    if boundaries:
        return "/".join(components[:boundaries[-1] + 1])
    if source.endswith(".tex"):
        raise ValueError(f"Original article cannot be identified: {source}")
    return source


def digest_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def save_report(path, report):
    temporary = Path(str(path) + ".tmp")
    temporary.write_text(json.dumps(report, indent=2) + "\n")
    temporary.replace(path)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate(dataset, source_root, sources_path, tokens_path, image_dir,
             split_paths, report_path, filtered_paths=None, expected=COUNTS):
    dataset, source_root = Path(dataset).resolve(), Path(source_root).resolve()
    image_dir, report_path = Path(image_dir).resolve(), Path(report_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("x") as handle:
        handle.write("{}\n")
    report = {"state": "checking_manifest", "dataset": str(dataset), "source_root": str(source_root),
              "parquet_shards_verified": 0, "original_files_verified": 0, "rows_verified": 0,
              "images_fully_decoded": 0, "split_counts": {}, "filtered_counts": {}, "context": {}}
    save_report(report_path, report)
    try:
        manifest = json.loads((dataset / "manifest.json").read_text())
        require(manifest["split_counts"] == expected, "Manifest split counts differ from expected benchmark counts")
        require(manifest["split_unit"] == "latex_source_file", "Manifest split unit differs from the original script")
        roles = {"sources": Path(sources_path).resolve(), "tokens": Path(tokens_path).resolve()}
        roles.update({f"split_{s}": Path(p).resolve() for s, p in split_paths.items()})
        if filtered_paths:
            require(set(filtered_paths) == set(COUNTS), "Provide all original filtered splits")
            roles.update({f"filtered_{s}": Path(p).resolve() for s, p in filtered_paths.items()})
        original_roles = set()
        for entry in manifest["original_files"]:
            report["context"] = {"original_file": entry["path"]}
            packaged = (dataset / entry["path"]).resolve()
            original = (source_root / entry["source_relative_path"]).resolve()
            require(packaged.is_relative_to(dataset / "original"), "Original-file path leaves dataset")
            require(original.is_relative_to(source_root), "Original source path leaves source root")
            role = entry["role"]
            original_roles.add(role)
            if role in roles:
                require(original == roles[role], f"Manifest points {role} at a different original file")
            elif not role.startswith("auxiliary_"):
                raise ValueError(f"Unexpected original metadata role: {role}")
            expected_hash = digest_file(original)
            require(packaged.stat().st_size == original.stat().st_size == entry["bytes"], "Original metadata byte counts differ")
            require(digest_file(packaged) == expected_hash == entry["sha256"], "Original metadata bytes differ")
            report["original_files_verified"] += 1
        require(set(roles).issubset(original_roles), "Required original metadata file was not exported")
        all_files = {(dataset / f["path"]).resolve(): f for f in manifest["files"]}
        require(len(all_files) == len(manifest["files"]), "Duplicate file entry in manifest")
        require(all(path.is_relative_to(dataset) for path in all_files), "Manifest path leaves dataset")
        original_paths = {(dataset / entry["path"]).resolve() for entry in manifest["original_files"]}
        shard_entries = {}
        for path, entry in all_files.items():
            if path in original_paths:
                continue
            match = re.fullmatch(r"(train|validation|test)-([0-9]{5})\.parquet", path.name)
            if path.parent == dataset / "data" and match:
                require(entry.get("split") == match.group(1), "Shard split differs from its filename")
                require(isinstance(entry.get("rows"), int) and entry["rows"] >= 0, "Invalid shard row count")
                shard_entries[path] = entry
            else:
                require((path.parent == dataset and path.name in PUBLICATION_METADATA)
                        or path.relative_to(dataset).as_posix() in PUBLICATION_EXAMPLES,
                        f"Unexpected packaged file: {entry['path']}")
        require(sum(item["rows"] for item in shard_entries.values()) == sum(expected.values()),
                "Total manifest shard rows differ from benchmark counts")
        actual = {p.resolve() for p in dataset.rglob("*") if p.is_file() and p != dataset / "manifest.json"}
        require(actual == set(all_files), "Unlisted or missing packaged files")
        for path, info in all_files.items():
            report.update(state="hashing_package", context={"file": info["path"]})
            save_report(report_path, report)
            require(path.stat().st_size == info["bytes"], f"Wrong byte count: {info['path']}")
            require(digest_file(path) == info["sha256"], f"Checksum mismatch: {info['path']}")
        sources, tokens = SourceLines(sources_path), SourceLines(tokens_path)
        with ExitStack() as stack, tempfile.TemporaryDirectory(prefix="table2latex-verify-", dir=report_path.parent) as temp:
            stack.callback(sources.close)
            stack.callback(tokens.close)
            require(len(sources) == len(tokens) == manifest["source_row_count"], "Original source/token counts differ")
            db = sqlite3.connect(Path(temp) / "verify.sqlite")
            stack.callback(db.close)
            db.executescript("""
                PRAGMA cache_size=-32768;
                CREATE TABLE seen(image_id TEXT PRIMARY KEY, split TEXT, source_index INTEGER);
                CREATE TABLE source_files(source TEXT PRIMARY KEY, split TEXT);
                CREATE TABLE articles(article TEXT, split TEXT, PRIMARY KEY(article, split));
                CREATE TABLE baseline(image_id TEXT PRIMARY KEY, split TEXT, source_index INTEGER);
            """)
            if filtered_paths:
                for split, path in filtered_paths.items():
                    count = 0
                    for index, identifier, _, _, _ in original_rows(Path(path), {"blank_lines": 0}):
                        db.execute("INSERT INTO baseline VALUES (?,?,?)", (identifier, split, index))
                        count += 1
                    report["filtered_counts"][split] = count
                require(report["filtered_counts"] == manifest["filtered_split_counts"], "Filtered counts differ")
            else:
                require(not manifest["filtered_split_counts"], "Filtered metadata exists but no original filtered files supplied")
            db.commit()
            blank_counts, empty_tokens, ordered_digest = {}, 0, hashlib.sha256()
            first_rows = {}
            for split in COUNTS:
                stats = {"blank_lines": 0}
                originals = iter(original_rows(Path(split_paths[split]), stats))
                count = 0
                paths = sorted((dataset / "data").glob(split + "-*.parquet"))
                require(paths, f"Missing Parquet for {split}")
                require([path.name for path in paths] == [f"{split}-{i:05d}.parquet" for i in range(len(paths))],
                        f"Nonconsecutive shard names for {split}")
                require(sum(shard_entries[path]["rows"] for path in paths) == expected[split],
                        f"Manifest rows differ for {split}")
                for path in paths:
                    parquet = pq.ParquetFile(path)
                    require(set(parquet.schema_arrow.names) == COLUMNS, f"Wrong columns: {path.name}")
                    require(all(parquet.schema_arrow.field(name).type == dtype for name, dtype in TYPES.items()),
                            f"Wrong column types: {path.name}")
                    metadata = json.loads(parquet.schema_arrow.metadata[b"huggingface"])
                    require(metadata["info"]["features"]["image"]["_type"] == "Image", "Missing Hugging Face Image feature")
                    require(parquet.metadata.num_rows == all_files[path.resolve()]["rows"], "Shard row count mismatch")
                    for batch in parquet.iter_batches(batch_size=32):
                        for row in batch.to_pylist():
                            reference = next(originals, None)
                            require(reference is not None, f"Extra packaged row in {split}")
                            index, identifier, mode, filename, line_number = reference
                            report["context"] = {"shard": path.name, "split": split, "row": count,
                                                 "original_line": line_number, "id": identifier, "source_index": index}
                            expected_text = sources.read(index)
                            separator = expected_text.find("\t")
                            require(separator > 0, "Invalid original source record")
                            article, raw_body = expected_text[:separator], expected_text[separator + 1:]
                            body = raw_body.replace("<__NEWLINE__>", "\n")
                            tokenized = tokens.read(index)
                            require(row["id"] == identifier and row["source_index"] == index, "Image/source mapping or row order changed")
                            require(row["source_article"] == article, "Source provenance changed")
                            require(row["render_type"] == mode, "Original rendering field changed")
                            require(row["latex_body"] == body, "Original source body changed")
                            require(row["latex"] == "\\begin{tabular}" + body + "\\end{tabular}", "Tabular wrapper differs")
                            require(row["latex_tokenized"] == tokenized, "Token target changed")
                            baseline = db.execute("SELECT split,source_index FROM baseline WHERE image_id=?", (identifier,)).fetchone()
                            if baseline:
                                require(baseline == (split, index), "Filtered mapping differs from full mapping")
                            require(row["in_original_baseline"] == (bool(baseline) if filtered_paths else None), "Filtered membership changed")
                            db.execute("INSERT INTO seen VALUES (?,?,?)", (identifier, split, index))
                            source_file = article.strip()
                            previous = db.execute("SELECT split FROM source_files WHERE source=?", (source_file,)).fetchone()
                            require(previous is None or previous[0] == split, "Source file crosses original splits")
                            db.execute("INSERT OR IGNORE INTO source_files VALUES (?,?)", (source_file, split))
                            group = enclosing_article(source_file)
                            db.execute("INSERT OR IGNORE INTO articles VALUES (?,?)", (group, split))
                            raw_image = (image_dir / filename).read_bytes()
                            require(row["image"]["path"] == filename, "Image filename changed")
                            require(row["image"]["bytes"] == raw_image, "Image bytes changed")
                            with Image.open(BytesIO(row["image"]["bytes"])) as image:
                                require(image.format == "PNG", "Original image is not PNG")
                                image.load()
                            ordered_digest.update((split + "\0" + identifier + "\0" + str(index) + "\0").encode())
                            ordered_digest.update(hashlib.sha256(raw_image).digest())
                            ordered_digest.update(hashlib.sha256(expected_text.encode()).digest())
                            ordered_digest.update(hashlib.sha256(tokenized.encode()).digest())
                            count += 1
                            report["rows_verified"] += 1
                            report["images_fully_decoded"] += 1
                            empty_tokens += not tokenized
                            first_rows.setdefault(split, identifier)
                    report["parquet_shards_verified"] += 1
                    db.commit()
                    report["state"] = "comparing_rows"
                    save_report(report_path, report)
                require(next(originals, None) is None, f"Missing packaged rows in {split}")
                require(count == expected[split], f"Wrong full count in {split}: {count}")
                blank_counts[split], report["split_counts"][split] = stats["blank_lines"], count
            require(report["parquet_shards_verified"] == len(shard_entries), "A manifest shard was not verified")
            require(report["rows_verified"] == sum(item["rows"] for item in shard_entries.values()),
                    "A manifest row was not verified")
            require(blank_counts == manifest["blank_split_lines"], "Blank-line accounting differs")
            require(empty_tokens == manifest["empty_token_targets"], "Empty token targets changed")
            require(db.execute("SELECT COUNT(*) FROM baseline b LEFT JOIN seen s USING(image_id) WHERE s.image_id IS NULL").fetchone()[0] == 0,
                    "Original filtered records absent from full data")
            report["source_file_count"] = db.execute("SELECT COUNT(*) FROM source_files").fetchone()[0]
            require(report["source_file_count"] == manifest["source_file_count"], "Source-file count differs")
            report["article_count"] = db.execute("SELECT COUNT(DISTINCT article) FROM articles").fetchone()[0]
            require(report["article_count"] == manifest["article_count"], "Article count differs")
            report["article_overlap"] = {
                "articles_in_multiple_splits": 0,
                "pairwise": {"train/validation": 0, "train/test": 0, "validation/test": 0},
            }
            query = db.execute("SELECT article,split FROM articles ORDER BY article,split")
            for _, rows in groupby(query, key=lambda row: row[0]):
                memberships = {split for article, split in rows}
                report["article_overlap"]["articles_in_multiple_splits"] += len(memberships) > 1
                for pair in report["article_overlap"]["pairwise"]:
                    report["article_overlap"]["pairwise"][pair] += set(pair.split("/")).issubset(memberships)
            require(report["article_overlap"] == manifest["article_overlap"], "Article-overlap counts differ")
            report["ordered_content_sha256"] = ordered_digest.hexdigest()
        from datasets import load_dataset
        report["loader_checks"] = {}
        for split, identifier in first_rows.items():
            stream = load_dataset("parquet", data_files={split: [str(p) for p in sorted((dataset / "data").glob(split + "-*.parquet"))]},
                                  split=split, streaming=True)
            example = next(iter(stream))
            require(example["id"] == identifier, "Streaming loader returned a different first record")
            example["image"].load()
            report["loader_checks"][split] = {"first_id": identifier, "image_size": list(example["image"].size)}
        report.update(state="passed", empty_token_targets=empty_tokens, blank_split_lines=blank_counts)
        save_report(report_path, report)
        return report
    except BaseException as error:
        report.update(state="failed", error_type=type(error).__name__, error=str(error), traceback=traceback.format_exc())
        save_report(report_path, report)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("dataset", "source-root", "sources", "tokens", "images", "report"):
        parser.add_argument("--" + name, type=Path, required=True)
    for split in COUNTS:
        parser.add_argument("--" + split, type=Path, required=True)
        parser.add_argument("--filtered-" + split, type=Path)
    args = parser.parse_args()
    filtered = {split: getattr(args, "filtered_" + split) for split in COUNTS}
    if any(filtered.values()) and not all(filtered.values()):
        parser.error("Provide all filtered split files or none")
    result = validate(args.dataset, args.source_root, args.sources, args.tokens, args.images,
                      {s: getattr(args, s) for s in COUNTS}, args.report,
                      filtered_paths=filtered if all(filtered.values()) else None)
    print(json.dumps({"state": result["state"], "rows_verified": result["rows_verified"], "report": str(args.report)}))


if __name__ == "__main__":
    main()
