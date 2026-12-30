'use client';

import { useRecordActivity } from '../../hooks/useRecordActivity';
import { Link } from '../ui/Link';

interface TicketLinkProps {
    eventId: string;
    href: string;
}

export function TicketLink({ eventId, href }: TicketLinkProps) {
    const recordActivity = useRecordActivity();
    return (
        <Link href={href} external onClick={() => recordActivity({ action: 'ticket', event: eventId })}>
            More Info &amp; Tickets &rarr;
        </Link>
    );
}
