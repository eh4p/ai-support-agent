"""LlamaIndex loading and deterministic, section-preserving sentence chunks."""

import hashlib
import re
from pathlib import Path

from llama_index.core import Document, SimpleDirectoryReader
from llama_index.core.node_parser import SentenceSplitter
from llama_index.core.schema import TextNode
from llama_index.readers.file import FlatReader

from ai_support_agent.core.errors import RetrievalError

CHUNK_SIZE = 256
CHUNK_OVERLAP = 32


def load_nodes(corpus: Path) -> list[TextNode]:
    """Read Markdown with LlamaIndex and attach stable IDs to section-level chunks."""
    if not corpus.exists() or not list(corpus.glob("*.md")):
        raise RetrievalError("Knowledge base is empty; add Markdown documents and run ingestion.")
    documents = SimpleDirectoryReader(
        input_dir=str(corpus),
        exclude_hidden=False,
        required_exts=[".md"],
        file_extractor={".md": FlatReader()},
    ).load_data()
    splitter = SentenceSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        include_metadata=False,
    )
    nodes: list[TextNode] = []
    for document in sorted(documents, key=lambda d: d.metadata["file_name"]):
        text = document.text
        title = re.search(r"^# (.+)$", text, re.MULTILINE)
        if not title or "Fictional demo documentation." not in text or "Version:" not in text:
            raise RetrievalError(f"Malformed document: {document.metadata['file_name']}")
        doc_id = Path(document.metadata["file_name"]).stem
        sections = re.split(r"^## (.+)$", text, flags=re.MULTILINE)
        for i in range(1, len(sections), 2):
            section, body = sections[i], sections[i + 1].strip()
            if not body:
                raise RetrievalError(f"Empty section in {doc_id}: {section}")
            metadata = {
                "document_id": doc_id,
                "title": title.group(1),
                "section": section,
                "path": f"data/knowledge_base/{doc_id}.md",
                "status": "archived" if "Status: archived" in text else "current",
            }
            section_doc = Document(text=f"{title.group(1)} — {section}\n{body}", metadata=metadata)
            for index, node in enumerate(splitter.get_nodes_from_documents([section_doc])):
                if not isinstance(node, TextNode):
                    raise RetrievalError("Sentence splitter returned a non-text node.")
                node.metadata = metadata.copy()
                digest = hashlib.sha256(node.text.encode()).hexdigest()[:12]
                node.id_ = f"{doc_id}:{i // 2}:{index}:{digest}"
                node.metadata["chunk_id"] = node.id_
                node.excluded_embed_metadata_keys = ["path", "chunk_id", "document_id", "status"]
                node.excluded_llm_metadata_keys = list(node.metadata)
                nodes.append(node)
    if not nodes:
        raise RetrievalError("Documents need at least one nonempty level-two heading.")
    return nodes
