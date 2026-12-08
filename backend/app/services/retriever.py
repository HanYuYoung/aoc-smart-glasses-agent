from __future__ import annotations

import hashlib
import math
import re
from collections import Counter

from app.models import KnowledgeChunk, RetrievalResult

try:
    import faiss
    import numpy as np
    from langchain_core.documents import Document
    from langchain_text_splitters import RecursiveCharacterTextSplitter
except Exception:  # pragma: no cover - fallback is covered by behavior tests
    faiss = None
    np = None
    Document = None
    RecursiveCharacterTextSplitter = None

try:
    from sklearn.decomposition import TruncatedSVD
    from sklearn.feature_extraction.text import TfidfVectorizer
except Exception:  # pragma: no cover
    TruncatedSVD = None
    TfidfVectorizer = None


TOKEN_RE = re.compile(r"[a-z0-9]+|[\u4e00-\u9fff]", re.I)

SYNONYM_REPLACEMENTS: list[tuple[str, str]] = [
    ("type-c", " typec "),
    ("type c", " typec "),
    ("usb-c", " typec "),
    ("usb c", " typec "),
    ("display port", " displayport "),
    ("displayport", " displayport "),
    ("dp口", " displayport "),
    ("dp输出", " displayport "),
    ("micro-oled", " microoled "),
    ("si-oled", " microoled "),
    ("硅基oled", " microoled "),
    ("steam deck", " steamdeck "),
    ("rog ally", " rogally "),
    ("办公", " 办公 office "),
    ("会议", " 会议 meeting "),
    ("汇报", " 汇报 presentation "),
    ("演示", " 演示 presentation "),
    ("学习", " 学习 study "),
    ("出差", " 出差 travel "),
    ("差旅", " 差旅 travel "),
    ("旅行", " 旅行 travel "),
    ("飞机", " 飞机 travel flight "),
    ("高铁", " 高铁 travel "),
    ("游戏", " 游戏 gaming "),
    ("电竞", " 电竞 gaming 120hz "),
    ("掌机", " 掌机 gaming steamdeck "),
    ("观影", " 观影 movie cinema "),
    ("电影", " 电影 movie cinema "),
    ("影院", " 影院 movie imax "),
    ("连接", " 连接 connection "),
    ("投屏", " 投屏 connection displayport "),
    ("直连", " 直连 connection displayport "),
    ("转接", " 转接 adapter connection "),
    ("近视", " 近视 myopia diopter "),
    ("度数", " 度数 myopia diopter "),
    ("屈光度", " 屈光度 myopia diopter "),
    ("散光", " 散光 myopia optics "),
    ("瞳距", " 瞳距 ipd optics 63.5mm "),
    ("出瞳", " 出瞳 eyebox optics "),
    ("重量", " 重量 weight 62g "),
    ("多重", " 多重 weight 62g "),
    ("多沉", " 多沉 weight 62g "),
    ("亮度", " 亮度 brightness 900nits "),
    ("尼特", " 尼特 brightness nits "),
    ("对比度", " 对比度 contrast 100000 "),
    ("色域", " 色域 dcip3 color "),
    ("刷新率", " 刷新率 refresh 120hz "),
    ("高刷", " 高刷 refresh 120hz "),
    ("黑屏", " 黑屏 nodisplay troubleshooting "),
    ("无画面", " 无画面 nodisplay troubleshooting "),
    ("没画面", " 没画面 nodisplay troubleshooting "),
    ("不亮", " 不亮 nodisplay troubleshooting "),
    ("模糊", " 模糊 blurry troubleshooting "),
    ("没声音", " 没声音 audio troubleshooting "),
    ("按键", " 按键 button osd "),
    ("保修", " 保修 warranty aftersales "),
    ("质保", " 质保 warranty aftersales "),
    ("售后", " 售后 warranty aftersales "),
    ("退货", " 退货 return refund aftersales "),
    ("退款", " 退款 return refund aftersales "),
    ("换货", " 换货 exchange return aftersales "),
    ("破损", " 破损 damaged aftersales "),
    ("缺件", " 缺件 missing aftersales "),
    ("少件", " 少件 missing aftersales "),
    ("物流", " 物流 shipping delivery orderlogistics "),
    ("快递", " 快递 shipping delivery orderlogistics "),
    ("发货", " 发货 shipping delivery orderlogistics "),
    ("配件", " 配件 accessories package orderlogistics "),
    ("包装", " 包装 package orderlogistics "),
    ("跑步", " 跑步 running outdoor "),
    ("骑行", " 骑行 cycling outdoor "),
    ("直播", " 直播 live outdoor "),
]


def normalize_text(text: str) -> str:
    normalized = text.lower()
    for source, target in SYNONYM_REPLACEMENTS:
        if source in normalized:
            normalized = normalized.replace(source, target)
    normalized = re.sub(r"\bdp\b", " displayport ", normalized)
    return normalized


def tokenize(text: str) -> list[str]:
    norm = normalize_text(text)
    unigrams = TOKEN_RE.findall(norm)
    bigrams: list[str] = []
    for idx in range(len(unigrams) - 1):
        left, right = unigrams[idx], unigrams[idx + 1]
        if len(left) == 1 and len(right) == 1 and "\u4e00" <= left <= "\u9fff" and "\u4e00" <= right <= "\u9fff":
            bigrams.append(left + right)
    return unigrams + bigrams


class KnowledgeRetriever:
    """Hybrid FAISS semantic vector (TF-IDF + TruncatedSVD LSA) + BM25 lexical + domain boost retriever."""

    def __init__(self, chunks: list[KnowledgeChunk]) -> None:
        self._embedding_dimension = 128
        self.chunks: list[KnowledgeChunk] = []
        self._chunk_vectors: list[Counter[str]] = []
        self._doc_lengths: list[int] = []
        self._avg_doc_len: float = 1.0
        self._idf: dict[str, float] = {}
        self._vectorizer = None
        self._svd = None
        self._faiss_index = None
        self.rebuild(chunks)

    def rebuild(self, chunks: list[KnowledgeChunk]) -> None:
        self.chunks = list(chunks)
        self._chunk_vectors = [self._vector_for_chunk(chunk) for chunk in self.chunks]
        self._doc_lengths = [max(1, sum(vec.values())) for vec in self._chunk_vectors]
        self._avg_doc_len = (sum(self._doc_lengths) / len(self._doc_lengths)) if self._doc_lengths else 1.0
        self._idf = self._build_idf()
        self._faiss_index = self._build_faiss_index()

    def search(
        self,
        query: str,
        top_k: int = 3,
        preferred_categories: set[str] | None = None,
        source_types: set[str] | None = None,
    ) -> list[RetrievalResult]:
        if not self.chunks:
            return []

        eligible_indices = [
            idx
            for idx, chunk in enumerate(self.chunks)
            if source_types is None or chunk.source_type in source_types
        ]
        if not eligible_indices:
            return []

        top_k = max(1, min(top_k, len(eligible_indices)))
        query_tokens = Counter(tokenize(query))
        if not query_tokens:
            return [RetrievalResult(chunk=self.chunks[idx], score=0.01) for idx in eligible_indices[:top_k]]

        faiss_scores = self._faiss_score_map(query)
        scored: list[RetrievalResult] = []
        for idx in eligible_indices:
            chunk = self.chunks[idx]
            doc_vec = self._chunk_vectors[idx]
            vec_score = max(0.0, faiss_scores.get(idx, 0.0)) * 10.0
            lex_score = self._bm25_score(query_tokens, doc_vec, self._doc_lengths[idx])
            boost_score = self._domain_boost(query, chunk, preferred_categories)
            total = vec_score + lex_score + boost_score
            if total > 0:
                scored.append(
                    RetrievalResult(
                        chunk=chunk,
                        score=round(max(total, 0.01), 4),
                        vector_score=round(vec_score, 4),
                        lexical_score=round(lex_score, 4),
                        boost_score=round(boost_score, 4),
                    )
                )

        if not scored:
            return [RetrievalResult(chunk=self.chunks[idx], score=0.01) for idx in eligible_indices[:top_k]]

        scored.sort(key=lambda item: item.score, reverse=True)
        if len(scored) < top_k:
            used = {item.chunk.id for item in scored}
            for idx in eligible_indices:
                chunk = self.chunks[idx]
                if chunk.id not in used:
                    scored.append(RetrievalResult(chunk=chunk, score=0.01))
                if len(scored) >= top_k:
                    break
        return scored[:top_k]

    def search_pdf(
        self,
        query: str,
        top_k: int = 3,
        preferred_categories: set[str] | None = None,
    ) -> list[RetrievalResult]:
        return self.search(
            query=query,
            top_k=top_k,
            preferred_categories=preferred_categories,
            source_types={"pdf", "document"},
        )

    @property
    def has_pdf_chunks(self) -> bool:
        return any(chunk.source_type in {"pdf", "document"} for chunk in self.chunks)

    @property
    def engine(self) -> str:
        if self._faiss_index is not None and self._vectorizer is not None:
            return "LangChain + TF-IDF/SVD Semantic FAISS + BM25"
        if self._faiss_index is not None:
            return "LangChain + FAISS + BM25 Hybrid"
        return "BM25 Hybrid Fallback"

    def split_long_text(self, text: str) -> list[str]:
        if RecursiveCharacterTextSplitter is None:
            return [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
        splitter = RecursiveCharacterTextSplitter(chunk_size=420, chunk_overlap=70)
        return splitter.split_text(text)

    def _vector_for_chunk(self, chunk: KnowledgeChunk) -> Counter[str]:
        weighted_text = " ".join(
            [
                chunk.title,
                chunk.title,
                chunk.category,
                " ".join(chunk.tags),
                " ".join(chunk.tags),
                chunk.body,
            ]
        )
        return Counter(tokenize(weighted_text))

    def _build_idf(self) -> dict[str, float]:
        document_count = max(1, len(self._chunk_vectors))
        document_frequency: Counter[str] = Counter()
        for vector in self._chunk_vectors:
            document_frequency.update(vector.keys())
        return {
            token: math.log(1.0 + (document_count - frequency + 0.5) / (frequency + 0.5)) + 0.5
            for token, frequency in document_frequency.items()
        }

    def _bm25_score(self, query: Counter[str], document: Counter[str], doc_len: int) -> float:
        k1 = 1.5
        b = 0.75
        score = 0.0
        for token, q_freq in query.items():
            tf = document.get(token, 0)
            if tf <= 0:
                continue
            idf = self._idf.get(token, 0.8)
            denom = tf + k1 * (1.0 - b + b * (doc_len / max(self._avg_doc_len, 1.0)))
            weight = 1.35 if len(token) >= 2 else 0.75
            score += idf * ((tf * (k1 + 1.0)) / denom) * min(q_freq, 3) * weight
        return score

    def _domain_boost(
        self,
        query: str,
        chunk: KnowledgeChunk,
        preferred_categories: set[str] | None,
    ) -> float:
        boost = 0.0
        if preferred_categories and chunk.category in preferred_categories:
            boost += 2.8

        normalized_query = normalize_text(query)
        normalized_chunk = normalize_text(f"{chunk.title} {' '.join(chunk.tags)} {chunk.body}")
        phrase_rules = [
            (("typec", "displayport", "iphone", "switch", "steamdeck", "ps5", "macbook"), "connection", 3.2),
            (("office", "meeting", "presentation", "study"), "scenario", 2.8),
            (("travel", "gaming", "movie", "imax", "outdoor"), "scenario", 2.8),
            (("nodisplay", "blurry", "osd", "button"), "troubleshooting", 3.2),
            (("myopia", "weight", "brightness", "microoled", "120hz", "ipd", "eyebox", "contrast"), "spec", 2.8),
            (("warranty", "aftersales", "return", "refund", "damaged", "missing"), "after_sales", 3.4),
            (("shipping", "delivery", "orderlogistics", "package", "accessories"), "order_logistics", 3.4),
        ]
        for keywords, category, bonus in phrase_rules:
            matched_keys = [kw for kw in keywords if kw in normalized_query]
            if matched_keys:
                if chunk.category == category:
                    boost += bonus
                for kw in matched_keys:
                    if kw in normalized_chunk:
                        boost += 1.6
        return boost

    def _build_faiss_index(self):
        if faiss is None or np is None or Document is None or not self.chunks:
            return None
        corpus = [
            normalize_text(f"{chunk.title}\n{' '.join(chunk.tags)}\n{chunk.body}")
            for chunk in self.chunks
        ]

        # Build true continuous TF-IDF + SVD semantic embedding space when scikit-learn is available
        if TfidfVectorizer is not None and TruncatedSVD is not None and len(corpus) >= 3:
            try:
                self._vectorizer = TfidfVectorizer(
                    analyzer="char_wb",
                    ngram_range=(1, 3),
                    min_df=1,
                    sublinear_tf=True,
                )
                tfidf_matrix = self._vectorizer.fit_transform(corpus)
                max_dim = min(self._embedding_dimension, tfidf_matrix.shape[0] - 1, tfidf_matrix.shape[1] - 1)
                if max_dim >= 2:
                    self._svd = TruncatedSVD(n_components=max_dim, random_state=42)
                    dense = self._svd.fit_transform(tfidf_matrix).astype("float32")
                else:
                    self._svd = None
                    dense = tfidf_matrix.toarray().astype("float32")
                norms = np.linalg.norm(dense, axis=1, keepdims=True)
                norms[norms == 0] = 1.0
                dense = dense / norms
                index = faiss.IndexFlatIP(dense.shape[1])
                index.add(dense)
                return index
            except Exception:
                self._vectorizer = None
                self._svd = None

        vectors = np.vstack([self._hash_embed(text) for text in corpus]).astype("float32")
        index = faiss.IndexFlatIP(vectors.shape[1])
        index.add(vectors)
        return index

    def _faiss_score_map(self, query: str) -> dict[int, float]:
        if self._faiss_index is None or np is None or not self.chunks:
            return {}
        query_norm = normalize_text(query)
        if self._vectorizer is not None:
            q_tfidf = self._vectorizer.transform([query_norm])
            q_dense = (
                self._svd.transform(q_tfidf).astype("float32")
                if self._svd is not None
                else q_tfidf.toarray().astype("float32")
            )
            norm = np.linalg.norm(q_dense)
            if norm > 0:
                q_dense = q_dense / norm
            query_vector = q_dense
        else:
            query_vector = self._hash_embed(query_norm).reshape(1, -1).astype("float32")

        scores, indices = self._faiss_index.search(query_vector, len(self.chunks))
        return {
            int(idx): float(raw_score)
            for raw_score, idx in zip(scores[0], indices[0])
            if idx >= 0
        }

    def _hash_embed(self, text: str):
        assert np is not None
        dim = 256
        vector = np.zeros(dim, dtype="float32")
        for token in tokenize(text):
            digest = hashlib.md5(token.encode("utf-8")).hexdigest()
            index = int(digest[:8], 16) % dim
            weight = self._idf.get(token, 1.0) * (1.4 if len(token) >= 2 else 0.8)
            vector[index] += weight
        norm = np.linalg.norm(vector)
        if norm > 0:
            vector = vector / norm
        return vector
