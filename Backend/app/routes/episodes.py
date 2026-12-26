from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from app.auth.dependencies import get_current_user
from app.database import supabase
from app.services.background_jobs import enqueue_episode

router = APIRouter(prefix="/briefings", tags=["Episodes"])


@router.post("/{briefing_id}/generate", status_code=status.HTTP_202_ACCEPTED)
async def generate_episode(
    briefing_id: UUID,
    user=Depends(get_current_user),
):
    briefing_response = (
        supabase.table("briefings")
        .select("id,topic,user_id")
        .eq("id", str(briefing_id))
        .eq("user_id", user["id"])
        .maybe_single()
        .execute()
    )
    briefing = briefing_response.data
    if not briefing:
        raise HTTPException(status_code=404, detail="Briefing not found")

    episode_response = supabase.table("episodes").insert({
        "briefing_id": str(briefing_id),
        "user_id": user["id"],
        "title": briefing["topic"],
        "status": "pending",
    }).execute()

    if not episode_response.data:
        raise HTTPException(status_code=500, detail="Failed to create episode")

    episode = episode_response.data[0]
    try:
        enqueue_episode(episode["id"], str(briefing_id), briefing["topic"])
    except Exception as error:
        # Do not leave an episode permanently pending if the queue insert fails.
        supabase.table("episodes").update({
            "status": "failed",
            "error_message": "Could not enqueue episode generation.",
        }).eq("id", episode["id"]).execute()
        raise HTTPException(status_code=503, detail="Episode queue is unavailable") from error

    return {
        "status": "accepted",
        "message": "Episode generation has been queued.",
        "episode": episode,
    }


@router.get("/{briefing_id}/episodes")
async def get_episodes(briefing_id: UUID, user=Depends(get_current_user)):
    briefing_response = (
        supabase.table("briefings")
        .select("id")
        .eq("id", str(briefing_id))
        .eq("user_id", user["id"])
        .maybe_single()
        .execute()
    )
    if not briefing_response.data:
        raise HTTPException(status_code=404, detail="Briefing not found")

    response = (
        supabase.table("episodes")
        .select("id,briefing_id,title,script,audio_url,status,error_message,generated_at,created_at")
        .eq("briefing_id", str(briefing_id))
        .eq("user_id", user["id"])
        .order("created_at", desc=True)
        .execute()
    )
    episodes = response.data or []
    episode_ids = [episode["id"] for episode in episodes]
    sources_by_episode: dict[str, list[dict]] = {episode_id: [] for episode_id in episode_ids}

    if episode_ids:
        sources_response = (
            supabase.table("sources")
            .select("id,episode_id,title,url,published_at")
            .in_("episode_id", episode_ids)
            .execute()
        )
        for source in sources_response.data or []:
            sources_by_episode.setdefault(source["episode_id"], []).append(source)

    for episode in episodes:
        episode["sources"] = sources_by_episode.get(episode["id"], [])
    return episodes
