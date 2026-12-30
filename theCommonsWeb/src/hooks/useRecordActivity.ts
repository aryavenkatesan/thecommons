'use client';

import { useCallback } from 'react';
import { postActivity, type ReaderActivity } from '../services/activityService';
import { fetchJwt, useAuth } from './useAuth';

// Counts each action once per page load, so reopening an event doesn't inflate
// it. Kept in memory only: the privacy policy says we store no list of opened events.
const alreadySent = new Set<string>();

/**
 * Tells the digest what a signed-in reader is interested in. Does nothing for
 * signed-out visitors, and never surfaces an error — it must not affect browsing.
 */
export function useRecordActivity(): (activity: ReaderActivity) => void {
    const { user, token } = useAuth();
    const userId = user?.id;

    return useCallback(
        (activity: ReaderActivity) => {
            if (!token || !userId) return;
            const key = `${userId}:${JSON.stringify(activity)}`;
            if (alreadySent.has(key)) return;
            alreadySent.add(key);

            postActivity(token, activity)
                .then(async status => {
                    if (status !== 401) return;
                    // JWTs are short-lived and useAuth only fetches one per page load.
                    const freshToken = await fetchJwt();
                    if (freshToken) await postActivity(freshToken, activity);
                })
                .catch(() => {});
        },
        [token, userId],
    );
}
