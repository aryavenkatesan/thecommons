'use client';

import { useViewerTimeZone } from '../../hooks/useViewerTimeZone';
import { formatEventDate, formatEventTime, type EventDateFormat } from '../../lib/eventTime';

export function EventDate({ date, format = 'short' }: { date: Date; format?: EventDateFormat }) {
    const timeZone = useViewerTimeZone();
    return <>{formatEventDate(date, format, timeZone)}</>;
}

export function EventTime({ date }: { date: Date }) {
    const timeZone = useViewerTimeZone();
    return <>{formatEventTime(date, timeZone)}</>;
}
