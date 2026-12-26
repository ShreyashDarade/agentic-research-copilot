"""Hybrid (meaning plus keyword) search over a run's sources, stored in Qdrant."""

from uuid import NAMESPACE_URL, uuid5

from langchain_core.documents import Document
from langchain_qdrant import FastEmbedSparse, QdrantVectorStore, RetrievalMode
from langchain_text_splitters import RecursiveCharacterTextSplitter
from qdrant_client import models

from app.core.config import Settings
from app.retrieval.embeddings import LocalEmbeddings
from app.web.documents import SourceDocument


class EvidenceStore:
    def __init__(self, vector_store: QdrantVectorStore) -> None:
        self._vector_store = vector_store
        self._splitter = RecursiveCharacterTextSplitter(
            chunk_size=1_200, chunk_overlap=150, add_start_index=True
        )

    @classmethod
    def connect(cls, settings: Settings) -> "EvidenceStore":
        """Load the embedding models and create the collection if it does not exist."""
        vector_store = QdrantVectorStore.construct_instance(
            embedding=LocalEmbeddings(settings.dense_embedding_model),
            sparse_embedding=FastEmbedSparse(model_name=settings.sparse_embedding_model),
            retrieval_mode=RetrievalMode.HYBRID,
            client_options={"url": settings.qdrant_url},
            collection_name=settings.qdrant_collection,
            collection_create_options={"replication_factor": settings.qdrant_replication_factor},
        )
        vector_store.client.create_payload_index(
            settings.qdrant_collection,
            "metadata.run_id",
            field_schema=models.KeywordIndexParams(
                type=models.KeywordIndexType.KEYWORD, is_tenant=True
            ),
        )
        return cls(vector_store)

    async def add_sources(self, run_id: str, sources: list[SourceDocument]) -> None:
        passages = self._splitter.split_documents(
            Document(
                source.text,
                metadata={"run_id": run_id, "title": source.title, "url": source.url},
            )
            for source in sources
        )
        # Stable IDs: indexing the same run again overwrites its passages.
        ids = [
            str(uuid5(NAMESPACE_URL, f"{run_id}|{p.metadata['url']}|{p.metadata['start_index']}"))
            for p in passages
        ]
        await self._vector_store.aadd_documents(passages, ids=ids)

    async def search(
        self, run_id: str, question: str, *, limit: int, source_url: str | None = None
    ) -> list[Document]:
        """Find the passages closest to the question, in one source or in all of the run's."""
        return await self._vector_store.asimilarity_search(
            question, k=limit, filter=_matching(run_id, source_url)
        )

    def delete_run(self, run_id: str) -> None:
        self._vector_store.client.delete(
            self._vector_store.collection_name,
            points_selector=models.FilterSelector(filter=_matching(run_id)),
        )


def _matching(run_id: str, source_url: str | None = None) -> models.Filter:
    wanted = {"metadata.run_id": run_id}
    if source_url is not None:
        wanted["metadata.url"] = source_url
    return models.Filter(
        must=[
            models.FieldCondition(key=key, match=models.MatchValue(value=value))
            for key, value in wanted.items()
        ]
    )
 