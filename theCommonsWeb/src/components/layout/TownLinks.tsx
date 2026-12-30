import Link from 'next/link';
import type { TownOption } from '../../models/eventsModels';

export function TownLinks({ towns }: { towns: TownOption[] }) {
    return (
        <ul className="list-none p-0 m-0 text-xs leading-relaxed">
            {towns.map((town, i) => (
                <li key={town.slug} className="inline">
                    {i > 0 && <span aria-hidden="true" className="text-[var(--color-text-muted)]"> &bull; </span>}
                    <Link
                        href={`/towns/${town.slug}`}
                        className="whitespace-nowrap no-underline text-[var(--color-text)] hover:text-[var(--color-accent)] transition-colors"
                    >
                        {town.name}
                    </Link>
                </li>
            ))}
        </ul>
    );
}
