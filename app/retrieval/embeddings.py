"""Free embeddings that run on this machine, so they need no provider or API key."""

from fastembed import TextEmbedding
from langchain_core.embeddings import Embeddings


class LocalEmbeddings(Embeddings):
    """LangChain interface for FastEmbed (langchain-community, its old home, is retired)."""

    def __init__(self, model_name: str) -> None:
        self._model = TextEmbedding(model_name)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [vector.tolist() for vector in self._model.passage_embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        vector: list[float] = next(iter(self._model.query_embed(text))).tolist()
        return vector
 