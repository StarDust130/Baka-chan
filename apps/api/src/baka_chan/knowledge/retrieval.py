"""Local embedding generation and exact, revision-scoped hybrid retrieval."""

import asyncio
from functools import cached_property
from math import isfinite

import httpx
from fastembed import TextEmbedding
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from baka_chan.core.config import Settings
from baka_chan.core.exceptions import DependencyUnavailable
from baka_chan.knowledge.library import Index, Passage, terms
from baka_chan.persistence.models import KnowledgeChunk


class Embeddings:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.key = (
            "lexical"
            if settings.embedding_provider == "lexical"
            else f"{settings.embedding_provider}:{settings.embedding_model}"
        )
        self._slot = asyncio.Lock()
        self._local_job: asyncio.Task | None = None

    @cached_property
    def model(self):
        return TextEmbedding(
            model_name=self.settings.embedding_model,
            threads=2,
            specific_model_path=self.settings.embedding_model_path,
        )

    async def encode(
        self, texts: list[str], *, query: bool = False
    ) -> list[list[float] | None]:
        if self.key == "lexical":
            return [None] * len(texts)

        def local_batch():
            vectors = (
                self.model.query_embed(texts)
                if query
                else self.model.passage_embed(texts, batch_size=16)
            )
            return [v.tolist() for v in vectors]

        try:
            async with asyncio.timeout(90), self._slot:
                if self.settings.embedding_provider == "ollama":
                    async with httpx.AsyncClient(timeout=30, trust_env=False) as client:
                        vectors = []
                        for offset in range(0, len(texts), 16):
                            batch = texts[offset : offset + 16]
                            response = await client.post(
                                "http://127.0.0.1:11434/api/embed",
                                json={
                                    "model": self.settings.embedding_model,
                                    "input": batch,
                                    "truncate": False,
                                },
                            )
                            response.raise_for_status()
                            values = response.json()["embeddings"]
                            if len(values) != len(batch):
                                raise ValueError("Invalid embedding count")
                            vectors.extend(values)
                else:
                    if self._local_job is not None and not self._local_job.done():
                        raise DependencyUnavailable()
                    self._local_job = asyncio.create_task(
                        asyncio.to_thread(local_batch)
                    )
                    # Thread inference cannot be interrupted. Retain ownership until it exits.
                    self._local_job.add_done_callback(
                        lambda task: task.exception() if not task.cancelled() else None
                    )
                    vectors = await asyncio.shield(self._local_job)
                if len(vectors) != len(texts) or any(
                    not 1 <= len(v) <= 16000
                    or len(v) != len(vectors[0])
                    or not all(isfinite(x) for x in v)
                    or not any(v)
                    for v in vectors
                ):
                    raise ValueError("Invalid embedding result")
                return vectors
        except (
            ValueError,
            TypeError,
            KeyError,
            OSError,
            RuntimeError,
            httpx.HTTPError,
        ) as exc:
            raise DependencyUnavailable() from exc


def scope(index: Index, key: str):
    return (
        KnowledgeChunk.organization_id == index.organization,
        KnowledgeChunk.agent_id == index.agent_id,
        KnowledgeChunk.revision == index.revision,
        KnowledgeChunk.model == key,
    )


async def hybrid(
    session: AsyncSession, index: Index, query: str, provider: Embeddings
) -> tuple[Passage, ...]:
    words = terms(query)
    if not words:
        return ()
    scoped = scope(index, provider.key)
    if (
        await session.scalar(select(KnowledgeChunk.position).where(*scoped).limit(1))
        is None
    ):
        return index.search(query)
    await session.rollback()
    vector = (await provider.encode([query], query=True))[0]
    # On tiny, already scoped snapshots an exact scan avoids ANN filtering losses.
    document = func.to_tsvector("simple", KnowledgeChunk.body)
    tsquery = func.plainto_tsquery("simple", " ".join(sorted(words)))
    lexical = list(
        await session.scalars(
            select(KnowledgeChunk.position)
            .where(*scoped, document.op("@@")(tsquery))
            .order_by(
                func.ts_rank_cd(document, tsquery).desc(), KnowledgeChunk.position
            )
            .limit(8)
        )
    )
    semantic = []
    if vector is not None:
        distance = KnowledgeChunk.embedding.cosine_distance(vector)
        semantic = list(
            await session.scalars(
                select(KnowledgeChunk.position)
                .where(
                    *scoped, distance <= 1 - provider.settings.embedding_min_similarity
                )
                .order_by(distance, KnowledgeChunk.position)
                .limit(8)
            )
        )
    # Retain Unicode word matches when the PostgreSQL locale tokenizes differently.
    lexical_seen = set(lexical)
    lexical.extend(
        pos
        for pos, (_, tokens) in enumerate(index.chunks)
        if pos not in lexical_seen and words <= tokens
    )
    scores: dict[int, float] = {}
    for ranking in [lexical, semantic]:
        for rank, pos in enumerate(ranking, 1):
            scores[pos] = scores.get(pos, 0) + 1 / (60 + rank)
    return tuple(
        index.chunks[pos][0]
        for pos in sorted(scores, key=lambda p: (-scores[p], p))[:3]
    )
