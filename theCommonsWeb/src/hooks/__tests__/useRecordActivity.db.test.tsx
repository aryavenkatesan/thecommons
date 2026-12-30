import { renderHook, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { postActivity } from '../../services/activityService';
import { fetchJwt, useAuth } from '../useAuth';
import { useRecordActivity } from '../useRecordActivity';

vi.mock('../../services/activityService', () => ({ postActivity: vi.fn() }));
vi.mock('../useAuth', () => ({ useAuth: vi.fn(), fetchJwt: vi.fn() }));

const post = vi.mocked(postActivity);

// The hook dedupes for the life of the page, so each test signs in as someone new.
let userCount = 0;
function signIn(token: string | null) {
    userCount += 1;
    vi.mocked(useAuth).mockReturnValue({
        user: token ? { id: `u${userCount}` } : null,
        token,
    } as never);
}

beforeEach(() => {
    vi.clearAllMocks();
    post.mockResolvedValue(204);
});

describe('useRecordActivity', () => {
    it('sends nothing for signed-out visitors', () => {
        signIn(null);
        const { result } = renderHook(() => useRecordActivity());
        result.current({ action: 'open', event: 'e1' });
        expect(post).not.toHaveBeenCalled();
    });

    it('counts the same action once', () => {
        signIn('jwt');
        const { result } = renderHook(() => useRecordActivity());
        result.current({ action: 'open', event: 'e1' });
        result.current({ action: 'open', event: 'e1' });
        result.current({ action: 'ticket', event: 'e1' });
        expect(post).toHaveBeenCalledTimes(2);
    });

    it('retries once with a fresh token when the old one expired', async () => {
        signIn('stale');
        post.mockResolvedValueOnce(401);
        vi.mocked(fetchJwt).mockResolvedValue('fresh');
        const { result } = renderHook(() => useRecordActivity());
        result.current({ action: 'filter', town: 'carrboro' });
        await waitFor(() => expect(post).toHaveBeenCalledTimes(2));
        expect(post).toHaveBeenLastCalledWith('fresh', { action: 'filter', town: 'carrboro' });
    });
});
