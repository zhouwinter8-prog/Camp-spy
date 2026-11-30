"""Package the public/reference knowledge assets used by the Companion demo.

This deliberately excludes user data, SQLite files, vector indexes, logs,
runtime dependencies, and model weights. The package is a reproducible
knowledge/reference bundle, not a claim that the upstream data trained an API
model.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import pathlib
import shutil
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
STAMP = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).strftime("%Y%m%d-%H%M%S")
OUT = ROOT.parent / "交付" / f"companion-knowledge-base-{STAMP}"
STAGE = OUT / "companion-knowledge-base"

DATASETS = ["datasets/empatheticdialogues", "datasets/psydial", "datasets/cradle"]
FIRST_PARTY = [
    "README.md", "TECH-STACK.md", "SAFETY.md", "EMPATHETICDIALOGUES.md",
    "PSYDIAL.md", "RESPONSE-STRATEGY.md", "MEMORY.md", "MEMORY-PLUS.md",
    "EVENT-MEMORY.md", "RELATIONSHIP-MEMORY.md", "continuity.mjs",
    "empathy.mjs", "emotional-support.mjs", "emotion-tags.mjs", "safety.mjs",
    "response-strategy.mjs", "memory-enrichment.mjs", "event-memory.mjs",
    "relationship-memory.mjs", "memory-citations.mjs",
]

files: list[pathlib.Path] = []
for rel in DATASETS:
    base = ROOT / rel
    files.extend(p for p in base.rglob("*") if p.is_file())
for rel in FIRST_PARTY:
    p = ROOT / rel
    if p.is_file():
        files.append(p)

manifest = []
for source in sorted(set(files)):
    rel = source.relative_to(ROOT)
    target = STAGE / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)
    data = source.read_bytes()
    manifest.append({"path": rel.as_posix(), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})

readme = STAGE / "KNOWLEDGE-BASE.md"
readme.write_text(
    """# 小伴 Demo 知识库包

本包包含当前 demo 使用或参考的公开语料、危机预警数据、运行时检索/规则实现和许可说明。它们没有被上传给模型供应商，也没有更新 API 模型权重。运行时主要是本地示例检索、提示词拼接、危机标签判断和狭窄后备规则。

## 内容

- `datasets/empatheticdialogues/`：EmpatheticDialogues，共情表达示例，CC BY-NC 4.0。
- `datasets/psydial/`：PsyDial D4 长心理支持对话，Apache-2.0 数据集卡声明；本地切分用于衔接分析与评估。
- `datasets/cradle/`：CRADLE-Dialogue 多轮危机线索数据，Apache-2.0；用于 Alert/Confirm、ongoing/past 的开发评估，不是临床模型。
- 根目录 `.mjs` 与 `.md`：共情检索、回应策略、记忆来源控制、事件连续性、关系记忆和危机预警实现与说明。
- `MANIFEST.json`：每个文件的 SHA-256、大小和生成时间。

## 不包含

个人聊天和 SQLite、`data/vectors` 向量索引、日志、API 密钥、运行时依赖、模型权重。向量索引可能包含用户原话，需单独私密迁移。

## 使用边界

心理对话和危机数据用于工程验证与检索参考，不能替代专业判断、现实支持或临床评估。危机预警只在页面提示，不自动报警或通知他人。请分别阅读各数据集目录内的许可、数据卡和项目根目录的 `SAFETY.md`。
""",
    encoding="utf-8",
)
manifest.insert(0, {"path": "KNOWLEDGE-BASE.md", "bytes": readme.stat().st_size, "sha256": hashlib.sha256(readme.read_bytes()).hexdigest()})
(STAGE / "MANIFEST.json").write_text(json.dumps({"snapshot": STAMP, "files": manifest}, ensure_ascii=False, indent=2), encoding="utf-8")

archive = OUT / f"{OUT.name}.zip"
OUT.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
    for p in sorted(STAGE.rglob("*")):
        if p.is_file():
            zf.write(p, p.relative_to(OUT).as_posix())
if zipfile.ZipFile(archive).testzip():
    raise RuntimeError("Archive CRC check failed")
digest = hashlib.sha256(archive.read_bytes()).hexdigest()
(OUT / "SHA256SUMS.txt").write_text(f"{digest}  {archive.name}\n", encoding="utf-8")
print(json.dumps({"directory": str(OUT), "archive": str(archive), "files": len(manifest), "bytes": archive.stat().st_size, "sha256": digest}, ensure_ascii=False))

