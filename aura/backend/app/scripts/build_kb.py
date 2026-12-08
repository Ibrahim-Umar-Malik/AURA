"""Index the knowledge base (uploads/) into ChromaDB and try a few test queries.

    python -m app.scripts.build_kb                 # index new / changed documents only
    python -m app.scripts.build_kb --rebuild       # re-chunk and re-embed everything
    python -m app.scripts.build_kb --query "how do I return shoes?"
"""
import argparse
import asyncio
import logging


async def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--rebuild", action="store_true", help="re-index every document")
    parser.add_argument("--query", action="append", default=[], help="test query (repeatable)")
    args = parser.parse_args()

    from app.database import create_all_tables
    from app.services.rag_service import get_retriever, sync_knowledge_base

    await create_all_tables()
    summary = await sync_knowledge_base(force=args.rebuild)
    print("sync:", summary)

    retriever = get_retriever()
    for q in args.query:
        print(f"\n? {q}")
        for c in retriever.retrieve(q):
            first_line = c.text.split("\n", 1)[0]
            print(f"  {c.score:.2f}  {first_line}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    asyncio.run(main())
