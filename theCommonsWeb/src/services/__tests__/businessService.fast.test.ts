import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { getBusinesses } from '../businessService';

const NO_FILTERS = { q: '', tag: '', service_area: '' };

let fetchMock: ReturnType<typeof vi.fn>;

beforeEach(() => {
    fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => [] });
    vi.stubGlobal('fetch', fetchMock);
});

afterEach(() => vi.unstubAllGlobals());

describe('getBusinesses', () => {
    it('sends the token and leaves blank filters out', async () => {
        await getBusinesses('jwt', NO_FILTERS);

        const [url, init] = fetchMock.mock.calls[0];
        expect(url).toMatch(/\/businesses$/);
        expect(init.headers).toEqual({ Authorization: 'Bearer jwt' });
    });

    it('combines and escapes filters', async () => {
        await getBusinesses('jwt', { q: 'Salt & Rye', tag: 'free', service_area: 'chapel-hill' });

        const url = new URL(fetchMock.mock.calls[0][0]);
        expect(Object.fromEntries(url.searchParams)).toEqual({
            q: 'Salt & Rye', tag: 'free', service_area: 'chapel-hill',
        });
    });

    it('throws when access is refused', async () => {
        fetchMock.mockResolvedValue({ ok: false, status: 403 });
        await expect(getBusinesses('jwt', NO_FILTERS)).rejects.toThrow();
        expect(fetchMock).toHaveBeenCalledTimes(1);
    });
});
