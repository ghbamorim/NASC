import subprocess
import wave

from fastapi import APIRouter, Depends, HTTPException, Response

from app.core.dependencies.channel_auth import verify_channel_api_key
from app.schemas.audio import AudioSynthesisRequest
from app.services.audio_synthesis import audio_synthesis_service

router = APIRouter(prefix="/audio", tags=["Audio"])


@router.post(
    "/synthesize",
    dependencies=[Depends(verify_channel_api_key)],
    response_class=Response,
    responses={
        200: {
            "content": {
                "audio/ogg": {
                    "schema": {
                        "type": "string",
                        "format": "binary",
                    }
                }
            }
        },
        401: {"description": "Invalid channel API key."},
        502: {"description": "Audio synthesis failed."},
        504: {"description": "Audio synthesis timed out."},
    },
)
async def synthesize_audio(data: AudioSynthesisRequest) -> Response:
    try:
        audio = await audio_synthesis_service.synthesize(data.text)
    except (TimeoutError, subprocess.TimeoutExpired) as exc:
        raise HTTPException(
            status_code=504,
            detail="Audio synthesis timed out.",
        ) from exc
    except (RuntimeError, ValueError, wave.Error, EOFError, OSError) as exc:
        raise HTTPException(
            status_code=502,
            detail="Audio synthesis failed.",
        ) from exc

    return Response(content=audio, media_type="audio/ogg")
