from app.seed_data import seed_knowledge_chunks
from app.services.retriever import KnowledgeRetriever


def test_search_returns_connection_chunks_for_type_c_displayport_query() -> None:
    retriever = KnowledgeRetriever(seed_knowledge_chunks())

    results = retriever.search("Type-C DisplayPort 应该怎么连接？", top_k=3)

    assert len(results) == 3
    assert any("Type-C" in item.chunk.body or "DisplayPort" in item.chunk.body for item in results)
    assert any(item.chunk.category == "connection" for item in results)


def test_search_returns_scenario_chunks_for_travel_and_gaming_query() -> None:
    retriever = KnowledgeRetriever(seed_knowledge_chunks())

    results = retriever.search("我经常出差，也想用大屏玩游戏。", top_k=4)

    categories = {item.chunk.category for item in results}
    combined = " ".join(item.chunk.body for item in results)
    assert "scenario" in categories
    assert "差旅" in combined or "游戏" in combined
