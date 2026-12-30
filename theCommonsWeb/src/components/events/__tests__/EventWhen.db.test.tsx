import { renderToString } from 'react-dom/server';
import { act } from 'react';
import { createRoot, hydrateRoot } from 'react-dom/client';
import { afterEach, expect, it, vi } from 'vitest';
import { EventDate, EventTime } from '../EventWhen';

afterEach(() => vi.unstubAllEnvs());

it('falls back to Eastern when the browser reports a zone it cannot format', () => {
    vi.stubEnv('TZ', 'Etc/Unknown');
    const root = document.createElement('div');
    act(() => createRoot(root).render(<EventTime date={new Date('2027-01-03T02:00:00Z')} />));
    expect(root.textContent?.replace(/\s/g, ' ')).toBe('9:00 PM EST');
});

it('renders Eastern on the server, then the viewer\'s zone once hydrated', async () => {
    const date = new Date('2027-01-03T02:00:00Z');
    const ui = <p><EventDate date={date} format="full" />, <EventTime date={date} /></p>;
    const text = (el: Element) => el.textContent?.replace(/\s/g, ' ');

    vi.stubEnv('TZ', 'UTC');
    const root = document.createElement('div');
    root.innerHTML = renderToString(ui);
    expect(text(root)).toBe('Saturday, January 2, 2027, 9:00 PM EST');

    vi.stubEnv('TZ', 'America/Los_Angeles');
    const onRecoverableError = vi.fn();
    await act(async () => { hydrateRoot(root, ui, { onRecoverableError }); });
    expect(text(root)).toBe('Saturday, January 2, 2027, 6:00 PM PST');
    expect(onRecoverableError).not.toHaveBeenCalled();
});
