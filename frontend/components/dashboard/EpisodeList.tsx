"use client";

import { memo, useEffect, useState } from "react";
import { apiRequest } from "@/lib/api";
import { supabase } from "@/lib/supabase/client";

interface Episode {
  id: string;
  briefing_id: string;
  title: string;
  script?: string;
  audio_url?: string;
  status: string;
  error_message?: string;
  generated_at?: string;
  created_at: string;
  sources?: { id?: string; title: string; url: string; published_at?: string | null }[];
}

interface EpisodeListProps {
  briefingId: string;
}

function EpisodeList({ briefingId }: EpisodeListProps) {
  const [episodes, setEpisodes] = useState<Episode[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let isMounted = true;

    const fetchEpisodes = async () => {
      try {
        setLoading(true);
        setError("");

        const data = await apiRequest(
          `/briefings/${briefingId}/episodes`
        );

        if (isMounted) {
          setEpisodes(data || []);
        }
      } catch (error) {
        if (isMounted) {
          setError(
            error instanceof Error
              ? error.message
              : "Failed to load episodes."
          );
        }
      } finally {
        if (isMounted) {
          setLoading(false);
        }
      }
    };

    fetchEpisodes();

    /*
     * Supabase Realtime subscription
     *
     * This listens for:
     * - INSERT: a new episode is created
     * - UPDATE: episode status changes
     * - DELETE: an episode is deleted
     */
    const channel = supabase
      .channel(`episodes-${briefingId}`)
      .on(
        "postgres_changes",
        {
          event: "*",
          schema: "public",
          table: "episodes",
          filter: `briefing_id=eq.${briefingId}`,
        },
        (payload) => {
          // console.log("Realtime episode update:", payload);

          if (!isMounted) {
            return;
          }

          /*
           * New episode created
           */
          if (payload.eventType === "INSERT") {
            const newEpisode = payload.new as Episode;

            setEpisodes((previousEpisodes) => {
              // Prevent duplicate episodes
              if (
                previousEpisodes.some(
                  (episode) => episode.id === newEpisode.id
                )
              ) {
                return previousEpisodes;
              }

              return [newEpisode, ...previousEpisodes];
            });
          }

          /*
           * Existing episode updated
           *
           * This is what makes:
           *
           * pending
           *     ↓
           * researching
           *     ↓
           * generating_script
           *     ↓
           * generating_audio
           *     ↓
           * ready
           *
           * appear automatically in the UI.
           */
          if (payload.eventType === "UPDATE") {
            const updatedEpisode = payload.new as Episode;

            setEpisodes((previousEpisodes) =>
              previousEpisodes.map((episode) =>
                episode.id === updatedEpisode.id
                  ? { ...episode, ...updatedEpisode }
                  : episode
              )
            );

            // Sources are stored in a related table, so refresh the episode
            // payload when generation completes to include its citations.
            if (updatedEpisode.status === "ready") {
              void apiRequest(`/briefings/${briefingId}/episodes`)
                .then((latestEpisodes) => {
                  if (!isMounted) return;
                  setEpisodes(latestEpisodes || []);
                })
                .catch((refreshError) => {
                  console.error("Could not refresh episode sources:", refreshError);
                });
            }
          }

          /*
           * Episode deleted
           */
          if (payload.eventType === "DELETE") {
            setEpisodes((previousEpisodes) =>
              previousEpisodes.filter(
                (episode) => episode.id !== payload.old.id
              )
            );
          }
        }
      )
      .subscribe((status) => {
        // console.log(
        //   `Realtime subscription for briefing ${briefingId}:`,
        //   status
        // );
      });

    /*
     * Cleanup
     *
     * When the component is removed or briefingId changes,
     * unsubscribe from the realtime channel.
     */
    return () => {
      isMounted = false;
      supabase.removeChannel(channel);
    };
  }, [briefingId]);

  /*
   * Convert backend status values into user-friendly text.
   */
  const getStatusText = (status: string) => {
    switch (status) {
      case "pending":
        return "Queued";

      case "queued":
        return "Queued";

      case "researching":
        return "Researching sources...";

      case "generating_script":
        return "Writing podcast script...";

      case "generating_audio":
        return "Generating audio...";

      case "ready":
        return "Ready";

      case "failed":
        return "Failed";

      default:
        return "Processing...";
    }
  };

  /*
   * Status badge styling
   */
  const getStatusClass = (status: string) => {
    switch (status) {
      case "ready":
        return "bg-green-100 text-green-700";

      case "failed":
        return "bg-red-100 text-red-700";

      default:
        return "bg-yellow-100 text-yellow-700";
    }
  };

  if (loading) {
    return (
      <div className="mt-4 rounded-lg bg-gray-50 p-4">
        <p className="text-sm text-gray-500">
          Loading episodes...
        </p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="mt-4 rounded-lg bg-red-50 p-4">
        <p className="text-sm text-red-600">
          {error}
        </p>
      </div>
    );
  }

  if (episodes.length === 0) {
    return (
      <div className="mt-4 rounded-lg border border-dashed border-gray-300 p-4">
        <p className="text-sm text-gray-500">
          No episodes generated yet.
        </p>
      </div>
    );
  }

  return (
    <div className="mt-4 space-y-3">
      {episodes.map((episode) => (
        <div
          key={episode.id}
          className="rounded-lg border border-gray-200 bg-gray-50 p-4"
        >
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div className="min-w-0">
              <h4 className="font-medium text-gray-900">
                {episode.title}
              </h4>

              <p className="mt-1 text-xs text-gray-500">
                {new Date(
                  episode.created_at
                ).toLocaleString("en-IN")}
              </p>
            </div>

            <span
              className={`w-fit rounded-full px-2.5 py-1 text-xs font-medium ${getStatusClass(
                episode.status
              )}`}
            >
              {getStatusText(episode.status)}
            </span>
          </div>

          {/* Audio player */}
          {episode.status === "ready" &&
            episode.audio_url && (
              <div className="mt-4">
                <audio
                  controls
                  preload="metadata"
                  className="w-full"
                  src={episode.audio_url}
                />
              </div>
            )}

          {/* Generation progress */}
          {episode.status !== "ready" &&
            episode.status !== "failed" && (
              <p className="mt-3 text-sm text-gray-500">
                {getStatusText(episode.status)}
              </p>
            )}

          {/* Error */}
          {episode.status === "failed" &&
            episode.error_message && (
              <p className="mt-3 text-sm text-red-600">
                {episode.error_message}
              </p>
            )}

          {/* Research sources */}
          {episode.sources && episode.sources.length > 0 && (
            <details className="mt-4">
              <summary className="cursor-pointer text-sm font-medium text-gray-700">
                Research sources ({episode.sources.length})
              </summary>
              <ul className="mt-3 space-y-2">
                {episode.sources.map((source, index) => (
                  <li key={source.id || source.url} className="text-sm">
                    <a
                      href={source.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-blue-700 underline underline-offset-2 hover:text-blue-900"
                    >
                      {index + 1}. {source.title}
                    </a>
                    {source.published_at && (
                      <span className="ml-2 text-xs text-gray-500">
                        {source.published_at}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            </details>
          )}

          {/* Transcript */}
          {episode.status === "ready" &&
            episode.script && (
              <details className="mt-4">
                <summary className="cursor-pointer text-sm font-medium text-gray-700">
                  View transcript
                </summary>

                <div className="mt-3 max-h-64 overflow-y-auto overflow-x-hidden rounded-lg border border-gray-200 bg-white p-3 sm:max-h-80">
                  <p className="whitespace-pre-wrap break-words [overflow-wrap:anywhere] text-sm leading-6 text-gray-600">
                    {episode.script}
                  </p>
                </div>
              </details>
            )}
        </div>
      ))}
    </div>
  );
}

export default memo(EpisodeList);