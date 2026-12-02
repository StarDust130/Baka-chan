"""Download FastEmbed weights into the local cache before starting the API."""

from fastembed import TextEmbedding

from baka_chan.core.config import Settings


def main() -> None:
    settings = Settings()
    if settings.embedding_provider != "fastembed":
        raise SystemExit("Use EMBEDDING_PROVIDER=fastembed for this command.")
    if settings.embedding_model_path:
        raise SystemExit("Unset EMBEDDING_MODEL_PATH to provision the default cache.")
    TextEmbedding(
        model_name=settings.embedding_model,
        cache_dir=settings.embedding_cache_dir,
        threads=2,
        lazy_load=True,
    )
    print("Embedding weights are provisioned. Restart the API to load them.")


if __name__ == "__main__":
    main()
