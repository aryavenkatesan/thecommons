import type { Metadata } from 'next';
import { cache } from 'react';
import Link from 'next/link';
import { notFound } from 'next/navigation';
import { TownEventList } from '../../../components/events/TownEventList';
import { TownLinks } from '../../../components/layout/TownLinks';
import { getTownIntro } from '../../../data/towns';
import { DEFAULT_TIME_ZONE } from '../../../lib/eventTime';
import { fetchEvents, fetchTowns } from '../../../services/eventService';

// Each page is built on its first visit and refreshed at most hourly. Returning no
// params here means `next build` never calls the API, so an unreachable API can't
// break a deploy.
export const revalidate = 3600;
export const generateStaticParams = () => [];

interface TownPageProps {
    params: Promise<{ slug: string }>;
}

const loadTowns = cache(fetchTowns);

export async function generateMetadata({ params }: TownPageProps): Promise<Metadata> {
    const { slug } = await params;
    const town = (await loadTowns()).find(t => t.slug === slug);

    if (!town) return { title: 'Town Not Found — The Commons' };

    const title = `Events in ${town.name}, NC — The Commons`;
    const description = `Upcoming events in ${town.name}, North Carolina: markets, live music, festivals and community gatherings, updated daily.`;

    return {
        title,
        description,
        alternates: { canonical: `/towns/${town.slug}` },
        openGraph: { title, description },
    };
}

export default async function TownPage({ params }: TownPageProps) {
    const { slug } = await params;
    const towns = await loadTowns();
    const town = towns.find(t => t.slug === slug);

    if (!town) notFound();

    const events = await fetchEvents({ towns: [town.slug] });
    const updated = new Date();

    return (
        <main id="main-content" className="max-w-[720px] mx-auto px-4 py-8">
            <nav className="mb-6">
                <Link
                    href="/"
                    className="text-xs uppercase tracking-wider font-bold hover:text-[var(--color-accent)] transition-colors"
                >
                    &larr; All Towns
                </Link>
            </nav>

            <header className="mb-6 border-b-2 border-[var(--color-border)] pb-4">
                <h1
                    className="font-black tracking-tight leading-none mb-2"
                    style={{ fontSize: 'clamp(2.25rem, 6vw, 3.5rem)', fontFamily: 'var(--font-headline)' }}
                >
                    Events in {town.name}, NC
                </h1>
                <time dateTime={updated.toISOString()} className="text-xs text-[var(--color-text-muted)]">
                    Updated{' '}
                    {updated.toLocaleDateString('en-US', {
                        month: 'long',
                        day: 'numeric',
                        year: 'numeric',
                        timeZone: DEFAULT_TIME_ZONE,
                    })}
                </time>
            </header>

            <p className="drop-cap leading-relaxed mb-8">{getTownIntro(town.slug, town.name)}</p>

            <section aria-labelledby="upcoming" className="rule-thick pt-4 mb-8">
                <h2
                    id="upcoming"
                    className="text-xs uppercase tracking-[0.2em] font-black text-[var(--color-accent)] border-b border-[var(--color-border-light)] pb-1"
                >
                    Upcoming Events
                </h2>
                {events.results.length > 0 ? (
                    <TownEventList events={events.results} />
                ) : (
                    <p className="py-4 leading-relaxed">
                        Nothing is on the calendar for {town.name} right now. New events are added every day, so check
                        back soon, or{' '}
                        <Link href="/post" className="underline hover:text-[var(--color-accent)]">
                            post one yourself
                        </Link>
                        .
                    </p>
                )}
                {events.next && (
                    <p className="pt-4 text-sm">
                        <Link href={`/?town=${town.slug}`} className="underline hover:text-[var(--color-accent)]">
                            See all {events.count} events in {town.name} &rarr;
                        </Link>
                    </p>
                )}
            </section>

            <nav aria-label="Other towns" className="border-t-2 border-[var(--color-border)] pt-4">
                <p className="text-xs italic text-[var(--color-text-muted)] mb-1">Also see:</p>
                <TownLinks towns={towns.filter(t => t.slug !== town.slug)} />
            </nav>
        </main>
    );
}
