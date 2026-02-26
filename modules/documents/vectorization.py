"""Document vectorization service with chunking and Qdrant integration."""

import hashlib
from typing import List, Optional

from loguru import logger
from qdrant_client import QdrantClient, models
from qdrant_client.http.exceptions import ResponseHandlingException

from core.config import settings


class DocumentChunker:
    """Chunk documents into smaller pieces for vectorization."""

    def __init__(self, chunk_size: int = 1024, overlap: int = 200):
        """
        Initialize chunker.

        Args:
            chunk_size: Size of each chunk in characters
            overlap: Overlap between chunks in characters
        """
        self.chunk_size = chunk_size
        self.overlap = overlap

    def chunk_text(self, text: str, metadata: Optional[dict] = None) -> List[dict]:
        """
        Chunk text into overlapping pieces.

        Args:
            text: Text to chunk
            metadata: Optional metadata for chunks

        Returns:
            List of chunk dictionaries with text and metadata
        """
        chunks = []
        start = 0

        while start < len(text):
            end = start + self.chunk_size
            chunk_text = text[start:end]

            # Calculate chunk ID
            chunk_hash = hashlib.md5(f"{start}_{end}_{chunk_text}".encode()).hexdigest()[:8]

            chunks.append(
                {
                    "text": chunk_text,
                    "chunk_id": chunk_hash,
                    "start": start,
                    "end": end,
                    "metadata": metadata or {},
                }
            )

            start = end - self.overlap

        return chunks


class VectorizerClient:
    """Client for generating embeddings using Mistral API."""

    def __init__(self, api_key: str):
        """Initialize vectorizer client."""
        self.api_key = api_key
        try:
            from mistralai.client import MistralClient

            self.client = MistralClient(api_key=api_key)
        except ImportError:
            raise ImportError("mistralai package required. Install with: pip install mistralai")

    async def embed(self, text: str) -> Optional[List[float]]:
        """
        Generate embedding for text using Mistral API.

        Args:
            text: Text to embed

        Returns:
            Embedding vector or None if failed
        """
        try:
            from mistralai.models.embeddings import EmbedRequest

            request = EmbedRequest(model="mistral-embed", input=[text])
            embeddings = self.client.embeddings(request)

            if embeddings.data and len(embeddings.data) > 0:
                return embeddings.data[0].embedding

            logger.warning("No embedding returned from Mistral API")
            return None

        except Exception as e:
            logger.error(f"Failed to generate embedding: {e}")
            return None


class QdrantVectorStore:
    """Vector store using Qdrant."""

    def __init__(self, collection_name: str = "documents"):
        """
        Initialize Qdrant client.

        Args:
            collection_name: Name of the collection to use
        """
        self.collection_name = collection_name
        try:
            self.client = QdrantClient(
                host=settings.qdrant_host,
                port=settings.qdrant_port,
                timeout=30.0,
            )
        except Exception as e:
            logger.error(f"Failed to connect to Qdrant: {e}")
            self.client = None

    async def ensure_collection(self, vector_size: int = 1024):
        """
        Ensure collection exists, create if needed.

        Args:
            vector_size: Size of embedding vectors
        """
        if not self.client:
            logger.warning("Qdrant client not initialized")
            return

        try:
            # Check if collection exists
            collections = self.client.get_collections()
            collection_names = [coll.name for coll in collections.collections]

            if self.collection_name not in collection_names:
                logger.info(f"Creating Qdrant collection: {self.collection_name}")
                self.client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=models.VectorParams(
                        size=vector_size,
                        distance=models.Distance.COSINE,
                    ),
                )
                logger.info(f"✅ Collection created: {self.collection_name}")
            else:
                logger.debug(f"Collection exists: {self.collection_name}")

        except ResponseHandlingException as e:
            logger.error(f"Failed to manage collection: {e}")
        except Exception as e:
            logger.error(f"Unexpected error managing collection: {e}")

    async def index_chunks(
        self,
        document_id: int,
        chunks: List[dict],
        embeddings: List[List[float]],
        owner_id: int | None = None,
    ) -> bool:
        """
        Index document chunks with embeddings in Qdrant.

        Args:
            document_id: ID of the document
            chunks: List of chunk dictionaries
            embeddings: List of embedding vectors

        Returns:
            True if successful
        """
        if not self.client:
            logger.warning("Qdrant client not initialized")
            return False

        if len(chunks) != len(embeddings):
            logger.error(f"Chunk and embedding count mismatch: {len(chunks)} vs {len(embeddings)}")
            return False

        try:
            # Prepare points for upload
            points = []
            for i, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
                point_id = hash(f"{document_id}_{i}") & 0x7FFFFFFF  # Positive int

                points.append(
                    models.PointStruct(
                        id=point_id,
                        vector=embedding,
                        payload={
                            "owner_id": owner_id,
                            "document_id": document_id,
                            "chunk_id": chunk["chunk_id"],
                            "text": chunk["text"],
                            "start": chunk["start"],
                            "end": chunk["end"],
                            "metadata": chunk.get("metadata", {}),
                        },
                    )
                )

            # Upload points
            logger.info(f"Upserting {len(points)} points to Qdrant for document {document_id}")
            self.client.upsert(
                collection_name=self.collection_name,
                points=points,
            )

            logger.info(f"✅ Successfully indexed {len(points)} chunks for document {document_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to index chunks in Qdrant: {e}")
            return False

    async def get_chunk(self, document_id: int, chunk_id: str) -> Optional[dict]:
        """Retrieve chunk payload by document_id and chunk_id."""
        if not self.client:
            logger.warning("Qdrant client not initialized")
            return None

        try:
            from qdrant_client import models as qmodels

            flt = qmodels.Filter(
                must=[
                    qmodels.FieldCondition(
                        key="document_id", match=qmodels.MatchValue(value=document_id)
                    ),
                    qmodels.FieldCondition(key="chunk_id", match=qmodels.MatchText(text=chunk_id)),
                ]
            )

            scroll_res = self.client.scroll(
                collection_name=self.collection_name, filter=flt, limit=1
            )
            if not scroll_res:
                return None

            first = scroll_res[0]
            return getattr(first, "payload", None) or first.payload

        except Exception as e:
            logger.error(f"Failed to retrieve chunk from Qdrant: {e}")
            return None

    async def search(self, query_embedding: List[float], limit: int = 5) -> List[dict]:
        """
        Search for similar documents in Qdrant.

        Args:
            query_embedding: Embedding vector for query
            limit: Number of results to return

        Returns:
            List of search results
        """
        if not self.client:
            logger.warning("Qdrant client not initialized")
            return []

        try:
            results = self.client.search(
                collection_name=self.collection_name,
                query_vector=query_embedding,
                limit=limit,
                score_threshold=0.7,
            )

            return [
                {
                    "document_id": hit.payload.get("document_id"),
                    "chunk_id": hit.payload.get("chunk_id"),
                    "text": hit.payload.get("text"),
                    "score": hit.score,
                    "metadata": hit.payload.get("metadata", {}),
                }
                for hit in results
            ]

        except Exception as e:
            logger.error(f"Failed to search Qdrant: {e}")
            return []
