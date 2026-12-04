"""Small labeled end-to-end benchmark with a real multilingual encoder."""

import asyncio

import pytest

from baka_chan.knowledge.files import extract

CASES = [
    ("What paperwork should I bring?", "Checklist"),
    ("कौन से कागजात लाने होंगे?", "Checklist"),
    ("When can I speak to customer support?", "Hours"),
    ("सहायता केंद्र कब खुलता है?", "Hours"),
    ("What is the weather forecast?", None),
    ("How much does customer service cost?", None),
    ("क्रिकेट मैच किसने जीता?", None),
    ("At what time does the help desk start taking calls?", "Hours"),
    ("Do I need to book an appointment before I visit?", None),
    ("What is the minimum property valuation?", None),
    ("मुझे कितनी ब्याज दर मिलेगी?", None),
]


@pytest.mark.asyncio
@pytest.mark.postgres
@pytest.mark.parametrize("embedding_provider", ["fastembed"], indirect=True)
async def test_bilingual_retrieval(client):
    headers = {"Authorization": "Bearer alice"}
    definition = {"name": "Reference", "instructions": "Answer from the documents."}

    async def create():
        return (
            "/api/v1/agents/"
            + (
                await client.post("/api/v1/agents", headers=headers, json=definition)
            ).json()["id"]
        )

    async def publish(url, docs):
        r = await client.post(
            url + "/knowledge", headers=headers, json={"documents": docs}
        )
        assert r.status_code == 201, r.text
        pin = r.json()["revision"]
        r = await client.put(
            url,
            headers=headers,
            json={
                "expected_revision": 1,
                "definition": {**definition, "knowledge_revision": pin},
            },
        )
        assert r.status_code == 200
        assert (
            await client.post(
                url + "/publish", headers=headers, json={"expected_revision": 2}
            )
        ).status_code == 200

    url = await create()
    await publish(
        url,
        [
            {
                "source": "Checklist",
                "text": "Required documents: bring your original property papers and proof of identity.",
            },
            {
                "source": "Hours",
                "text": "Customer service opening hours are Monday through Friday from 9 am to 5 pm.",
            },
        ],
    )
    other = await create()
    await publish(
        other, [{"source": "Private sports", "text": "क्रिकेट मैच भारत ने जीता।"}]
    )
    for query, expected in CASES:
        r = await client.post(
            url + "/versions/2/knowledge/search", headers=headers, json={"query": query}
        )
        assert r.status_code == 200, r.text
        sources = r.json()["sources"]
        assert (sources[0]["source"] if sources else None) == expected, (query, sources)
        assert all(s["source"] != "Private sports" for s in sources)

    # These queries deliberately document a remaining precision limit. The first
    # source is related, but lacks the fact needed to answer the question.
    for query, source, missing in [
        ("When does customer support open on Saturday?", "Hours", "Saturday"),
        ("क्या संपत्ति के दस्तावेज ऑनलाइन जमा कर सकता हूँ?", "Checklist", "online"),
    ]:
        response = await client.post(
            url + "/versions/2/knowledge/search", headers=headers, json={"query": query}
        )
        assert response.status_code == 200
        candidates = response.json()["sources"]
        assert candidates and candidates[0]["source"] == source
        assert missing.casefold() not in candidates[0]["text"].casefold()


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["facts.md", "facts.txt"])
async def test_text_files(name):
    assert (await extract(name, "मूल कागजात".encode())).documents[0].text == "मूल कागजात"


@pytest.mark.asyncio
async def test_pdf_extraction():
    # One-page PDF with a real text drawing operation and cross-reference table.
    stream = b"BT /F1 12 Tf 10 10 Td (Original documents) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
    ]
    data = b"%PDF-1.4\n"
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    start = len(data)
    data += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(
        b"%010d 00000 n \n" % n for n in offsets
    )
    data += b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % start
    assert (await extract("facts.pdf", data)).documents[0].text == "Original documents"
    with pytest.raises(ValueError):
        await extract("bad.pdf", b"broken")


@pytest.mark.asyncio
@pytest.mark.postgres
async def test_file_upload_and_database_full_text(client, app):
    from baka_chan.core.config import Settings
    from baka_chan.knowledge.retrieval import Embeddings

    app.state.embeddings = Embeddings(Settings(embedding_provider="lexical"))
    headers = {"Authorization": "Bearer alice"}
    definition = {"name": "Files", "instructions": "Use the sources."}
    created = await client.post("/api/v1/agents", headers=headers, json=definition)
    assert created.status_code == 201
    url = "/api/v1/agents/" + created.json()["id"]
    uploaded = await client.post(
        url + "/knowledge/files?filename=checklist.md",
        headers=headers,
        content=b"Bring the original property papers.",
    )
    assert uploaded.status_code == 201, uploaded.text
    bad = await client.post(
        url + "/knowledge/files?filename=bad.pdf", headers=headers, content=b"broken"
    )
    assert bad.status_code == 422
    too_large = await client.post(
        url + "/knowledge/files?filename=oversized.txt",
        headers=headers,
        content=b"x" * (2 * 1024 * 1024 + 1),
    )
    assert too_large.status_code == 413, too_large.text
    empty = await client.post(
        url + "/knowledge/files?filename=empty.md", headers=headers, content=b""
    )
    assert empty.status_code == 422
    assert (await client.get(url + "/knowledge", headers=headers)).json() == [
        uploaded.json()["revision"]
    ]
    changed = await client.put(
        url,
        headers=headers,
        json={
            "expected_revision": 1,
            "definition": {
                **definition,
                "knowledge_revision": uploaded.json()["revision"],
            },
        },
    )
    assert changed.status_code == 200
    assert (
        await client.post(
            url + "/publish", headers=headers, json={"expected_revision": 2}
        )
    ).status_code == 200
    found = await client.post(
        url + "/versions/2/knowledge/search",
        headers=headers,
        json={"query": "original property papers"},
    )
    assert found.json()["sources"][0]["source"] == "checklist.md"
    paraphrase = await client.post(
        url + "/versions/2/knowledge/search",
        headers=headers,
        json={"query": "original property paperwork needed"},
    )
    assert paraphrase.json()["sources"][0]["source"] == "checklist.md"
    unrelated = await client.post(
        url + "/versions/2/knowledge/search",
        headers=headers,
        json={"query": "property weather forecast"},
    )
    assert unrelated.json()["status"] == "not_found"


@pytest.mark.asyncio
@pytest.mark.postgres
async def test_upload_failure_retry_and_concurrent_publishable_revision(
    client, app, monkeypatch
):
    from baka_chan.core.exceptions import EmbeddingUnavailable

    headers = {"Authorization": "Bearer alice"}
    definition = {"name": "Files", "instructions": "Use the sources."}
    created = await client.post("/api/v1/agents", headers=headers, json=definition)
    assert created.status_code == 201
    url = "/api/v1/agents/" + created.json()["id"]
    payload = {"documents": [{"source": "FAQ", "text": "Only weekdays are supported."}]}
    provider = app.state.embeddings
    original = provider.encode

    async def unavailable(*args, **kwargs):
        raise EmbeddingUnavailable()

    monkeypatch.setattr(provider, "encode", unavailable)
    failed = await client.post(url + "/knowledge", headers=headers, json=payload)
    assert failed.status_code == 503
    assert (await client.get(url + "/knowledge", headers=headers)).json() == []
    monkeypatch.setattr(provider, "encode", original)
    first, second = await asyncio.gather(
        *(
            client.post(url + "/knowledge", headers=headers, json=payload)
            for _ in range(2)
        )
    )
    assert first.status_code == second.status_code == 201
    assert first.json() == second.json()
    assert (await client.get(url + "/knowledge", headers=headers)).json() == [
        first.json()["revision"]
    ]
