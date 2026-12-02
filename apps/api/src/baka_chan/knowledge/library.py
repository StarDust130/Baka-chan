"""Bounded, extractive search over a published agent's curated text."""

import hashlib
import unicodedata
from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from baka_chan.agents.schemas import DefinitionModel, Name, Text


class Document(DefinitionModel):
    source: Name
    text: Text


class Library(DefinitionModel):
    documents: list[Document] = Field(min_length=1, max_length=32)

    @model_validator(mode="after")
    def bounded(self):
        if len({d.source for d in self.documents}) != len(self.documents):
            raise ValueError("Source names must be unique")
        if sum(len(d.text) for d in self.documents) > 65536:
            raise ValueError("Knowledge exceeds 65536 characters")
        return self

    def revision(self) -> str:
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()


class Search(DefinitionModel):
    query: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=512)
    ]


@dataclass(frozen=True)
class Passage:
    source: str
    number: int
    text: str


def terms(text: str) -> set[str]:
    normalized = unicodedata.normalize("NFKC", text).casefold()
    words = "".join(
        c if unicodedata.category(c)[0] in "LMN" else " " for c in normalized
    ).split()
    return set(words) - set(
        "a an are at by can do does for how i in is it me my of on the to what which with है हैं का की के क्या कितनी में".split()
    )


@dataclass(frozen=True)
class Index:
    organization: str
    agent_id: UUID
    revision: str
    chunks: tuple[tuple[Passage, frozenset[str]], ...]

    @classmethod
    def build(cls, organization: str, agent_id: UUID, library: Library):
        chunks = []
        for doc in library.documents:
            number = 0
            for line in doc.text.splitlines():
                words = line.split()
                paragraph = ""
                for word in words:
                    if len(word) > 900:
                        raise ValueError("Knowledge contains an oversized word")
                    if paragraph and len(paragraph) + len(word) + 1 > 900:
                        number += 1
                        chunks.append(Passage(doc.source, number, paragraph))
                        paragraph = ""
                    paragraph = (paragraph + " " + word).strip()
                if paragraph:
                    number += 1
                    chunks.append(Passage(doc.source, number, paragraph))
                if len(chunks) > 512:
                    raise ValueError("Knowledge exceeds 512 passages")
        return cls(
            organization,
            agent_id,
            library.revision(),
            tuple((p, frozenset(terms(p.text))) for p in chunks),
        )

    def search(self, query: str) -> tuple[Passage, ...]:
        required = terms(query)
        if not required:
            return ()
        matches = [
            (len(tokens), i, p)
            for i, (p, tokens) in enumerate(self.chunks)
            if required <= tokens
        ]
        return tuple(p for _, _, p in sorted(matches)[:3])
