import pytest
from src.rag.retriever import RAGRetriever


@pytest.mark.unit
def test_rag_retrieval_accuracy():
    retriever = RAGRetriever()
    query = "получи последний элемент из массива email"
    results = retriever.find_similar(query, top_k=1)
    assert len(results) == 1
    # New shape: RagDoc has kind/title/body
    doc = results[0]
    assert doc.kind == "example"
    assert "wf.vars.emails[#wf.vars.emails]" in doc.body


@pytest.mark.unit
def test_rag_empty_query():
    retriever = RAGRetriever()
    results = retriever.find_similar("", top_k=1)
    assert isinstance(results, list)
