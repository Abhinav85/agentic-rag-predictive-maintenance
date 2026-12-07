"""Model providers in one place.

The inherited code hard-coded Ollama (llama3.2 + nomic-embed-text) in three
files. Running local models was too heavy for the development machine, so the
chat model is DeepSeek's hosted API and embeddings use Chroma's bundled
all-MiniLM-L6-v2 ONNX model, which runs on CPU with no server.

Both are configurable through environment variables so the choice stays an
engineering decision, not something baked into the agent code.
"""
import os

from dotenv import load_dotenv
from langchain_core.embeddings import Embeddings

# Load .env here: the inherited main.py called load_dotenv() *after* importing
# the graph, and app.py never called it, so keys were never picked up.
load_dotenv()

CHAT_MODEL = os.getenv("CHAT_MODEL", "deepseek-chat")


def get_chat_model():
    if os.getenv("CHAT_PROVIDER", "deepseek") == "ollama":
        # A small local model (e.g. CHAT_MODEL=qwen2.5:3b), run natively so it can use the GPU.
        # num_ctx: Ollama's default context window is shorter than the brief prompt.
        from langchain_ollama import ChatOllama
        return ChatOllama(model=CHAT_MODEL, temperature=0, num_ctx=int(os.getenv("OLLAMA_NUM_CTX", "16384")),
                          base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"))

    from langchain_deepseek import ChatDeepSeek

    if not os.getenv("DEEPSEEK_API_KEY"):
        raise RuntimeError("DEEPSEEK_API_KEY is not set (see .env.example)")
    return ChatDeepSeek(model=CHAT_MODEL, temperature=0, timeout=60, max_retries=2)


class LocalMiniLMEmbeddings(Embeddings):
    """LangChain wrapper around Chroma's default local ONNX embedder."""

    def __init__(self) -> None:
        from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

        self._fn = DefaultEmbeddingFunction()

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [list(map(float, v)) for v in self._fn(texts)]

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]


def get_embeddings() -> Embeddings:
    return LocalMiniLMEmbeddings()
