const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || 'http://127.0.0.1:8000';

export type EmailPreference = 'WEEKLY' | 'MONTHLY' | 'NEVER';

// Plain profile fields the user can edit. Keep equal to
// EditableProfileSerializer in backendServer/accounts/serializers.py.
export interface EditableProfileFields {
    primary_city: string;
    address: string;
}

export interface UserProfileData extends EditableProfileFields {
    id: string;
    email: string;
    business_name: string;
    user_type: string;
    email_preference: EmailPreference;
    personalize_digest: boolean;
    tags: string[];
}

// Retries transient failures (network errors / 5xx) — Neon serverless can
// cold-start, making the first request fail where a retry succeeds. 4xx
// responses are returned as-is since they won't self-heal.
async function fetchWithRetry(input: string, init: RequestInit, retries = 2): Promise<Response> {
    for (let attempt = 0; ; attempt++) {
        try {
            const res = await fetch(input, init);
            if (res.ok || res.status < 500 || attempt >= retries) return res;
        } catch (err) {
            if (attempt >= retries) throw err;
        }
        await new Promise(r => setTimeout(r, 300 * (attempt + 1)));
    }
}

export async function getProfile(token: string): Promise<UserProfileData> {
    const res = await fetchWithRetry(`${API_BASE}/auth/me`, {
        headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) throw new Error('Failed to fetch profile');
    return res.json();
}

export async function updateProfile(
    token: string,
    patch: Partial<EditableProfileFields> & { email_preference?: EmailPreference; personalize_digest?: boolean; tags?: string[]; user_type?: string },
): Promise<UserProfileData> {
    const res = await fetchWithRetry(`${API_BASE}/auth/me`, {
        method: 'PATCH',
        headers: {
            Authorization: `Bearer ${token}`,
            'Content-Type': 'application/json',
        },
        body: JSON.stringify(patch),
    });
    if (!res.ok) throw new Error('Failed to update profile');
    return res.json();
}
