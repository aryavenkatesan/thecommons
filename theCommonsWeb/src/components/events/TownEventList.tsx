import Link from 'next/link';
import type { FrontendEvent } from '../../models/eventsModels';
import { EventDate, EventTime } from './EventWhen';

export function TownEventList({ events }: { events: FrontendEvent[] }) {
    return (
        <ul className="list-none p-0 m-0">
            {events.map(event => (
                <li key={event.id} className="border-b border-[var(--color-border-light)] py-3">
                    <p className="text-xs text-[var(--color-text-muted)] mb-1">
                        <EventDate date={event.date} format="full" /> &bull; <EventTime date={event.date} />
                    </p>
                    <h3 className="text-base font-bold leading-snug mb-1">
                        <Link
                            href={`/events/${event.id}`}
                            className="no-underline hover:text-[var(--color-accent)] transition-colors"
                        >
                            {event.title}
                        </Link>
                    </h3>
                    <p className="text-xs text-[var(--color-text-muted)] mb-1">{event.venue}</p>
                    <p className="text-sm text-[var(--color-text-muted)] line-clamp-2">{event.description}</p>
                </li>
            ))}
        </ul>
    );
}
