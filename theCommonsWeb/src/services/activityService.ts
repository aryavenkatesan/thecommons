const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || 'http://127.0.0.1:8000';

export type ReaderActivity =
    | { action: 'open' | 'ticket'; event: string }
    | { action: 'filter'; town: string }
    | { action: 'filter'; tag: string };

/** Returns the HTTP status so the caller can tell an expired token (401) apart. */
export async function postActivity(token: string, activity: ReaderActivity): Promise<number> {
    const res = await fetch(`${API_BASE}/newsletter/activity`, {
        method: 'POST',
        headers: {
            Authorization: `Bearer ${token}`,
            'Content-Type': 'application/json',
        },
        body: JSON.stringify(activity),
        // Lets the request finish if the reader navigates away right after clicking.
        keepalive: true,
    });
    return res.status;
}
