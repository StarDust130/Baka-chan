"""Local embedding generation and exact, revision-scoped hybrid retrieval."""

import asyncio
from math import isfinite

import httpx
from fastembed import TextEmbedding
from sqlalchemy import case, func, literal, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from baka_chan.core.config import Settings
from baka_chan.core.exceptions import EmbeddingUnavailable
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

        self.model: TextEmbedding | None = None

    async def initialize(self) -> None:
        """Load provisioned weights once, before accepting requests."""
        if self.settings.embedding_provider != "fastembed":
            return
        async with self._slot:
            if self.model is None:
                self.model = await asyncio.to_thread(
                    TextEmbedding,
                    model_name=self.settings.embedding_model,
                    threads=2,
                    cache_dir=self.settings.embedding_cache_dir,
                    specific_model_path=self.settings.embedding_model_path,
                    local_files_only=True,
                )

    async def encode(
        self, texts: list[str], *, query: bool = False
    ) -> list[list[float] | None]:
        if self.key == "lexical":
            return [None] * len(texts)

        model = self.model
        if self.settings.embedding_provider == "fastembed" and model is None:
            raise EmbeddingUnavailable()

        def local_batch():
            assert model is not None
            vectors = (
                model.query_embed(texts)
                if query
                else model.passage_embed(texts, batch_size=16)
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
                        raise EmbeddingUnavailable()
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
            TimeoutError,
            ValueError,
            TypeError,
            KeyError,
            OSError,
            RuntimeError,
            httpx.HTTPError,
        ) as exc:
            raise EmbeddingUnavailable() from exc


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
    try:
        vector = (await provider.encode([query], query=True))[0]
    except EmbeddingUnavailable:
        # The pinned document snapshot is still safe to search locally.
        return index.search(query)
    # On tiny, already scoped snapshots an exact scan avoids ANN filtering losses.
    document = func.to_tsvector("simple", KnowledgeChunk.body)
    tsquery = func.plainto_tsquery("simple", " ".join(sorted(words)))
    rank = func.ts_rank_cd(document, tsquery)
    lexical_query = (
        select(
            KnowledgeChunk.position,
            literal("lexical").label("kind"),
            rank.label("score"),
        )
        .where(*scoped, document.op("@@")(tsquery))
        .order_by(rank.desc(), KnowledgeChunk.position)
        .limit(8)
    )
    candidates = lexical_query
    if vector is not None:
        # Existing vectors can have different lengths after a provider model change.
        distance = case(
            (
                func.vector_dims(KnowledgeChunk.embedding) == len(vector),
                KnowledgeChunk.embedding.cosine_distance(vector),
            ),
            else_=None,
        )
        semantic_query = (
            select(
                KnowledgeChunk.position,
                literal("semantic").label("kind"),
                (-distance).label("score"),
            )
            .where(*scoped, distance <= 1 - provider.settings.embedding_min_similarity)
            .order_by(distance, KnowledgeChunk.position)
            .limit(8)
        )
        combined = union_all(lexical_query, semantic_query).subquery()
        candidates = select(combined.c.position, combined.c.kind, combined.c.score)
    rows = (await session.execute(candidates)).all()
    lexical = [
        r.position
        for r in sorted(
            (r for r in rows if r.kind == "lexical"),
            key=lambda r: (-r.score, r.position),
        )
    ]
    semantic = [
        r.position
        for r in sorted(
            (r for r in rows if r.kind == "semantic"),
            key=lambda r: (-r.score, r.position),
        )
    ]
    # Retain Unicode word matches when the PostgreSQL locale tokenizes differently.
    lexical_seen = set(lexical)
    lexical.extend(
        pos
        for pos, (_, tokens) in enumerate(index.chunks)
        if pos not in lexical_seen and words <= tokens
    )
    if vector is None and not lexical:
        # Questions often include timing or wording absent from the document.
        # Require multiple matching terms before giving the agent a passage.
        query_stems = set(
            await session.scalar(
                select(func.tsvector_to_array(func.to_tsvector("english", query)))
            )
            or ()
        )
        stem_rows = await session.execute(
            select(
                KnowledgeChunk.position,
                func.tsvector_to_array(
                    func.to_tsvector("english", KnowledgeChunk.body)
                ),
            ).where(*scoped)
        )
        overlap = [
            (len(query_stems.intersection(stems)), position)
            for position, stems in stem_rows
        ]
        lexical = [
            position
            for matches, position in sorted(
                overlap, key=lambda item: (-item[0], item[1])
            )
            if matches >= 2 and matches * 2 >= len(query_stems)
        ][:3]
    scores: dict[int, float] = {}
    for ranking in [lexical, semantic]:
        for rank, pos in enumerate(ranking, 1):
            scores[pos] = scores.get(pos, 0) + 1 / (60 + rank)
    return tuple(
        index.chunks[pos][0]
        for pos in sorted(scores, key=lambda p: (-scores[p], p))[:3]
    )
