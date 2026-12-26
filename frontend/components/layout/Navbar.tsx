"use client";

import { memo, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useDispatch } from "react-redux";

import { supabase } from "@/lib/supabase/client";

import type { AppDispatch } from "@/store/store";
import { clearUser } from "@/store/slices/userSlice";

interface NavbarProps {
  userEmail?: string;
}

function Navbar({ userEmail }: NavbarProps) {
  const router = useRouter();
  const dispatch = useDispatch<AppDispatch>();
  const [showLogoutConfirm, setShowLogoutConfirm] = useState(false);
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const [logoutError, setLogoutError] = useState<string | null>(null);

  useEffect(() => {
    if (!showLogoutConfirm) return;

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !isLoggingOut) {
        setShowLogoutConfirm(false);
        setLogoutError(null);
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [showLogoutConfirm, isLoggingOut]);

  const handleLogout = async () => {
    if (isLoggingOut) return;

    setIsLoggingOut(true);
    setLogoutError(null);

    try {
      const { error } = await supabase.auth.signOut();

      if (error) {
        throw error;
      }

      dispatch(clearUser());
      router.replace("/login");
    } catch (error) {
      console.error("Logout failed:", error);
      setLogoutError("Unable to log out. Please try again.");
      setIsLoggingOut(false);
    }
  };

  const cancelLogout = () => {
    if (isLoggingOut) return;
    setShowLogoutConfirm(false);
    setLogoutError(null);
  };

  return (
    <>
      <nav className="sticky top-0 z-40 border-b border-gray-200 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-3 sm:px-6 sm:py-4 lg:px-8">
          <div className="flex min-w-0 items-center gap-3">
            <span
              aria-hidden="true"
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-indigo-600 text-base font-bold text-white sm:h-10 sm:w-10 sm:text-lg"
            >
              b.
            </span>
            <div className="min-w-0">
              <h1 className="truncate text-lg font-semibold text-gray-900 sm:text-xl md:text-3xl">
                Briefly AI
              </h1>
              <p className="hidden text-xs text-gray-500 sm:block">
                AI-powered research briefings
              </p>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2 sm:gap-4">
            {userEmail && (
              <span className="hidden max-w-[220px] truncate text-sm text-gray-600 md:block">
                {userEmail}
              </span>
            )}

            <button
              type="button"
              onClick={() => setShowLogoutConfirm(true)}
              className="rounded-md border border-gray-300 px-3 py-2 text-sm font-medium text-gray-700 transition hover:bg-gray-100 sm:px-4"
            >
              Logout
            </button>
          </div>
        </div>
      </nav>

      {showLogoutConfirm && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 px-4 py-6"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) cancelLogout();
          }}
        >
          <section
            role="alertdialog"
            aria-modal="true"
            aria-labelledby="logout-dialog-title"
            aria-describedby="logout-dialog-description"
            className="w-full max-w-sm rounded-xl bg-white p-6 shadow-2xl"
          >
            <div className="mb-4 flex h-11 w-11 items-center justify-center rounded-full bg-red-100 text-red-600">
              <svg
                aria-hidden="true"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.8"
                className="h-5 w-5"
              >
                <path strokeLinecap="round" strokeLinejoin="round" d="M10 17l5-5-5-5M15 12H3m9-8h5a2 2 0 012 2v12a2 2 0 01-2 2h-5" />
              </svg>
            </div>

            <h2 id="logout-dialog-title" className="text-lg font-semibold text-gray-900">
              Log out?
            </h2>
            <p id="logout-dialog-description" className="mt-2 text-sm leading-6 text-gray-600">
              Are you sure you want to log out of your account?
            </p>

            {logoutError && (
              <p role="alert" className="mt-3 text-sm text-red-600">
                {logoutError}
              </p>
            )}

            <div className="mt-6 flex justify-end gap-3">
              <button
                type="button"
                onClick={cancelLogout}
                disabled={isLoggingOut}
                className="rounded-md border border-gray-300 px-4 py-2 text-sm font-medium text-gray-700 transition hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-60"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleLogout}
                disabled={isLoggingOut}
                className="rounded-md bg-red-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-red-700 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {isLoggingOut ? "Logging out..." : "Yes, log out"}
              </button>
            </div>
          </section>
        </div>
      )}
    </>
  );
}

export default memo(Navbar);
