import type { MetadataRoute } from 'next';
import { getTowns } from '../services/eventService';

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? 'http://127.0.0.1:8000';
const SITE = 'https://thecommons.town';

async function fetchAllEvents(): Promise<{ id: string; lastModified: Date }[]> {
  const results: { id: string; lastModified: Date }[] = [];
  let url: string | null = `${API_BASE}/events/`;
  while (url) {
    const res: Response = await fetch(url, { next: { revalidate: 3600 } });
    if (!res.ok) break;
    const data = await res.json();
    for (const e of data.results) {
      // An API that hasn't restarted onto the new version yet omits updated_at.
      results.push({ id: e.uuid, lastModified: new Date(e.updated_at ?? e.date) });
    }
    url = data.next ?? null;
  }
  return results;
}

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const [events, towns] = await Promise.all([fetchAllEvents().catch(() => []), getTowns()]);
  const now = new Date();

  const staticRoutes: MetadataRoute.Sitemap = [
    { url: `${SITE}/`, lastModified: now, changeFrequency: 'daily', priority: 1.0 },
    { url: `${SITE}/about`, lastModified: now, changeFrequency: 'monthly', priority: 0.5 },
    { url: `${SITE}/post`, lastModified: now, changeFrequency: 'monthly', priority: 0.5 },
    { url: `${SITE}/event-guidelines`, lastModified: now, changeFrequency: 'yearly', priority: 0.3 },
    { url: `${SITE}/submit-correction`, lastModified: now, changeFrequency: 'yearly', priority: 0.3 },
    { url: `${SITE}/advertise`, lastModified: now, changeFrequency: 'yearly', priority: 0.3 },
    { url: `${SITE}/contact`, lastModified: now, changeFrequency: 'yearly', priority: 0.3 },
    { url: `${SITE}/feedback`, lastModified: now, changeFrequency: 'yearly', priority: 0.3 },
  ];

  const eventRoutes: MetadataRoute.Sitemap = events.map(e => ({
    url: `${SITE}/events/${e.id}`,
    lastModified: e.lastModified,
    changeFrequency: 'weekly',
    priority: 0.8,
  }));

  const townRoutes: MetadataRoute.Sitemap = towns.map(t => ({
    url: `${SITE}/towns/${t.slug}`,
    lastModified: now,
    changeFrequency: 'daily',
    priority: 0.9,
  }));

  return [...staticRoutes, ...townRoutes, ...eventRoutes];
}
