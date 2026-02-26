"""RAG (Retrieval-Augmented Generation) service for document search and citation."""

from typing import Any, Dict, List, Optional

from loguru import logger

from modules.documents.vectorization import QdrantVectorStore, VectorizerClient


class Citation:
    """Structured citation metadata."""

    def __init__(
        self,
        document_id: int,
        chunk_id: int,
        text: str,
        score: float,
        page: Optional[int] = None,
        paragraph: Optional[int] = None,
        start: Optional[int] = None,
        end: Optional[int] = None,
    ):
        self.document_id = document_id
        self.chunk_id = chunk_id
        self.text = text
        self.score = score
        self.page = page
        self.paragraph = paragraph
        self.start = start
        self.end = end

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "documentId": self.document_id,
            "chunkId": self.chunk_id,
            "text": self.text,
            "score": self.score,
            "page": self.page,
            "paragraph": self.paragraph,
            "start": self.start,
            "end": self.end,
        }


class RAGService:
    """Service for performing RAG search and returning citations."""

    def __init__(self, api_key: str):
        """Initialize RAG service with Mistral embeddings and Qdrant."""
        self.vectorizer = VectorizerClient(api_key=api_key)
        self.vector_store = QdrantVectorStore(collection_name="documents")

    async def search(
        self,
        query: str,
        top_k: int = 5,
        user_id: Optional[int] = None,
        document_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Search documents using RAG.

        Args:
            query: Search query
            top_k: Number of results to return
            user_id: Optional user_id to filter by document owner
            document_id: Optional document_id to search within

        Returns:
            Dict with citations and context
        """
        try:
            # Generate embedding for query
            logger.info(f"RAG search: query='{query[:100]}', top_k={top_k}")
            embedding = await self.vectorizer.embed(query)

            if not embedding:
                logger.warning("Failed to generate query embedding")
                return {"citations": [], "context": "", "query": query}

            # Search Qdrant
            results = await self.vector_store.search(query_embedding=embedding, limit=top_k)

            # Filter by user_id if provided (only owner's documents)
            if user_id:
                results = [r for r in results if r.get("owner_id") == user_id]

            # Filter by document_id if provided
            if document_id:
                results = [r for r in results if r.get("document_id") == document_id]

            # Build structured citations
            citations = [
                Citation(
                    document_id=r["document_id"],
                    chunk_id=r["chunk_id"],
                    text=r["text"],
                    score=r["score"],
                    page=r.get("metadata", {}).get("page"),
                    paragraph=r.get("metadata", {}).get("paragraph"),
                    start=r.get("metadata", {}).get("start"),
                    end=r.get("metadata", {}).get("end"),
                )
                for r in results
            ]

            # Build context from top results
            context = "\n\n---\n\n".join(
                [
                    f"[Doc {r['document_id']}, Chunk {r['chunk_id']}]\n{r['text']}"
                    for r in results[:3]
                ]
            )

            logger.info(f"RAG search returned {len(citations)} citations")
            return {
                "citations": [c.to_dict() for c in citations],
                "context": context,
                "query": query,
            }

        except Exception as e:
            logger.error(f"RAG search failed: {e}")
            return {
                "citations": [],
                "context": "",
                "query": query,
                "error": str(e),
            }
