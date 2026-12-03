"""Retrieval engine for grounding rubric explanations with benchmark evidence.

Uses TF-IDF / lexical vectorization to retrieve relevant past exam answers,
faculty benchmark notes, syllabus learning outcomes, and answer-key evidence.
"""

from __future__ import annotations

import json
import math
import os
import re
from typing import Any, Dict, List, Optional
from exam_rubric_assistant.models.schema import Criterion, RetrievedEvidence


class EvidenceRetriever:
    """Indexes evidence documents and retrieves top matches for criteria and descriptors."""

    def __init__(self):
        self.documents: List[RetrievedEvidence] = []
        self._vocabulary: Dict[str, int] = {}
        self._doc_frequencies: Dict[str, int] = {}
        self._doc_vectors: List[Dict[int, float]] = []

    def load_from_json(self, json_path: str) -> int:
        """Loads benchmark evidence documents from a JSON file."""
        if not os.path.exists(json_path):
            return 0
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        added = 0
        for item in data:
            doc = RetrievedEvidence(
                evidence_id=item.get("evidence_id", f"ev-{len(self.documents)+1}"),
                source_type=item.get("source_type", "past_exam"),
                title=item.get("title", "Benchmark Record"),
                content=item.get("content", ""),
                relevance_score=0.0,
                matched_criterion_id=item.get("matched_criterion_id"),
                metadata=item.get("metadata", {}),
            )
            self.add_document(doc)
            added += 1
        self._reindex()
        return added

    def add_document(self, doc: RetrievedEvidence) -> None:
        """Adds a single evidence document."""
        self.documents.append(doc)
        self._reindex()

    def _tokenize(self, text: str) -> List[str]:
        """Simple lowercase word tokenizer."""
        return re.findall(r"\b[a-z0-9_]{2,}\b", text.lower())

    def _reindex(self) -> None:
        """Computes TF-IDF index over all loaded documents."""
        self._vocabulary.clear()
        self._doc_frequencies.clear()
        self._doc_vectors.clear()

        if not self.documents:
            return

        doc_tokens_list = []
        for doc in self.documents:
            full_text = f"{doc.title} {doc.source_type} {doc.content}"
            tokens = self._tokenize(full_text)
            doc_tokens_list.append(tokens)
            unique_tokens = set(tokens)
            for t in unique_tokens:
                if t not in self._vocabulary:
                    self._vocabulary[t] = len(self._vocabulary)
                self._doc_frequencies[t] = self._doc_frequencies.get(t, 0) + 1

        n_docs = len(self.documents)
        for tokens in doc_tokens_list:
            tf: Dict[int, float] = {}
            for t in tokens:
                idx = self._vocabulary[t]
                tf[idx] = tf.get(idx, 0.0) + 1.0

            # Compute TF-IDF vector with unit norm
            vector: Dict[int, float] = {}
            norm = 0.0
            for idx, count in tf.items():
                # find token string
                token_str = [k for k, v in self._vocabulary.items() if v == idx][0]
                df = self._doc_frequencies.get(token_str, 1)
                idf = math.log((n_docs + 1) / (df + 1)) + 1.0
                val = count * idf
                vector[idx] = val
                norm += val * val

            norm = math.sqrt(norm) if norm > 0 else 1.0
            normalized = {idx: v / norm for idx, v in vector.items()}
            self._doc_vectors.append(normalized)

    def retrieve_for_criterion(
        self,
        criterion: Criterion,
        top_k: int = 3,
        threshold: float = 0.05,
    ) -> List[RetrievedEvidence]:
        """Retrieves most relevant benchmark documents for a given criterion and its bands."""
        if not self.documents:
            return []

        # Formulate query text from title, description, anchors, and band descriptors
        query_parts = [criterion.title, criterion.description]
        query_parts.extend(criterion.answer_key_anchors)
        for b in criterion.bands:
            query_parts.append(b.label)
            query_parts.append(b.descriptor)
        query_text = " ".join(query_parts)

        return self.search(query_text, top_k=top_k, threshold=threshold)

    def search(
        self,
        query: str,
        top_k: int = 3,
        threshold: float = 0.05,
    ) -> List[RetrievedEvidence]:
        """Performs cosine similarity search against indexed evidence documents."""
        if not self.documents or not self._doc_vectors:
            return []

        query_tokens = self._tokenize(query)
        if not query_tokens:
            return []

        n_docs = len(self.documents)
        q_tf: Dict[int, float] = {}
        for t in query_tokens:
            if t in self._vocabulary:
                idx = self._vocabulary[t]
                q_tf[idx] = q_tf.get(idx, 0.0) + 1.0

        if not q_tf:
            # Fallback keyword overlap
            return self._fallback_keyword_search(query_tokens, top_k)

        # Compute query vector
        q_vec: Dict[int, float] = {}
        q_norm = 0.0
        for idx, count in q_tf.items():
            token_str = [k for k, v in self._vocabulary.items() if v == idx][0]
            df = self._doc_frequencies.get(token_str, 1)
            idf = math.log((n_docs + 1) / (df + 1)) + 1.0
            val = count * idf
            q_vec[idx] = val
            q_norm += val * val

        q_norm = math.sqrt(q_norm) if q_norm > 0 else 1.0
        q_norm_vec = {idx: v / q_norm for idx, v in q_vec.items()}

        scores: List[tuple[int, float]] = []
        for i, doc_vec in enumerate(self._doc_vectors):
            dot = sum(v * doc_vec.get(idx, 0.0) for idx, v in q_norm_vec.items())
            if dot >= threshold:
                scores.append((i, dot))

        scores.sort(key=lambda x: x[1], reverse=True)
        results: List[RetrievedEvidence] = []
        for idx, score in scores[:top_k]:
            orig = self.documents[idx]
            match_doc = orig.model_copy()
            match_doc.relevance_score = round(score, 3)
            results.append(match_doc)

        return results

    def _fallback_keyword_search(self, tokens: List[str], top_k: int) -> List[RetrievedEvidence]:
        """Simple keyword matching fallback."""
        scores: List[tuple[int, float]] = []
        t_set = set(tokens)
        for i, doc in enumerate(self.documents):
            doc_tokens = set(self._tokenize(doc.title + " " + doc.content))
            common = len(t_set.intersection(doc_tokens))
            if common > 0:
                scores.append((i, float(common) / max(len(t_set), 1)))
        scores.sort(key=lambda x: x[1], reverse=True)
        results = []
        for idx, score in scores[:top_k]:
            orig = self.documents[idx]
            match_doc = orig.model_copy()
            match_doc.relevance_score = round(score, 3)
            results.append(match_doc)
        return results
