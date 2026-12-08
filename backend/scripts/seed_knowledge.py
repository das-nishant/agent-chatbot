"""CLI helper to seed default Knowledge Base entries or ingest a local text/markdown file."""
import argparse
from pathlib import Path

from app.db.session import init_db
from app.repository.knowledge_repository import knowledge_repository


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed or ingest files into AgentProject Knowledge Base.")
    parser.add_argument("--file", type=Path, help="Optional path to a .txt/.md file to ingest")
    parser.add_argument("--title", type=str, help="Optional title override for the ingested file")
    args = parser.parse_args()

    init_db()
    knowledge_repository.ensure_seeded()

    if args.file:
        content = args.file.read_text(encoding="utf-8")
        title = args.title or args.file.stem
        doc = knowledge_repository.add(title=title, content=content, source=str(args.file))
        print(f"Ingested #{doc['id']}: {doc['title']} ({doc['source']})")
    else:
        docs = knowledge_repository.list_all()
        print(f"Knowledge Base ready ({len(docs)} documents).")


if __name__ == "__main__":
    main()
