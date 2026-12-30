import { render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import TownPage from '../towns/[slug]/page';

const TOWNS = [{ slug: 'cary', name: 'Cary' }, { slug: 'apex', name: 'Apex' }];
const EVENT = {
    uuid: 'e1', title: 'Jazz Night', town: 'cary', venue: 'The Depot', description: 'Music.',
    date: '2027-01-03T00:00:00Z', price: '0.00', tag_names: [], photo: null, link: '',
};

function stubApi(events: { ok: boolean; results?: unknown[] }) {
    vi.stubGlobal('fetch', vi.fn(async (url: string) =>
        url.endsWith('/towns/')
            ? { ok: true, json: async () => TOWNS }
            : {
                  ok: events.ok, status: events.ok ? 200 : 503, statusText: '', text: async () => '',
                  json: async () => ({ count: events.results?.length, next: null, previous: null, results: events.results }),
              },
    ));
}

const page = (slug: string) => TownPage({ params: Promise.resolve({ slug }) });

afterEach(() => {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
});

it('lists the town\'s events with links and times in the viewer\'s zone', async () => {
    vi.stubEnv('TZ', 'America/New_York');
    stubApi({ ok: true, results: [EVENT] });
    render(await page('cary'));
    expect(screen.getByRole('heading', { level: 1, name: 'Events in Cary, NC' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Jazz Night' })).toHaveAttribute('href', '/events/e1');
    expect(screen.getByText(/Saturday, January 2, 2027 • 7:00\sPM EST/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Apex' })).toHaveAttribute('href', '/towns/apex');
});

it('says so when the town has no events', async () => {
    stubApi({ ok: true, results: [] });
    render(await page('cary'));
    expect(screen.getByText(/Nothing is on the calendar for Cary/)).toBeInTheDocument();
});

it('is not found for an unknown town', async () => {
    stubApi({ ok: true, results: [] });
    await expect(page('atlantis')).rejects.toThrow('NEXT_HTTP_ERROR_FALLBACK;404');
});

it('fails, rather than caching an empty page, when events cannot be loaded', async () => {
    stubApi({ ok: false });
    await expect(page('cary')).rejects.toThrow('503');
});
