import { afterEach, expect, it, vi } from 'vitest';
import sitemap from '../sitemap';

afterEach(() => vi.unstubAllGlobals());

it('lists town pages, and dates events by when they last changed', async () => {
    vi.stubGlobal('fetch', async (url: string) => ({
        ok: true,
        json: async () =>
            url.endsWith('/towns/')
                ? [{ slug: 'cary', name: 'Cary' }]
                : {
                      next: null,
                      results: [
                          { uuid: 'new', date: '2027-03-01T00:00:00Z', updated_at: '2026-12-01T00:00:00Z' },
                          { uuid: 'old-api', date: '2027-03-01T00:00:00Z' },
                      ],
                  },
    }));

    const entries = await sitemap();
    const lastModified = (path: string) =>
        entries.find(e => e.url === `https://thecommons.town${path}`)?.lastModified;

    expect(lastModified('/towns/cary')).toBeDefined();
    expect(lastModified('/events/new')).toEqual(new Date('2026-12-01T00:00:00Z'));
    expect(lastModified('/events/old-api')).toEqual(new Date('2027-03-01T00:00:00Z'));
});
