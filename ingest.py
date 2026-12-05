import os
from langchain_community.document_loaders.csv_loader import CSVLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_chroma import Chroma
from providers import get_embeddings

from config import CHROMA_DIR, EXTRA_CORPUS_CSVS, MAINTENANCE_CSV

DATA_FILE = str(MAINTENANCE_CSV)
PERSIST_DIR = str(CHROMA_DIR)
COLLECTION_NAME = "maintenance-docs"

if not os.path.exists(DATA_FILE):
    raise FileNotFoundError(f"'{DATA_FILE}' not found.")

docs = CSVLoader(file_path=DATA_FILE).load()
for extra in EXTRA_CORPUS_CSVS:
    if extra.exists():
        docs += CSVLoader(file_path=str(extra)).load()

splitter = RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=50)
chunks = splitter.split_documents(docs)

embeddings = get_embeddings()


Chroma.from_documents(
    documents=chunks,
    embedding=embeddings,
    persist_directory=PERSIST_DIR,
    collection_name=COLLECTION_NAME,
)


print(f"Vector store built at '{PERSIST_DIR}' with {len(chunks)} chunks")

