import asyncio
from pathlib import Path
from time import perf_counter

from app.services.audio_synthesis import audio_synthesis_service


async def main():
    text = "Olá! Eu sou o NASC, seu assistente virtual."

    start = perf_counter()

    audio = await audio_synthesis_service.synthesize(text)

    elapsed = perf_counter() - start

    Path("test_synthesis.ogg").write_bytes(audio)

    print(f"Tempo: {elapsed:.2f}s")
    print(f"Tamanho: {len(audio) / 1024:.2f} KiB")
    print(f"Cabeçalho: {audio[:4]!r}")


if __name__ == "__main__":
    asyncio.run(main())
